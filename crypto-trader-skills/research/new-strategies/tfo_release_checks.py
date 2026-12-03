from collections import defaultdict,Counter
from itertools import groupby
from pathlib import Path
from hashlib import sha256
import sys,json,gzip,math
SRC=Path(__file__).resolve().parent;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from holdout_calendar import utc_date
from btc_print_check_replay import leg
def load(path):return json.loads(gzip.decompress(path.read_bytes()))
def exponential(x,a,initial):
    b=1-a
    return [b**(i+1)*initial+sum((a*b**(i-j)*x[j] for j in range(i+1))) for i in range(len(x))]
def check():
 pack=SRC/"tfo_release_results.json.gz"
 assert sha256(pack.read_bytes()).hexdigest()=="55ea22098edeaff8adf08127e76bff593c1ba09d4058f47ff3de1beab797d0bf"
 z=load(pack);doc=(SRC/"tfo_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")
 assert sha256(doc[:-1]+b"\r\n").hexdigest()==z["protocol"]
 product=load(SRC/'openlot_802_market.json.gz')['products'];legs=0;report={}
 for label,panel in z['blocks'].items():
    hist=defaultdict(lambda:defaultdict(dict));start=utc_date('2026-07-11' if label=='july' else '2026-11-22')
    for name,digest in panel['archive_hashes'].items():
        p=SRC/name;assert sha256(p.read_bytes()).hexdigest()==digest
        for page in load(p):
            dest=hist['demo' if '_demo_' in name else 'production'][page['symbol']]
            for r in page['rows']:assert dest.setdefault(r[0],r)==r
    b={};minutes=hist['demo']['BTCUSD'];end=start+864000
    for k in range(start,end,900):
        v=[minutes.get(t) for t in range(k,k+900,60)]
        if None in v:continue
        a=[r for r in v if r[5]>0]
        if a:b[k]=(a[-1][4],max(r[2] for r in a),min(r[3] for r in a))
    known={};breaks={}
    for _,grp in groupby(enumerate(b),lambda x:x[1]-900*x[0]):
        times=[t for i,t in grp];q=[b[t][0] for t in times];alpha=math.pi/(8*math.sqrt(2))*2
        # Impulse response for a two-pole IIR with roots r * exp(+/- ia).
        r=math.exp(-alpha);mult=1-2*r*math.cos(alpha)+r*r
        coeff=[mult*r**n*math.sin((n+1)*alpha)/math.sin(alpha) for n in range(len(q))]
        x=[(p+(q[j-1] if j>0 else 0))/2 for j,p in enumerate(q)]
        smooth=[sum(x[j]*coeff[i-j] for j in range(i+1)) for i in range(len(x))]
        eps=[s-sum(smooth[max(0,i-14):i])/14 for i,s in enumerate(smooth)]
        variance=exponential([e**2 for e in eps],2/34,0)
        osc=[e/math.sqrt(v) if v>0 else 0 for e,v in zip(eps,variance)]
        tr=[max(h-l,abs(h-q[i-1]),abs(l-q[i-1])) if i else h-l for i,(c,h,l) in enumerate(b[t] for t in times)]
        atr=exponential(tr,2/19,tr[0]);slow=exponential(atr,2/19,atr[0])
        for i in range(32,len(q)):
            known[times[i]]=True
        for _,g in groupby(range(len(q)),key=lambda i:osc[i]<-.9):
            inds=list(g);j=inds[0]
            if osc[j]>=-.9 or j<32:continue
            cand=next((i for i in inds if osc[i]>osc[i-1] and atr[i]>1.03*slow[i]),None)
            if cand is not None:
                i=cand;breaks[times[i]]=(osc[i],10000*(atr[i]-slow[i])/q[i])
    cnt=Counter();all_t={}
    for t in range(start+259200,end,300):
        if t%3600 not in (300,1200,2100):continue
        k=t-1200
        if k not in known:cnt['unknown_source']+=1;continue
        if k not in breaks:cnt['no_first_pulse']+=1;continue
        osc,bp=breaks[k];all_t[t]=(osc,bp);cnt['qualified' if bp>26.7 else 'insufficient_range_surprise']+=1
    assert set(all_t)=={e['t'] for e in panel['events']} and cnt==panel['counts']
    for e in panel['events']:
        osc,bp=all_t[e['t']]
        assert math.isclose(osc,e['source']['tfo'],abs_tol=1e-8) and math.isclose(bp,e['source']['excess_bp'],abs_tol=1e-8) and e['ok']==(bp>26.7)
    for venue,arms in panel['models']['mechanical'].items():
        for arm,m in arms.items():
            for e in m['events']:
                if e['standalone']['status']!='modeled':continue
                ps=[]
                for sym in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                    status,val=leg(hist[venue],product[venue][sym],sym,e['t'],1 if arm=='candidate' else -1)
                    assert status=='modeled';ps.append(val['net']);legs+=1
                assert math.isclose(sum(ps),e['standalone']['net'],abs_tol=1e-9)
    report[label]=dict(cnt)
 print(dict(schedule=1008,priced_arm_legs=legs,counts=report))
if __name__=='__main__':check()
