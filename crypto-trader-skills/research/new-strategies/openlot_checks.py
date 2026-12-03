"""Independent optional TA-Lib signal and leg-price/fee replication using only the saved evidence."""
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from pathlib import Path
import gzip,json,math,sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,"F:/Trade-research-scratch/openlot-audit/site")
import numpy as np
import talib
def load(name):return json.loads(gzip.decompress((HERE/name).read_bytes()))
def close(a,b):assert math.isclose(float(a),float(b),abs_tol=1e-7,rel_tol=1e-9),(a,b)
def d(x):return D(str(x))

def open_lots():
    trace=load("openlot_traces.json.gz")["traces"];data=load("openlot_results.json.gz");n=0
    for c in data["configs"]:
        for a in c["windows"]:
            if not a.get("segments"):
                assert a["unsettled"]==0;continue
            v=trace[str(c["id"])]
            r=next(x for x in v["results"] if x["market"]==c["market"] and x["period"].split()[-1]==a["period"])
            assert r["trades"]==a["closes"] and r["unsettled"]==a["unsettled"]
            stressed=d(r["gross"])-D("1.5")*(d(r["fees"])+d(r["execution"]));close(stressed,a["realized_stress"])
            mark=adverse=stressed
            for seg in a["segments"]:
                row=seg["terminal"];assert not seg["lots"] or row["volume"]>0
                for lot in seg["lots"]:
                    qty,price=d(lot["size"]),d(lot["p"])
                    def value(x):return qty*(x-price)-abs(qty)*(x+price)*D(".001335")
                    edges=[value(d(row[k])) for k in ("high","low")]
                    mark+=value(d(row["close"]));adverse+=min(edges);n+=1
            close(mark,a["marked_net"]);close(adverse,a["adverse_net"])
    assert n==200
    return n

def sites(raw,start,end):
    by={int(t):(c,v) for t,c,v in raw}
    groups=[];group=[]
    for t in range(start-172800,end,900):
        chunk=[by.get(t+i) for i in (0,300,600)]
        valid=[x for x in chunk if x and x[1]>0]
        if None in chunk or not valid:
            if group:groups.append(group);group=[]
        else:group.append((t+900,valid[-1][0]))
    if group:groups.append(group)
    result={}
    for g in groups:
        a=talib.RSI(np.array([q[1] for q in g],dtype=float),timeperiod=14)
        prev=None;latest=None
        for (when,_),r in zip(g,a):
            if np.isnan(r):continue
            if prev is not None:
                if prev>=30>r:latest=(1,when)
                if prev<=60<r:latest=(-1,when)
            if latest:result[when]=latest
            prev=r
    return result

def returns(t,s,side,info,series,product):
    tr,mk=series[s],series["MARK:"+s];opening=tr[t];assert opening[4]>=3
    start=d(opening[0]);tick=d(product["tick_size"]);q=3*d(product["contract_value"])
    stop=(start*(1-side*D(".01"))/tick).to_integral_value(rounding=ROUND_FLOOR if side==1 else ROUND_CEILING)*tick
    target=(start*(1+side*D(".02"))/tick).to_integral_value(rounding=ROUND_CEILING if side==1 else ROUND_FLOOR)*tick
    expected_time=t+600;reason="deadline"
    for u in range(t,t+600,60):
        o,h,l=map(d,mk[u][:3]);lo,hi=sorted((stop,target))
        if l>lo and h<hi:continue
        if (side==1 and o>=target) or (side==-1 and o<=target):reason="target"
        elif (side==1 and l<=stop) or (side==-1 and h>=stop):reason="stop"
        else:reason="target"
        expected_time=u+60;break
    assert expected_time==info["exit_evidence_clock"] and reason==info["reason"]
    out=tr[expected_time];assert out[4]>=3
    px=d(out[0])
    if reason=="target":px=min(px,target) if side>0 else max(px,target)
    for actual,value in ((info["entry"],start),(info["exit"],px),(info["gross"],side*q*(px-start)),
                         (info["fee"],q*(px+start)*D(".00059")),(info["drag"],q*(px+start)*D(".00030"))):
        close(actual,value)

def verify():
    results=load("openlot_802_results.json.gz");pack=load("openlot_802_market.json.gz");rpt=Counter()
    assert results["portable_sha256"]==sha256((HERE/"openlot_802_market.json.gz").read_bytes()).hexdigest()
    for b in results["blocks"].values():
        by={s:sites(raw,b["start"],b["end"]) for s,raw in pack["signal_5m"].items()}
        offers={}
        for t in range(b["start"],b["end"],300):
            if t%3600 not in (300,1200,2100):continue
            rtn=t-300
            eligible=sorted(((s,m[rtn]) for s,m in by.items() if rtn in m and rtn-m[rtn][1]<=86400),key=lambda e:(-e[1][1],e[0]))[:4]
            if len(eligible)==4 and eligible[0][1][1]==rtn:offers[t]={s:sign for s,(sign,_) in eligible}
            rpt["scheduled"]+=1
        assert offers=={e["t"]:e["sides"] for e in b["offers"]};rpt["verified_offers"]+=len(offers)
        for venue,scores in b["venues"].items():
            bars={s:{a[0]:a[1:] for a in records} for s,records in pack["execution_1m"][venue].items()}
            for model,table in scores.items():
                for kind in ("account","standalone"):
                    stopped=False;net=0;count=0
                    for e in table["events"]:
                        v=e[kind];t=e["t"]
                        if kind=="account" and stopped:assert v["status"]=="suspended"
                        if v["status"]=="unresolved_exit":stopped=True
                        if v["status"]!="modeled":continue
                        for s,k in v["legs"].items():
                            side=offers[t][s] if model=="candidate" else 1 if model=="all_long" else -offers[t][s]
                            returns(t,s,side,k,bars,pack["products"][venue][s]);rpt["costed_legs_including_controls_and_duplicate_modes"]+=1
                        close(v["net"],sum(k["net"] for k in v["legs"].values()));net+=v["net"];count+=1
                    assert count==table[kind]["closed"]
                    if count:close(net,table[kind]["totals"]["net"])
                    if kind=="account":
                        if stopped:assert table[kind]["terminal_net"] is None
                        else:close(net,table[kind]["terminal_net"])
    return rpt
if __name__=="__main__":print("Open-lot rows",open_lots(),dict(verify()))
