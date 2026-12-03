import json,gzip,math,sys,statistics
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import groupby
from pathlib import Path
SRC=Path(__file__).resolve().parent;sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from holdout_calendar import utc_date
from btc_print_check_replay import leg
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def verify():
 pack=SRC/"band_excess_results.json.gz";assert sha256(pack.read_bytes()).hexdigest()=="87c61cba21ec04a5af82ca592665b15a9dcc3d81807f93a325cfecde730842a4"
 z=load(pack);doc=(SRC/"band_excess_protocol.md").read_bytes().replace(b"\r\n",b"\n")
 assert sha256(doc[:-1]+b"\r\n").hexdigest()==z["protocol"]
 terms=load(SRC/'openlot_802_market.json.gz')['products'];legs=0;touches={}
 for label,b in z['blocks'].items():
    tape=defaultdict(lambda:defaultdict(dict));start=utc_date('2026-07-11' if label=='july' else '2026-11-22');source={}
    for file,expected in b['archive_hashes'].items():
        p=SRC/file;assert sha256(p.read_bytes()).hexdigest()==expected
        for page in load(p):
            d=tape['demo' if '_demo_' in file else 'production'][page['symbol']]
            for r in page['rows']:assert d.setdefault(r[0],r)==r
    for s in ('BTCUSD','ETHUSD'):
        minute=tape['demo'][s];bars={}
        for k in range(start,start+864000,1800):
            rs=[minute.get(q) for q in range(k,k+1800,60)]
            if None in rs:continue
            act=[r for r in rs if r[5]>0]
            if act:bars[k]=(act[-1][4],sum(r[5] for r in act))
        known={}
        for _,seg in groupby(enumerate(bars),lambda z:z[1]-1800*z[0]):
            ks=[q for i,q in seg];c=[bars[q][0] for q in ks];v=[bars[q][1] for q in ks];diff=[y-x for x,y in zip(c,c[1:])]
            directions={}
            for i in range(19,len(ks)):
                weights=[(13/14)**(i-14)]*14+[(13/14)**(i-j-1) for j in range(14,i)]
                u=sum(w*max(d,0) for w,d in zip(weights,diff[:i],strict=True));l=sum(w*max(-d,0) for w,d in zip(weights,diff[:i],strict=True))
                if not u+l:continue
                mid=statistics.mean(c[i-19:i+1]);std=statistics.pstdev(c[i-19:i+1]);r=100*u/(u+l)
                ds=1 if c[i]<mid-2*std and r<30 else -1 if c[i]>mid+2*std and r>70 else 0
                if v[i]<=statistics.mean(v[i-19:i+1]):ds=0
                directions[i]=ds
                if i-1 in directions:
                    edge=mid-2*ds*std
                    known[ks[i]]=(ds if ds!=directions[i-1] else 0,edge,c[i])
        source[s]=known
    obs={};state=Counter()
    for t in range(start+259500,start+864000,1800):
        k=t-2100
        if any(k not in q for q in source.values()):state['unknown_source']+=1;continue
        active={s:q[k] for s,q in source.items() if q[k][0]}
        if not active:state['no_first_excursion']+=1;continue
        if len({x[0] for x in active.values()})>1:state['opposed']+=1;continue
        ok=any(ds*(edge-c)>.001335*(edge+c) for ds,edge,c in active.values())
        state['qualified' if ok else 'insufficient_excess']+=1
        obs[t]=(active,ok)
    assert state==b['counts'] and sum(state.values())==336
    assert set(obs)=={e['t'] for e in b['events']}
    for e in b['events']:
        active,ok=obs[e['t']]
        assert set(active)==set(e['anchors']) and ok==e['ok']
        for s,(ds,edge,c) in active.items():
            assert ds==e['anchors'][s]['side'] and math.isclose(edge,float(e['anchors'][s]['edge']),rel_tol=1e-13)
    for venue in ('demo','production'):
        stats=Counter();atopen=0
        for t,(active,ok) in obs.items():
            if not ok:continue
            for s,(ds,edge,c) in active.items():
                path=[tape[venue][s].get(u) for u in range(t,t+600,60)]
                hit=any((q[2]>=edge if ds==1 else q[3]<=edge) for q in path if q and q[5]>0)
                allact=all(q and q[5]>0 for q in path)
                stats['reached' if hit else 'no_touch' if allact else 'unknown']+=1
                if path[0] and path[0][5]>0 and ds*(path[0][1]-edge)>=0:atopen+=1
        touches[(label,venue)]=(dict(stats),atopen)
        assert stats==b['hits']['gated'][venue]
        for arm,m in b['models']['gated'][venue].items():
            for row in m['events']:
                if row['standalone']['status']!='modeled':continue
                side=next(iter(obs[row['t']][0].values()))[0];side=1 if arm=='all_long' else side if arm=='candidate' else -side
                ps=[]
                for s in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                    status,v=leg(tape[venue],terms[venue][s],s,row['t'],side);assert status=='modeled';ps.append(v['net']);legs+=1
                assert math.isclose(sum(ps),row['standalone']['net'],abs_tol=1e-9)
 print(dict(schedule=672,priced_comparator_legs=legs,observed_edge_and_already_beyond=touches))
if __name__=='__main__':verify()
