"""Independent source-memory, pair formation, costs, controls and protected exit audit."""
from collections import defaultdict,Counter
from fractions import Fraction as F
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip,json
from btc_print_check_replay import leg

HERE=Path(__file__).resolve().parent
def read(name):return json.loads(gzip.decompress((HERE/name).read_bytes()))
def close(a,b):assert isclose(float(a),float(b),abs_tol=1e-8)


def audit():
    q=read("memory_state_source.json.gz");z=read("memory_state_results.json.gz");assert z["orders"]==0 and q["passes"]
    assert z["source_sha256"]==sha256((HERE/"memory_state_source.json.gz").read_bytes()).hexdigest()
    assert z["endpoint_pack_sha256"]==sha256((HERE/"openlot_census_prices.json.gz").read_bytes()).hexdigest()
    assert q["protocol"]==sha256((HERE/"memory_state_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    peers=q["peer_families"];assert len(peers)==len(set(peers))==10 and set(peers).isdisjoint({5068,2078,4785,5364,5233})
    peer_stream=defaultdict(set);allowed={}
    for r in read("openlot_results.json.gz")["configs"]:
        if r["id"] in peers and r["adverse_both_positive"]:
            n,s=allowed.setdefault(r["id"],(r["minutes"],set()))
            s.update(("BTCUSD","ETHUSD") if " + " in r["market"] else (r["market"],))
    for r in read("openlot_census_entries.json.gz")["entries"]:
        if r["id"] not in peers:continue
        n,coins=allowed[r["id"]]
        for seg in r["results"]:
            sym=seg["s"]
            if seg["period"]=="nov28_dec02" and sym in coins:
                for event in seg["entries"]:peer_stream[sym].add(event[0]//1000+n*60)
    px=read("openlot_census_prices.json.gz");checked=0
    for symbol,a in q["assets"].items():
        dates=dict(a["warm"]);memory=None;want={}
        for now,v in sorted(dates.items()):
            hist=[dates.get(k) for k in range(now-13*3600,now+1,3600)]
            if None in hist:memory=None;continue
            vals=[F(x) for x in hist]
            dev=(14*vals[-1]-sum(vals))*10000/(14*vals[-1])
            if -3<dev<3:memory=1;continue
            if abs(dev)>54:memory=-1;continue
            t=now+300
            if memory and 1795824000<=t<1796169600:want[t]=(memory,dev)
        listed={r["t"]:(r["sign"],F(r["deviation"])) for r in a["clocks"]}; assert listed==want
        peer_clock={t:any(t-3900<x<=t-300 for x in peer_stream[symbol]) for t in want}
        assert peer_clock=={r["t"]:r["peer"] for r in a["clocks"]}
        pool=set(want);pairs=[]
        while True:
            options=[]
            for t in pool:
                if want[t][0]!=1:continue
                for u in pool:
                    if want[u][0]!=-1:continue
                    x,y=want[t][1],want[u][1];diff=abs(abs(x)-abs(y))
                    if (x>0)==(y>0) and (x<0)==(y<0) and diff<=F(59,10):
                        options.append((diff,max(t,u),t,u))
            if not options:break
            diff,_,t,u=min(options);pairs.append([t,u,str(diff)]);pool-={t,u}
        assert pairs==a["pairs"]
        for venue,rows in z["pairs"][symbol].items():
            data=px["prices"][venue][symbol];qty=3*F(px["products"][venue][symbol]["contract_value"])
            for (t,u,_),r in zip(pairs,rows,strict=True):
                assert [t,u]==[r["long"],r["short"]] and (peer_clock[t] and peer_clock[u])==r["peers"]
                lookup=[data.get(str(v)) for v in (t,t+600,u,u+600)]
                if any(not v or v[0]<=0 or v[1]<3 for v in lookup):
                    assert r["status"]=="missing";continue
                assert r["status"]=="priced"
                a0,a1,b0,b1=[F(str(x[0])) for x in lookup];turn=qty*(a0+a1+b0+b1)
                close(10000*((a1-a0)/a0-(b1-b0)/b0),r["spread_bps"])
                for arm,sides in {"candidate":(1,-1),"reversed":(-1,1),"long":(1,1),"short":(-1,-1)}.items():
                    pnl=qty*(sides[0]*(a1-a0)+sides[1]*(b1-b0));cost=turn*F(89,100000)
                    vals=r["arms"][arm];close(pnl,vals["gross"]);close(pnl-cost,vals["net"]);close(pnl-F(3,2)*cost,vals["stress"])
                    checked+=1
    basket_checks=0;meta=read("openlot_802_market.json.gz")["products"];tapes=defaultdict(lambda:defaultdict(dict))
    for name,h in z["cohort_archives"].items():
        assert sha256((HERE/name).read_bytes()).hexdigest()==h
        v="demo" if "_demo_" in name else "production"
        for p in read(name):
            for row in p["rows"]:tapes[v][p["symbol"]][row[0]]=row
    directions={r["t"]:r["sign"] for r in q["assets"]["BTCUSD"]["clocks"]}
    for v,m in z["cohort"].items():
        for mode,b in m.items():
            vals=[]
            for t,status,amount,_,_ in b["outcomes"]:
                if status!="modeled":continue
                direction=1 if mode=="all_long" else directions[t]*(-1 if mode=="reversed" else 1)
                total=0
                for s in ("BTCUSD","ETHUSD","SOLUSD","XRPUSD"):
                    state,l=leg(tapes[v],meta[v][s],s,t,direction);assert state=="modeled"
                    total+=l["net"];basket_checks+=1
                close(total,amount);vals.append(total)
            assert len(vals)==b["standalone"]["closed"] and sum(x>0 for x in vals)==b["standalone"]["wins"]
            if vals:close(sum(vals),b["standalone"]["totals"]["net"])
    return dict(pair_arms_checked=checked,protected_legs_checked=basket_checks)


if __name__=="__main__":print(audit())
