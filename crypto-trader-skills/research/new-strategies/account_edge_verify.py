"""Portable all-clock feature, veto, cash-outcome and individual leg reconciliation."""
from collections import Counter
from decimal import Decimal,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parent
PACK=ROOT/"account_edge_evidence.json.gz"
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def build():
    from account_edge_replay import BLOCKS,PRODUCTS,merged,units_of
    results=json.loads((ROOT/"account_edge_history.json").read_bytes())["blocks"]
    products=json.loads(PRODUCTS.read_bytes())["products"]
    out=dict(units={s:float(v) for s,v in units_of(products).items()},
             ticks={s:products[s]["tick_size"] for s in SYMS},blocks={})
    for name,r in results.items():
        start,end=BLOCKS[name];tapes=merged(name)
        needed={x["t"]+i for x in r["events"] for i in range(-60,601,60)}
        data={}
        for s in SYMS:
            raw=tapes[s]
            traded=[[t,v["close"],v["volume"]] for t,v in sorted(raw.items()) if start-1860<=t<end and v["volume"]>0]
            def prices(series):
                return [[t]+[series[t][k] for k in ("open","high","low","close","volume")] for t in sorted(needed) if t in series]
            data[s]=dict(active_closes=traded,trades=prices(raw),marks=prices(tapes["MARK:"+s]))
        out["blocks"][name]=dict(start=start,end=end,coins=data)
    PACK.write_bytes(gzip.compress(json.dumps(out,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0))


def near(a,b):
    assert isclose(a,b,rel_tol=1e-9,abs_tol=1e-9),(a,b)


def audit():
    data=json.loads(gzip.decompress(PACK.read_bytes())); results=json.loads((ROOT/"account_edge_history.json").read_bytes())["blocks"]
    verified={};units=data["units"]
    for label,d in data["blocks"].items():
        r=results[label];events={e["t"]:e for e in r["events"]};calc=Counter()
        observed={s:{row[0]:row[1:] for row in d["coins"][s]["active_closes"]} for s in SYMS}
        raw={s:{k:{row[0]:row[1:] for row in d["coins"][s][k]} for k in ("trades","marks")} for s in SYMS}
        checked_legs=0
        for t in range(d["start"],d["end"]-600,300):
            if t%3600 not in {300,1200,2100}:continue
            calc["clocks"]+=1;sides={};anchors={};last={}
            for s in SYMS:
                obs=[observed[s][a] for a in range(t-1860,t-60,60) if a in observed[s]]
                if t-120 not in observed[s]:reason="last_inactive";break
                mass=sum(v[1] for v in obs)
                if mass<3:reason="insufficient_mass";break
                weighted=Counter()
                for p,v in obs:weighted[p]+=v
                partial=0
                for p in sorted(weighted):
                    partial+=weighted[p]
                    if partial>=mass/2:break
                anchors[s]=p;last[s]=obs[-1][0]
                delta=p-last[s]
                if not delta and len(obs)>=2:delta=p-obs[-2][0]
                if not delta:reason="equal_reference";break
                sides[s]=1 if delta>0 else -1
            else:
                opportunity=sum(sides[s]*(anchors[s]-last[s])*units[s] for s in SYMS)/2
                hurdle=sum(last[s]*units[s] for s in SYMS)*.00178
                reason="signal" if opportunity>hurdle else "projected_below_cost"
            calc[reason]+=1
            if reason!="signal":continue
            e=events[t];assert e["sides"]==sides
            near(opportunity,e["features"]["projected"]["half_gap"]);near(hurdle,e["features"]["projected"]["cost"])
            for kind in ("standalone","account"):
                case=e[kind]
                if "models" not in case:continue
                cost=sum(float(case["prices"][s])*units[s] for s in SYMS)*.00178
                actual=sum(sides[s]*(anchors[s]-float(case["prices"][s]))*units[s]/2 for s in SYMS)
                near(actual,case["available_edge"]["half_gap"]);near(cost,case["available_edge"]["cost"])
                assert (actual<=cost)==(case["status"]=="entry_price_erased_edge")
                for name,m in case["models"].items():
                    if m["net"] is None:assert any(v["status"]!="modeled" for v in m["legs"].values());continue
                    g=f=x=0
                    for s,l in m["legs"].items():
                        side=1 if name=="long" else (sides[s] if name=="candidate" else -sides[s])
                        a=raw[s]["trades"][t];b=raw[s]["trades"][l["exit_evidence_clock"]]
                        assert a[4]>=3 and b[4]>=3 and t<l["exit_evidence_clock"]<=t+600
                        near(a[0],l["entry"])
                        tick=Decimal(data["ticks"][s]);price=Decimal(str(a[0]))
                        ceil_or_floor=lambda x,up:(x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
                        sl=ceil_or_floor(price*(1-side*Decimal(".01")),side<0)
                        tp=ceil_or_floor(price*(1+side*Decimal(".02")),side>0)
                        decision_time=t+600;why="deadline"
                        for stamp in range(t,t+600,60):
                            o,h,lo=[Decimal(str(val)) for val in raw[s]["marks"][stamp][:3]]
                            touch_sl=(lo<=sl) if side>0 else (h>=sl)
                            touch_tp=(h>=tp) if side>0 else (lo<=tp)
                            if not (touch_sl or touch_tp):continue
                            if side*(o-sl)<=0:why="stop"
                            elif side*(o-tp)>=0:why="target"
                            else:why="stop" if touch_sl else "target"
                            decision_time=stamp+60;break
                        assert decision_time==l["exit_evidence_clock"] and why==l["reason"]
                        if l["reason"]!="target":near(b[0],l["exit"])
                        else:assert side*(l["exit"]-b[0])<=1e-7
                        gross=units[s]*side*(l["exit"]-l["entry"]);fee=(l["exit"]+l["entry"])*units[s]*.00059
                        drag=(l["exit"]+l["entry"])*units[s]*.00030
                        near(gross,l["gross"]);near(fee,l["fee"]);near(drag,l["drag"])
                        g+=gross;f+=fee;x+=drag;checked_legs+=1
                    near(m["net"],g-f-x);near(m["stress"],g-1.5*(f+x))
            for name,reported in e["mark_endpoints"].items():
                val=0
                for s in SYMS:
                    a=raw[s]["marks"][t][0];b=raw[s]["marks"][t+600][0]
                    sd=1 if name=="long" else (sides[s] if name=="candidate" else -sides[s])
                    val+=units[s]*(sd*(b-a)-.00089*(a+b))
                near(val,reported)
        assert calc==r["feature_counts"] and len(events)==calc["signal"]
        for kind in ("standalone","account"):
            counted=Counter(e[kind]["status"] for e in events.values())
            assert counted==r[kind]["counts"]
            closed=[e[kind]["models"]["candidate"] for e in events.values() if e[kind]["status"]=="modeled"]
            for k in ("gross","net","drag","fee","stress"):near(sum(x[k] for x in closed),r[kind]["priced"][k])
        verified[label]=dict(clocks=calc["clocks"],signals=calc["signal"],leg_calculations=checked_legs)
    print(dict(checked=verified,sha256=sha256(PACK.read_bytes()).hexdigest()))


if __name__=="__main__":
    if "--pack" in sys.argv:build()
    audit()
