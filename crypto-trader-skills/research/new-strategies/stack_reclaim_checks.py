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
 pack=SRC/"stack_reclaim_results.json.gz"
 assert sha256(pack.read_bytes()).hexdigest()=="d52b292d4bb56d72be624255485c2cad11f4d5b38a7b8dd068715d1d37ca03b2"
 z=load(pack);doc=(SRC/"stack_reclaim_protocol.md").read_bytes().replace(b"\r\n",b"\n")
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
            ks=[q for i,q in seg];c=[bars[q][0] for q in ks];v=[bars[q][1] for q in ks]
            def all_ema(n):
                alpha=2/(n+1)
                return [c[0]*(1-alpha)**j+sum(alpha*(1-alpha)**(j-h)*c[h] for h in range(1,j+1)) for j in range(len(c))]
            e3,e7,e13=[all_ema(n) for n in (3,7,13)]
            runs=[];full=[]
            for i,k in enumerate(ks):
                ordered=1 if e3[i]>e7[i]>e13[i] else -1 if e3[i]<e7[i]<e13[i] else 0
                full.append(ordered if ordered*(c[i]-e3[i])>0 else 0)
                shallow=ordered if ordered*(c[i]-e3[i])<=0 and ordered*(c[i]-e13[i])>0 else 0
                runs.append(shallow)
                if i<12:continue
                ds=full[i];j=i-1
                if ds==0 or j<12 or not runs[j]==ds:known[k]=(0,0,c[i]);continue
                while j>=12 and runs[j]==ds:j-=1
                if j<12 or full[j]!=ds:known[k]=(0,0,c[i]);continue
                tail=j
                while j>=12 and full[j]==ds:j-=1
                ext=(max if ds==1 else min)(c[j+1:tail+1])
                known[k]=(ds,ext,c[i])
        source[s]=known
    obs={};state=Counter()
    for t in range(start+259500,start+864000,1800):
        k=t-2100
        if any(k not in q for q in source.values()):state['unknown_source']+=1;continue
        active={s:q[k] for s,q in source.items() if q[k][0]}
        if not active:state['no_reclaim']+=1;continue
        if len({x[0] for x in active.values()})>1:state['opposed']+=1;continue
        ok=all(ds*(edge-c)>0 for ds,edge,c in active.values()) and any(ds*(edge-c)>.001335*(edge+c) for ds,edge,c in active.values())
        state['qualified' if ok else 'insufficient_room']+=1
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
