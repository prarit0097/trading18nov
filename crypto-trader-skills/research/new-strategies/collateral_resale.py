"""Canonical Compound collateral purchases and same-tx primary-pool WETH disposal."""
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlencode
from statistics import median
import hashlib,json,sys,time
import requests
from claims_move_sources import read,freeze,sha
ROOT=Path(__file__).resolve().parent;CACHE=Path('F:/Trade-research-scratch/collateral-resale');CACHE.mkdir(exist_ok=True,parents=True)
PROTO=ROOT/'collateral_resale_protocol.md';DOC=ROOT/'collateral_resale_chain.json.gz';OUT=ROOT/'collateral_resale_results.json.gz';BOUNDS=ROOT/'event_lending_chain.json.gz'
USDC='0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48';WETH='0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
COMET='0xc3d688b66703497daa19211eedff47f25384cdc3';POOL='0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640';BUY='0xf891b2a411b0e66a5f0a6ff1368670fefa287a13f541eb633a386a1a9cc7046b';SWAP='0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
INDEX='https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api';MEV='https://rpc.mevblocker.io';DRPC='https://eth.drpc.org';PAD='0x'+WETH[2:].rjust(64,'0')
def canonical(o):return json.dumps(o,separators=(',',':'),sort_keys=True).encode()
def fetch(url,p=None):
    req=None if p is None else canonical(p);f=CACHE/(sha(canonical([url,p]))+'.raw')
    if f.exists():return f.read_bytes()
    for i in range(3):
        try:
            resp=requests.get(url,timeout=13) if p is None else requests.post(url,json=p,timeout=13)
            resp.raise_for_status();b=resp.content;j=json.loads(b)
            if isinstance(j,dict) and (j.get('error') or j.get('message')=='NOTOK'):raise ValueError(str(j)[:170])
            f.write_bytes(b);return b
        except (requests.RequestException,ValueError) as e:
            if i==2:raise
            time.sleep(i+1)
def rpc(method,args,url=MEV):
    p=dict(id=1,jsonrpc='2.0',method=method,params=args);b=fetch(url,p);j=json.loads(b);assert j.get('result') is not None
    return j['result'],dict(url=url,request=p,sha256=sha(b))
def header(n):
    h,rec=rpc('eth_getBlockByNumber',[hex(n),False],DRPC);return dict(n=n,h=h['hash'],ts=int(h['timestamp'],16),parent=h['parentHash'],source=rec)
def normalize(z):return [int(z['blockNumber'],16),int(z['logIndex'],16),z['transactionHash'].lower(),z['blockHash'].lower(),z['topics'],z['data']]
def listing(job):
    lo,hi,api=job
    if api=='node':
        filt=dict(address=COMET,topics=[BUY,None,PAD],fromBlock=hex(lo),toBlock=hex(hi));raw,rec=rpc('eth_getLogs',[filt]);assert all(not a['removed'] for a in raw)
    else:
        url=INDEX+'?'+urlencode(dict(module='logs',action='getLogs',fromBlock=lo,toBlock=hi,address=COMET,topic0=BUY,topic2=PAD,topic0_2_opr='and',page=1,offset=1000))
        b=fetch(url);j=json.loads(b);raw=j['result'];assert isinstance(raw,list) and (j['status']=='1' or (not raw and j['message'].lower() in ('no records found','no logs found','ok')));rec=dict(url=url,sha256=sha(b))
    assert len(raw)<1000 and all(z['address'].lower()==COMET and lo<=int(z['blockNumber'],16)<=hi and z['topics'][0]==BUY and z['topics'][2]==PAD for z in raw)
    return dict(start=lo,end=hi,provider=api,logs=sorted(map(normalize,raw)),source=rec)
def signed(word):return int.from_bytes(bytes.fromhex(word),'big',signed=True)
def purchase(job):
    tx,group=job;n=group[0][0];receipt,rec=rpc('eth_getTransactionReceipt',[tx],DRPC);assert receipt['status']=='0x1' and receipt['transactionHash']==tx
    logs=receipt['logs'];buys=sorted(normalize(l) for l in logs if l['address'].lower()==COMET and len(l['topics'])==3 and l['topics'][0]==BUY and l['topics'][2]==PAD)
    assert group==buys and all(l[0]==n and l[3]==receipt['blockHash'] for l in group)
    h=header(n);c=header(n+12);assert group[0][3]==h['h'] and c['ts']>h['ts']
    witness=[normalize(l) for l in logs if l['address'].lower()==POOL and l['topics'][0]==SWAP]
    usdc=sum(int(l[5][2:66],16) for l in group);weth=sum(int(l[5][66:],16) for l in group);assert usdc>0 and weth>0 and all(len(l[5])==130 for l in group)
    a0=sum(signed(l[5][2:66]) for l in witness);a1=sum(signed(l[5][66:130]) for l in witness);ts=(c['ts']//300+1)*300+60
    day=datetime.fromtimestamp(ts,timezone.utc).date();last_fri=day.weekday()==4 and (day+timedelta(days=7)).month!=day.month
    veto=[]
    if not (a0<0<a1):veto.append('no_signed_sale')
    if abs(a1-weth)*100>weth:veto.append('weth_amount_mismatch')
    if usdc<100_000*10**6:veto.append('below_USDC_100k')
    if a1<=0 or (-a0)*weth*100_000<=100_267*a1*usdc:veto.append('no_26_7bp_resale_premium')
    if ts%28800==0 or ts//28800!=(ts+600)//28800:veto.append('funding')
    if last_fri or (day+timedelta(days=1)).weekday()==4 and (datetime.fromtimestamp(ts+600,timezone.utc).date()!=day) and (day+timedelta(days=8)).month!=day.month:veto.append('excluded_expiry_date')
    return dict(tx=tx,receipt=rec,buys=group,swaps=witness,origin=h,confirmation=c,t=ts,usdc_paid=usdc,weth_bought=weth,pool_delta0=a0,pool_delta1=a1,veto=veto)
def collect():
    old=read(BOUNDS)['blocks']['september'];lo=old['first']['at']['n'];hi=old['last']['before']['n'];refs=[header(lo),header(hi),header(hi+1)]
    assert refs[0]['h']==old['first']['at']['hash'] and refs[1]['h']==old['last']['before']['hash'] and refs[2]['parent']==refs[1]['h']
    terms={}
    for name,to,sig,expected in [('base',COMET,'0xc55dae63',USDC),('token0',POOL,'0x0dfe1681',USDC),('token1',POOL,'0xd21220a7',WETH),('fee',POOL,'0xddca3f43','0x1f4')]:
        v,r=rpc('eth_call',[dict(to=to,data=sig),hex(hi)],DRPC);assert int(v,16)==int(expected,16)
        terms[name]=dict(value=v,source=r)
    tasks=[(n,min(hi,n+4999),a) for n in range(lo,hi+1,5000) for a in ('node','index')]
    with ThreadPoolExecutor(5) as ex:pages=list(ex.map(listing,tasks))
    bysource={k:sorted(rec for page in pages if page['provider']==k for rec in page['logs']) for k in ('node','index')};assert bysource['node']==bysource['index']
    bytx=defaultdict(list)
    for row in bysource['node']:bytx[row[2]].append(row)
    with ThreadPoolExecutor(4) as ex:det=list(ex.map(purchase,bytx.items()))
    within=[x for x in det if old['period_start']<=x['origin']['ts']<old['period_end']]
    return dict(registration=sha(PROTO.read_bytes()),bound_source=sha(BOUNDS.read_bytes()),range_start=lo,range_end=hi,period_start=old['period_start'],period_end=old['period_end'],headers=refs,terms=terms,pages=pages,prefix_count=len(det)-len(within),purchases=within)
def run():
    if '--capture' in sys.argv and not DOC.exists():freeze(DOC,collect())
    pack=read(DOC);assert sha(PROTO.read_bytes())==pack['registration']
    tx=pack['purchases'];off=sorted(set(z['t'] for z in tx if not z['veto']));times=[]
    for t in off:
        if not times or t>=times[-1]+600:times.append(t)
    source=dict(n=len(tx),same_tx_swaps=sum(bool(q['swaps']) for q in tx),actual_sale=sum(q['pool_delta0']<0<q['pool_delta1'] for q in tx),veto_counts=Counter(r for q in tx for r in q['veto']),calls=times,days=len({t//86400 for t in times}),market=[])
    for t in times:
        ref={}
        for c in ('BTC','ETH'):
            u='https://api.exchange.coinbase.com/products/'+c+'-USD/candles?'+urlencode(dict(start=t,end=t+660,granularity=60));b=fetch(u);rows=sorted(a for a in json.loads(b) if t<=a[0]<=t+600)
            assert len(rows)==11 and all(z[0]==t+i*60 and z[5]>0 for i,z in enumerate(rows));ref[c]=dict(url=u,sha256=sha(b),rows=rows,move=str(D(str(rows[-1][3]))/D(str(rows[0][3]))-1))
        y=sum(D(k['move']) for k in ref.values())/2;cost=(2+y)*D('.001335');source['market'].append(dict(t=t,reference=ref,y=str(y),short_net_stress=str(-y-cost)))
    vals=source['market'];source['admit']=len(vals)>=5 and source['days']>=2 and median(abs(D(a['y'])) for a in vals)>D('.00267') and sum(D(a['short_net_stress']) for a in vals)>0
    freeze(OUT,dict(chain=sha(DOC.read_bytes()),development=source));print({k:v for k,v in source.items() if k!='market'})
if __name__=='__main__':run()
