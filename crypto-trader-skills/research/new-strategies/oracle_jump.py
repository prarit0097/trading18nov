"""Ethereum oracle confirmation census and independent USD spot admission."""
from datetime import datetime,timezone
from pathlib import Path
from decimal import Decimal as D
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import json,sys
from claims_move_sources import read,freeze,sha
import collateral_resale as public
ROOT=Path(__file__).resolve().parent;CACHE=Path('F:/Trade-research-scratch/oracle-jump');CACHE.mkdir(exist_ok=True,parents=True)
public.CACHE=CACHE
P=ROOT/'oracle_jump_protocol.md';DOC=ROOT/'oracle_jump_chain.json.gz';QUOTE=ROOT/'oracle_jump_quotes.json.gz';OUT=ROOT/'oracle_jump_results.json.gz'
PROXIES={'BTC':'0xf4030086522a5beea4988f8ca5b36dbc97bee88c','ETH':'0x5f4ec3df9cbd43714fe2740f5e3616155c5b8419'}
TOPIC='0x0559884fd3a460db3073b7fc896cc77986f16e378210ded43186175bf646fc5f'
LO=1788220800;HI=LO+2*86400;LIMIT=D('.00267')
def rpc(method,args,url=public.DRPC):return public.rpc(method,args,url)
def header(n):
    h,r=rpc('eth_getBlockByNumber',[hex(n),False]);return dict(n=n,ts=int(h['timestamp'],16),hash=h['hash'],parent=h['parentHash'],source=r)
def boundary(ts):
    u='https://coins.llama.fi/block/ethereum/'+str(ts);raw=public.fetch(u);est=json.loads(raw)['height'];h=header(est)
    while h['ts']<ts:est+=1;h=header(est)
    p=header(est-1)
    while p['ts']>=ts:h=p;est-=1;p=header(est-1)
    assert p['hash']==h['parent'] and p['ts']<ts<=h['ts'];return dict(at=h,before=p,discovery=dict(url=u,sha256=sha(raw)))
def conf(s):
    symbol,addr,lo,hi=s;res={}
    for n in (lo,hi):
        q={}
        for k,call in [('agg','0x245a7bfc'),('phase','0x58303b10'),('decimals','0x313ce567')]:
            z,r=rpc('eth_call',[dict(to=addr,data=call),hex(n)]);q[k]=dict(value=z,source=r)
        res[str(n)]=q
    a,b=res.values();assert all(a[k]['value']==b[k]['value'] for k in a)
    return symbol,dict(proxy=addr,aggregator='0x'+a['agg']['value'][-40:],decimals=int(a['decimals']['value'],16),phase=int(a['phase']['value'],16),terms=res)
def census(job):
    coin,addr,a,b,source=job
    if source=='node':
        z,r=rpc('eth_getLogs',[dict(address=addr,topics=[TOPIC],fromBlock=hex(a),toBlock=hex(b))],public.MEV)
        assert all(x['removed'] is False for x in z)
    else:
        u=public.INDEX+'?'+urlencode(dict(module='logs',action='getLogs',fromBlock=a,toBlock=b,address=addr,topic0=TOPIC,page=1,offset=1000))
        raw=public.fetch(u);j=json.loads(raw);z=j['result'];assert isinstance(z,list) and (j['status']=='1' or not z and j['message'].lower() in ('no records found','no logs found','ok'));r=dict(url=u,sha256=sha(raw))
    assert len(z)<1000 and all(x['address'].lower()==addr and x['topics'][0]==TOPIC and len(x['topics'])==3 and a<=int(x['blockNumber'],16)<=b for x in z)
    return dict(symbol=coin,start=a,end=b,provider=source,logs=sorted(public.normalize(x) for x in z),source=r)
def capture():
    bounds=[boundary(t) for t in (LO-2*86400,LO,HI)];lo=bounds[0]['at']['n'];hi=bounds[-1]['before']['n']
    with ThreadPoolExecutor(4) as e:
        meta=dict(e.map(conf,[(s,p,lo,hi) for s,p in PROXIES.items()]))
        tasks=[(s,m['aggregator'],a,min(hi,a+3999),k) for s,m in meta.items() for a in range(lo,hi+1,4000) for k in ('node','index')];pages=list(e.map(census,tasks))
    logs=[]
    for s,m in meta.items():
        two={k:sorted(q for p in pages if p['symbol']==s and p['provider']==k for q in p['logs']) for k in ('node','index')};assert two['node']==two['index']
        for n,i,tx,h,topics,data in two['node']:
            value=int.from_bytes(bytes.fromhex(topics[1][2:]),'big',signed=True);rid=int(topics[2],16);assert value>0 and len(data)==66
            logs.append(dict(coin=s,n=n,idx=i,tx=tx,hash=h,answer=value,round=rid,update=int(data,16)))
    with ThreadPoolExecutor(6) as ex:headers={r['n']:r for r in ex.map(header,sorted({h for z in logs for h in (z['n'],z['n']+12)}))}
    for z in logs:
        h=headers[z['n']];late=headers[z['n']+12];assert h['hash']==z['hash'] and z['update']<=h['ts']<late['ts'];z.update(origin=h['ts'],confirmed=late['ts'])
    return dict(registration=sha(P.read_bytes()),bounds=bounds,meta=meta,pages=pages,headers={str(k):v for k,v in headers.items()},logs=sorted(logs,key=lambda r:(r['n'],r['idx'])))
def pairs(data):
    observed={k:[] for k in PROXIES};proposals=defaultdict(list);counts=Counter();bytime=defaultdict(list)
    for q in data['logs']:bytime[q['confirmed']].append(q)
    for ts,rows in sorted(bytime.items()):
        for z in rows:observed[z['coin']].append(z)
        if not any(LO<=z['origin']<HI for z in rows):continue
        counts['confirmed_event_groups']+=1
        if not all(len(v)>=2 for v in observed.values()):counts['insufficient_previous']+=1;continue
        last={k:rr[-1] for k,rr in observed.items()}
        if max(ts-q['confirmed'] for q in last.values())>300:counts['not_simultaneously_fresh']+=1;continue
        if any(rr[-1]['round']!=rr[-2]['round']+1 for rr in observed.values()):counts['round_gap']+=1;continue
        jumps={k:D(rr[-1]['answer'])/D(rr[-2]['answer'])-1 for k,rr in observed.items()}
        side=int(all(j>LIMIT for j in jumps.values()))-int(all(j< -LIMIT for j in jumps.values()))
        if not side:counts['no_matching_cost_sized_direction']+=1;continue
        t=(ts//300+1)*300+60
        if t%28800==0 or t//28800!=(t+600)//28800:counts['funding']+=1;continue
        proposals[t].append(dict(ts=ts,t=t,side=side,prices={k:str(D(q['answer']).scaleb(-data['meta'][k]['decimals'])) for k,q in last.items()},rounds={k:q['round'] for k,q in last.items()}))
    return counts,proposals
def bars(c,lo,hi):
    u='https://api.exchange.coinbase.com/products/'+c+'-USD/candles?'+urlencode(dict(start=lo,end=hi+60,granularity=60));b=public.fetch(u);rr=sorted(v for v in json.loads(b) if lo<=v[0]<=hi)
    ok=len(rr)==(hi-lo)//60+1 and all(v[0]==lo+i*60 and v[5]>0 and 0<v[1]<=min(v[3],v[4])<=max(v[3],v[4])<=v[2] for i,v in enumerate(rr));return dict(url=u,sha256=sha(b),rows=rr,ok=ok)
def admissions(chain):
    count,proposals=pairs(chain);sub=[];last=None
    for t,items in sorted(proposals.items()):
        if len({i['side'] for i in items})>1:count['opposite_within_entry']+=1;continue
        q=items[-1];features={s:bars(s,t-120,t-120) for s in PROXIES}
        if not all(a['ok'] for a in features.values()):status='missing_feature'
        else:
            gaps={s:(D(q['prices'][s])/D(str(b['rows'][0][4]))-1) for s,b in features.items()}
            status='gap_absent' if min(j*q['side'] for j in gaps.values())<=LIMIT else 'cooldown' if last is not None and t<last+600 else 'admit'
        if status=='admit':last=t
        count[status]+=1;sub.append(dict(signal=q,features=features,status=status))
    return dict(source=sha(DOC.read_bytes()),funnel=count,proposals=sub)
def score():
    if '--capture' in sys.argv and not DOC.exists():freeze(DOC,capture())
    ds=read(DOC);assert ds['registration']==sha(P.read_bytes())
    if '--capture' in sys.argv and not QUOTE.exists():freeze(QUOTE,admissions(ds))
    sel=read(QUOTE);assert sel['source']==sha(DOC.read_bytes());evidence=[]
    for event in sel['proposals']:
        if event['status']!='admit':continue
        sig=event['signal'];t=sig['t'];ex={s:bars(s,t,t+600) for s in PROXIES}
        if not all(b['ok'] for b in ex.values()):evidence.append(dict(t=t,ex=ex,state='missing_price'));continue
        y=sum(D(str(r['rows'][-1][3]))/D(str(r['rows'][0][3]))-1 for r in ex.values())/2;cost=(2+y)*D('.00089')
        evidence.append(dict(t=t,ex=ex,state='measured',market_return=str(y),side=sig['side'],gross=str(y*sig['side']),net=str(y*sig['side']-cost),stress=str(y*sig['side']-D('1.5')*cost)))
    measured=[e for e in evidence if e['state']=='measured'];qual=len(measured)==len(evidence) and len(measured)>=5 and len({e['t']//86400 for e in measured})>=2 and sum(D(e['stress']) for e in measured)>0
    result=dict(admission_source=sha(QUOTE.read_bytes()),outcomes=evidence,qualifies=qual,orders=0);freeze(OUT,result)
    print('logs',Counter(z['coin'] for z in ds['logs'] if LO<=z['origin']<HI),'funnel',sel['funnel'],'scored',len(measured),'qualified',qual)
if __name__=='__main__':score()
