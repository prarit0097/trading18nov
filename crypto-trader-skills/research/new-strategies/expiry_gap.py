"""Development eligibility for a predeclared Deribit expiry fixing reversal."""
from calendar import monthrange
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import median
from urllib.parse import urlencode
import requests,time,sys,json
from claims_move_sources import sha,read,freeze
ROOT=Path(__file__).resolve().parent;CACHE=Path('F:/Trade-research-scratch/expiry-gap');CACHE.mkdir(exist_ok=True,parents=True)
P=ROOT/'expiry_gap_protocol.md';DOC=ROOT/'expiry_gap_development.json.gz';OUT=ROOT/'expiry_gap_results.json.gz'
START=date(2020,1,1);END=date(2024,12,31);SYMS=('BTC','ETH')
def schedule(a,b):
    days=[]
    for year in range(a.year,b.year+1):
        for m in range(1,13):
            end=date(year,m,monthrange(year,m)[1]);d=end-timedelta(days=(end.weekday()-4)%7)
            if a<=d<=b:days.append(d.isoformat())
    return days
def get(url):
    file=CACHE/(sha(url.encode())+'.raw')
    if file.exists():return file.read_bytes()
    for i in range(3):
        try:
            resp=requests.get(url,timeout=12);resp.raise_for_status();file.write_bytes(resp.content);return resp.content
        except requests.RequestException:
            if i==2:raise
            time.sleep(1+2*i)
def stamp(day):return int(datetime.strptime(day+' 08:00','%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc).timestamp())
def iso(t):return datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def fixing(s,dates):
    found={};receipts=[];offset=0
    while True:
        url='https://www.deribit.com/api/v2/public/get_delivery_prices?'+urlencode(dict(index_name=s.lower()+'_usd',offset=offset,count=100));raw=get(url);j=json.loads(raw)['result'];lst=j['data'];assert isinstance(lst,list) and (not lst or len({q['date'] for q in lst})==len(lst))
        selected={k['date']:str(k['delivery_price']) for k in lst if k['date'] in dates};assert not (set(found)&set(selected));found.update(selected)
        dates0=[x['date'] for x in lst];assert dates0==sorted(dates0,reverse=True)
        receipts.append(dict(url=url,sha256=sha(raw),n=len(lst),first=dates0[0] if lst else None,last=dates0[-1] if lst else None,selected=selected))
        if not lst or dates0[-1]<=min(dates) or offset+len(lst)>=j['records_total']:break
        offset+=len(lst)
    return dict(receipts=receipts,prices=found)
def spot(job):
    day,s=job;t=stamp(day);u='https://api.exchange.coinbase.com/products/'+s+'-USD/candles?'+urlencode(dict(granularity=60,start=iso(t+240),end=iso(t+1020)))
    q=dict(symbol=s,day=day,url=u,state='unknown')
    try:
        b=get(u);rows=json.loads(b);q.update(sha256=sha(b),raw=rows);start=t+240;end=t+960
        during=sorted([z for z in rows if start<=z[0]<=end]);assert [int(z[0]) for z in during]==list(range(start,end+1,60))
        for z in during:
            _,lo,hi,op,cl,vol=z;assert D(str(vol))>0 and 0<lo<=min(op,cl)<=max(op,cl)<=hi
        q.update(state='verified',latest=str(during[0][4]),entry=str(during[2][3]),exit=str(during[-1][3]))
    except (OSError,ValueError,KeyError,IndexError,AssertionError) as e:q['error']=type(e).__name__+': '+str(e)
    return q
def collect(stage):
    days=schedule(START,END) if stage=='development' else schedule(date(2025,1,1),date(2026,11,30))
    with ThreadPoolExecutor(4) as ex:
        fixes={s:v for s,v in zip(SYMS,ex.map(lambda s:fixing(s,set(days)),SYMS))}
        received=list(ex.map(spot,[(d,s) for d in days for s in SYMS]))
    return dict(stage=stage,registration=sha(P.read_bytes()),days=days,fixes=fixes,spot=received)
def assess(data):
    events=[];positions=defaultdict(dict)
    for s in data['spot']:positions[s['day']][s['symbol']]=s
    for d in data['days']:
        q=dict(day=d,entry=stamp(d)+360,state='unknown');events.append(q)
        if any(positions[d][s]['state']!='verified' or d not in data['fixes'][s]['prices'] for s in SYMS):continue
        gap=[];returns=[]
        for s in SYMS:
            spot=positions[d][s];official=D(data['fixes'][s]['prices'][d]);assert official>0
            gap.append(official/D(spot['latest'])-1);returns.append(D(spot['exit'])/D(spot['entry'])-1)
        side=int(all(g> D('.00267') for g in gap))-int(all(g< -D('.00267') for g in gap))
        ret=sum(returns)/2;cost=(2+ret)*D('.00089')
        q.update(state='verified',gaps=list(map(str,gap)),market_return=str(ret),side=side,signed=str(side*ret) if side else None,net=str(side*ret-cost) if side else None,stress=str(side*ret-D('1.5')*cost) if side else None)
    usable=[q for q in events if q['state']=='verified'];sel=[q for q in usable if q['side']];n=len(sel)
    mag=median([abs(D(q['market_return'])) for q in sel]) if sel else None;avg=sum(D(q['stress']) for q in sel)/len(sel) if sel else None
    reasons=[]
    if len(usable)<48:reasons.append('fewer_than_48_complete')
    if n<5:reasons.append('fewer_than_5_offers')
    if mag is None or mag<=D('.00267'):reasons.append('median_move_does_not_exceed_stressed_cost')
    if avg is None or avg<=0:reasons.append('no_positive_mean_signed_stressed_return')
    return dict(events=events,total=len(events),usable=len(usable),n=n,median_abs=str(mag) if mag is not None else None,mean_stress=str(avg) if avg is not None else None,admit=not reasons,reasons=reasons,wins={k:sum(D(q[k])>0 for q in sel) for k in ('signed','net','stress')})
if __name__=='__main__':
    if '--collect' in sys.argv and not DOC.exists():freeze(DOC,collect('development'))
    data=read(DOC);assert data['registration']==sha(P.read_bytes());report=assess(data);freeze(OUT,dict(source=sha(DOC.read_bytes()),development=report))
    print({k:v for k,v in report.items() if k!='events'})
