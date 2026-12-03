from pathlib import Path
from hashlib import sha256
from collections import defaultdict,Counter
from decimal import Decimal as D
from math import isclose
from itertools import groupby
import sys,json,gzip
SRC=Path(__file__).resolve().parent;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from btc_print_check_replay import leg
from holdout_calendar import utc_date
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def verify():
    pack=SRC/"floor_break_results.json.gz"
    assert sha256(pack.read_bytes()).hexdigest()=="1df6b19f6343cbd2ef3f79d646855ea316b250b610805e06eaca535c89510ab8"
    z=load(pack)
    assert z["source"]=="12b74884ad6d19079d6c3ac5e400dfd9850dd3d1a1a68a72d63f4a501e84fd50"
    protocol=(SRC/"floor_break_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(protocol[:-1]+b"\r\n").hexdigest()==z["protocol"]
    meta=load(SRC/'openlot_802_market.json.gz')['products']
    out={};legs=0
    for block,b in z['blocks'].items():
        t0=utc_date('2026-07-11' if block=='july' else '2026-11-22'); allbars={};broken={}; byvenue=defaultdict(lambda:defaultdict(dict))
        for name,h in b['archives'].items():
            path=SRC/name;assert sha256(path.read_bytes()).hexdigest()==h
            for page in load(path):
                dest=byvenue['demo' if '_demo_' in name else 'production'][page['symbol']]
                for r in page['rows']:assert dest.setdefault(r[0],r)==r
        for sym in ('BTCUSD','ETHUSD'):
            m=byvenue['demo'][sym];bb={}
            for k in range(t0,t0+864000,900):
                rs=[m.get(x) for x in range(k,k+900,60)]
                if None in rs:continue
                a=[x for x in rs if x[5]>0]
                if a:bb[k]=D(str(a[-1][4])),min(D(str(x[3])) for x in a)
            allbars[sym]=bb;broken[sym]={}
            for _,group in groupby(enumerate(sorted(bb)),lambda r:r[1]-r[0]*900):
                times=[r[1] for r in group];skip=-1
                for i in range(19,len(times)):
                    if i<=skip:continue
                    t=times[i];cs=[bb[k][0] for k in times[i-19:i+1]]
                    if not cs[-2]<=sum(cs)/20<cs[-1]:continue
                    support=min(bb[x][1] for x in times[i-6:i+1]);risk=cs[-1]-support
                    if risk<=0:continue
                    up=cs[-1]+risk
                    j=next((j for j in range(i+1,len(times)) if bb[times[j]][0]>=up or bb[times[j]][0]<support),len(times))
                    skip=j
                    if j<len(times) and bb[times[j]][0]<support:
                        q=bb[times[j]][0];dest=support-risk;broken[sym][times[j]]=(q,dest)
        forward={};diagn={}
        for t in range(t0+259200,t0+864000,300):
            if t%3600 not in (300,1200,2100):continue
            k=t-1200
            if any(k not in allbars[s] for s in allbars):continue
            x={s:broken[s][k] for s in broken if k in broken[s]}
            if x:
                forward[t]=(set(x),all(c>d for c,d in x.values()) and any(c-d>D('.001335')*(c+d) for c,d in x.values()))
        assert forward=={e['t']:(set(e['anchors']),e['ok']) for e in b['events']}
        for venue,arms in b['models']['gated'].items():
            moves=Counter()
            for t,(symbols,ok) in forward.items():
                if not ok:continue
                for sym in symbols:
                    m=byvenue[venue][sym];p=m.get(t);q=m.get(t+600)
                    if p is None or q is None or min(p[5],q[5])<3:moves['unknown']+=1;continue
                    d=p[1]-q[1]
                    moves['down' if d>0 else 'up' if d<0 else 'flat']+=1
                    if d>D('.001335')*(D(str(p[1]))+D(str(q[1]))):moves['down_over_stress']+=1
            diagn[venue]=dict(moves)
            for arm,vs in arms.items():
                for event in vs['events']:
                    r=event['standalone']
                    if r['status']!='modeled':continue
                    calc=[]
                    for sym in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                        status,p=leg(byvenue[venue],meta[venue][sym],sym,event['t'],-1 if arm=='candidate' else 1)
                        assert status=='modeled';calc.append(p);legs+=1
                    assert isclose(sum(a['net'] for a in calc),r['net'],abs_tol=1e-9)
        out[block]=diagn
    print(dict(verified_clocks=1008,verified_priced_arm_legs=legs,signal_anchor_endpoint_moves=out))
if __name__=='__main__':verify()
