"""Original USDOL DOL press archives and launch-clock-stamped public Binance spot candles."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import gzip,json,re,sys,time
from io import BytesIO

ROOT=Path(__file__).resolve().parent;CACHE=Path('F:/Trade-research-scratch/claims-move');CACHE.mkdir(parents=True,exist_ok=True)
DOCS=ROOT/'claims_move_releases.json.gz';BARS=ROOT/'claims_move_spot.json.gz';SIGNALS=ROOT/'claims_move_signals.json.gz';PROTOCOL=ROOT/'claims_move_protocol.md'
NY=ZoneInfo('America/New_York')
def sha(b):return sha256(b).hexdigest()
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def freeze(key,obj):
    b=json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()
    if key.exists():assert gzip.decompress(key.read_bytes())==b
    else:key.write_bytes(gzip.compress(b,mtime=0))
def query(url,file,data=None):
    if file.exists():return file.read_bytes()
    for k in range(3):
        try:
            h={'User-Agent':'Mozilla/5.0','Referer':'https://oui.doleta.gov/unemploy/claims_arch.asp'}
            with urlopen(Request(url,headers=h,data=data),timeout=16) as response:payload=response.read()
            tmp=file.with_suffix('.partial');tmp.write_bytes(payload);tmp.replace(file);return payload
        except (ValueError,OSError):
            if k==2:raise
            time.sleep(.4*(k+1))
def archive(y):
    u='https://oui.doleta.gov/unemploy/archive.asp';body=urlencode(dict(year=y,report='press')).encode()
    raw=query(u,CACHE/f'index-{y}.html',body);txt=raw.decode(errors='replace')
    links=re.findall(r'href\s*=\s*["\x27]([^"\x27]+\.pdf)["\x27]',txt,re.I)
    files=[f for f in links if re.search(r'/press/\d{4}/',f,re.I)];assert len(files)==len(set(files)) and files
    dates=[]
    for f in files:
        m=re.fullmatch(r'/press/(\d{4})/(\d{6})\.pdf',f,re.I);assert m and int(m[1])==y
        day=datetime.strptime(m[2],'%m%d%y').date();assert day.year==y
        if day<=date(2026,11,30):dates.append((day.isoformat(),'https://oui.doleta.gov'+f))
    assert sorted(dates)==dates
    return dict(url=u,form=body.decode(),source_sha256=sha(raw),n_index=len(files),dates=dates)
def original(job):
    from pypdf import PdfReader
    day,url=job;rec=dict(day=day,url=url)
    try:
        raw=query(url,CACHE/(day+'.pdf'));assert raw.startswith(b'%PDF');r=PdfReader(BytesIO(raw))
        page=' '.join((r.pages[0].extract_text() or '').split()).replace('’',"'").replace('–','-')
        rec.update(sha256=sha(raw),first_page=page)
        return rec
    except (ValueError,OSError,AssertionError) as x:return dict(rec,error=type(x).__name__+':'+str(x))
def parse(doc):
    page=doc.get('first_page','')
    embargo=re.search(r'8\s*:\s*30\s*A\.?\s*M\.?\s*\(\s*Eastern\s*\)\s*(?:on\s+)?(?:Monday|Tuesday|Wednesday|Thursday|Friday)\s*,?\s*([A-Za-z]+\s+\d{1,2},\s*20\d\d)',page,re.I)
    if not embargo:return dict(state='missing_explicit_0830')
    stated=datetime.strptime(embargo[1],'%B %d, %Y').date().isoformat()
    if stated!=doc['day']:return dict(state='dated_pdf_mismatch',pdf_day=stated)
    stmt=re.search(r'advance figure for seasonally adjusted initial claims was\s*([\d,]+)\s*,?\s*([^.;]+)',page,re.I)
    if not stmt:return dict(state='unparsed_advance')
    new=int(stmt[1].replace(',',''));change=re.search(r'(increase|decrease) of\s*([\d,]+)\s+from',stmt[2],re.I)
    if change:delta=int(change[2].replace(',',''))*(1 if change[1].lower()=='increase' else -1)
    elif re.search(r'unchanged|no change',stmt[2],re.I):delta=0
    else:return dict(state='unparsed_comparison',extract=stmt[0])
    prior=new-delta;assert 0<new<2_000_000 and 0<prior<2_000_000
    event=int(datetime.strptime(doc['day']+' 08:30','%Y-%m-%d %H:%M').replace(tzinfo=NY).timestamp())
    return dict(state='verified',event=event,t=event+60,new=new,prior=prior,change=delta,x=str(D(delta)/D(prior)),extract=stmt[0])
def docs():
    indices=[archive(y) for y in (2024,2025,2026)]
    jobs=[r for ix in indices for r in ix['dates']]
    with ThreadPoolExecutor(6) as p:items=list(p.map(original,jobs))
    for item in items:item.update(parse(item))
    return dict(protocol=sha(PROTOCOL.read_bytes()),indexes=indices,release=items)
def candles(job):
    day,t,s=job
    url='https://api.binance.com/api/v3/klines?'+urlencode(dict(symbol=s+'USDT',interval='1m',startTime=t*1000,endTime=(t+660)*1000-1,limit=11))
    ans=dict(day=day,t=t,symbol=s,url=url)
    try:
        raw=query(url,CACHE/(day+'-'+s+'.json'));val=json.loads(raw)
        ans.update(sha256=sha(raw),raw=raw.decode());assert len(val)==11
        for i,r in enumerate(val):
            assert r[0]==(t+i*60)*1000 and r[6]==r[0]+59999 and D(r[5])>0 and D(r[7])>0
            assert 0<D(r[3])<=min(D(r[1]),D(r[4]))<=max(D(r[1]),D(r[4]))<=D(r[2])
        ans.update(state='verified',change=str(D(val[-1][1])/D(val[0][1])-1))
    except (ValueError,OSError,KeyError,AssertionError) as e:ans.update(state='unavailable',error=type(e).__name__+':'+str(e))
    return ans
def prices(ds):
    jobs=[(r['day'],r['t'],s) for r in ds['release'] if r['state']=='verified' for s in ('BTC','ETH')]
    with ThreadPoolExecutor(8) as w:records=list(w.map(candles,jobs))
    return dict(releases_sha256=sha(DOCS.read_bytes()),records=records)
def model(ds,market):
    price={(r['day'],r['symbol']):r for r in market['records'] if r['state']=='verified'}
    examples=[];seen=set()
    for r in ds['release']:
        date_=r['day'];month=date_[:7];first=month not in seen;seen.add(month)
        q=dict(day=date_,document_state=r['state'],monthly_first=first,x=r.get('x'),t=r.get('t'),y=None)
        if all((date_,s) in price for s in ('BTC','ETH')):
            q['y']=str(sum(D(price[date_,s]['change']) for s in ('BTC','ETH'))/2)
        examples.append(q)
    train=[v for v in examples if v['day'][:4]=='2024' and v['x'] is not None and v['y'] is not None]
    denom=sum(D(v['x'])**2 for v in train);beta=sum(D(v['x'])*D(v['y']) for v in train)/denom if len(train)>=30 and denom else None
    for r in examples:
        f=beta*D(r['x']) if beta is not None and r['x'] is not None else None
        r.update(prediction=str(f) if f is not None else None,side=(int(f>0)-int(f<0)) if f is not None else None,above_stress=abs(f)>D('.00267') if f is not None else None)
    return dict(docs=sha(DOCS.read_bytes()),bars=sha(BARS.read_bytes()),trained=len(train),beta=str(beta) if beta is not None else None,events=examples)
if __name__=='__main__':
    from collections import Counter
    if '--docs' in sys.argv:
        result=docs()
        if '--save' in sys.argv:freeze(DOCS,result)
        print(Counter((v['day'][:4],v['state']) for v in result['release']),flush=True)
        for r in result['release']:
            if r['state']!='verified':print(r['day'],r['state'],r.get('extract','')[:160],ascii(r.get('first_page','')[:170]))
    else:
        ds=read(DOCS)
        if '--prices' in sys.argv:freeze(BARS,prices(ds))
        m=model(ds,read(BARS));freeze(SIGNALS,m)
        print('training',m['trained'],'beta',m['beta'],'above',Counter(r['day'][:4] for r in m['events'] if r['above_stress']))
