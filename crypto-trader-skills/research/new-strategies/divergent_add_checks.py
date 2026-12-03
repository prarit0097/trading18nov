from collections import Counter,defaultdict
from itertools import groupby
from pathlib import Path
from hashlib import sha256
import gzip,json,math,sys
SRC=Path(__file__).resolve().parent;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from holdout_calendar import utc_date
from btc_print_check_replay import leg
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def ema(data):return [data[0]*.5**i+sum(.5**(1+i-j)*data[j] for j in range(1,i+1)) for i in range(len(data))]
def source(m,begin):
    bars={}
    for k in range(begin,begin+864000,1800):
        a=[m.get(u) for u in range(k,k+1800,60)]
        if not all(a):continue
        a=[r for r in a if r[5]>0]
        if a:bars[k]=a[-1][4],max(r[2] for r in a),min(r[3] for r in a)
    known={}
    for _,seg in groupby(enumerate(bars),lambda x:x[1]-1800*x[0]):
        times=[t for i,t in seg];raw={}
        for i in range(20,len(times)):
            w=[bars[t] for t in times[i-20:i+1]];lo=min(v[2] for v in w);hi=max(v[1] for v in w)
            if hi>lo:raw[i]=100*(w[-1][0]-lo)/(hi-lo)
        for _,sg in groupby(enumerate(raw),lambda x:x[1]-x[0]):
            indices=[i for j,i in sg];vals=[raw[i] for i in indices]
            if len(vals)<6:continue
            ks=[sum(vals[i-2:i+1])/3 for i in range(2,len(vals))]
            ds=[sum(ks[i-2:i+1])/3 for i in range(2,len(ks))]
            a=ema([(k+d)/2 for k,d in zip(ks[2:],ds,strict=True)]);b=ema(a)
            signals={}
            for i in range(1,len(a)):
                side=1 if a[i-1]<b[i-1] and a[i]>b[i] and b[i]<20 else -1 if a[i-1]>b[i-1] and a[i]<b[i] and b[i]>80 else 0
                t=times[indices[i+4]];known[t]=None
                if side:
                    signals[i]=side
                    past=[j for j in range(i) if b[j]>80] if side==1 else [j for j in range(i) if b[j]<20]
                    after=max(past,default=-1)
                    chain=[j for j,v in signals.items() if v==side and j>after]
                    first_index=chain[0];ft=times[indices[first_index+4]]
                    firstp=bars[ft][0];room=side*(firstp-bars[t][0]);delta=side*(b[i]-b[first_index])
                    known[t]=(len(chain),side,ft,room,delta,bars[t][0]+firstp)
    return known
def run():
    pack=SRC/"divergent_add_results.json.gz"
    assert sha256(pack.read_bytes()).hexdigest()=="106ab0068c75ea17375b99530773f80bfd690271d20b6955898ae5a5289f7a17"
    z=load(pack);doc=(SRC/"divergent_add_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(doc[:-1]+b"\r\n").hexdigest()==z["protocol"]
    terms=load(SRC/'openlot_802_market.json.gz')['products'];legs=0;days={}
    for label,block in z['blocks'].items():
        hist=defaultdict(lambda:defaultdict(dict));begin=utc_date('2026-07-11' if label=='july' else '2026-11-22')
        for n,h in block['archive_hashes'].items():
            f=SRC/n;assert sha256(f.read_bytes()).hexdigest()==h
            for page in load(f):
                series=hist['demo' if '_demo_' in n else 'production'][page['symbol']]
                for r in page['rows']:assert series.setdefault(r[0],r)==r
        sources={s:source(hist['demo'][s],begin) for s in ('BTCUSD','ETHUSD')}
        for mode,ordinal in [('first',1),('second',2)]:
            actual={e['t']:e for e in block['events'][mode]};recovered=set();counts=Counter()
            for t in range(begin+259500,begin+864000,1800):
                k=t-2100
                if any(k not in m for m in sources.values()):counts['unknown_source']+=1;continue
                matched={s:m[k] for s,m in sources.items() if m[k] and m[k][0]==ordinal}
                if not matched:counts['absent']+=1;continue
                if len({x[1] for x in matched.values()})>1:counts['conflicted']+=1;continue
                ok=mode=='first' or (all(x[3]>0 and x[4]>0 for x in matched.values()) and any(x[3]>.001335*x[5] for x in matched.values()))
                e=actual[t];assert ok==e['ok'] and set(matched)==set(e['anchors']);recovered.add(t)
                for s,(_,ds,ft,room,db,_) in matched.items():
                    a=e['anchors'][s];assert a['first']['t']==ft and a['side']==ds and math.isclose(room,a['room'],abs_tol=1e-9) and math.isclose(db,a['osc_change'],abs_tol=1e-8)
                counts['selected' if ok else 'divergence_failed' if any(x[3]<=0 or x[4]<=0 for x in matched.values()) else 'room_failed']+=1
            assert recovered==set(actual) and counts==block['counts'][mode]
        for typ in ('first','second'):
            events={e['t']:e for e in block['events'][typ]}
            for v,arms in block['models'][typ].items():
                for arm,acc in arms.items():
                    for x in acc['events']:
                        if x['standalone']['status']!='modeled':continue
                        ds=next(iter(events[x['t']]['sides'].values()));ds=1 if arm=='all_long' else ds if arm=='candidate' else -ds
                        vals=[]
                        for s in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                            st,p=leg(hist[v],terms[v][s],s,x['t'],ds);assert st=='modeled';vals.append(p['net']);legs+=1
                        assert math.isclose(sum(vals),x['standalone']['net'],abs_tol=1e-8)
        days[label]=block['counts']
    print(dict(clocks=672,priced_leg_checks=legs,primary={k:v['second']['selected'] for k,v in days.items()}))
if __name__=='__main__':run()
