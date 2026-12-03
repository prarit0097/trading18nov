"""Test whether repeating the same signed basket move after costs predicts the next ten minutes."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from positioning_vol import source,matching,public,SYMS,ROOT
from replay import summarize

SPEC="3d1df5ed17569caf9ff43f0e9c097eeca3680424152d2ab2b8f744b2be67fe17"
RESULT=ROOT/"trend_room_results.json.gz"


def classify(t,series,units):
    tails={s:[series[s].get(u) for u in range(t-1800,t-599,300)] for s in SYMS}
    if any(any(b is None for b in bars) for bars in tails.values()):return dict(t=t,state="missing_history")
    if any(any(b["volume"]<3 for b in bars) for bars in tails.values()):return dict(t=t,state="insufficient_volume")
    rooms=[D(0),D(0)];sides={}
    for s,arr in tails.items():
        p=[D(str(b["close"])) for b in arr[::2]]
        first,then=(p[1]>p[0])-(p[1]<p[0]),(p[2]>p[1])-(p[2]<p[1])
        if not first or not then:return dict(t=t,state="flat_or_changed")
        if first!=then:return dict(t=t,state="flat_or_changed")
        sides[s]=first
        for i,(a,b) in enumerate(zip(p,p[1:])):
            rooms[i]+=units[s]*(first*(b-a)-D(".00089")*(a+b))
    state="first_below_cost" if rooms[0]<=0 else "second_below_cost" if rooms[1]<=0 else "signal"
    return dict(t=t,state=state,sides=sides,previous_net=list(map(str,rooms)))


def standalone(block,tapes,meta,model):
    events=[]
    for item in block["events"]:
        t=item["t"]
        sides={s:1 if model=="all_long" else v if model=="candidate" else -v for s,v in item["sides"].items()}
        history={s:[tapes[s].get(u) for u in range(t-7200,t,300)] for s in SYMS}
        row=dict(t=t,sides=sides);events.append(row)
        if any(None in a or a[-1]["volume"]<=0 for a in history.values()):
            row["status"]="unavailable_production_history";continue
        f=public.engine.plan(history,sides,t,meta,public.engine.CASH,D(0))
        if not f:row["status"]="planning_veto";continue
        st,v=public.engine.close_basket(tapes,t,f[0],sides,meta,public.engine.CASH,D(0))
        row.update(status=st,outcome=v)
    priced=[e["outcome"] for e in events if e["status"]=="settled"]
    stats=summarize(priced,block["first"],block["end"],attempts=18)
    keep=("trades","wins","gross_usd","net_usd","fees_usd","drag_usd","stress_net_usd","trading_days")
    return dict(events=events,statuses=Counter(e["status"] for e in events),metrics={k:stats[k] if priced or k in ("trades","wins","trading_days") else None for k in keep})


def calculate():
    assert public.digest(ROOT/"trend_room_protocol.md")==SPEC
    reg,products,units,_,venues=source()
    observed_specs,_=public.inputs(reg)
    meta=dict(demo=products,production={s:dict(products[s],tick_size=observed_specs[s]["tick_size"]) for s in SYMS})
    q=dict(protocol=SPEC,native_sha256=reg["original_delta"],public_sha256=sha256(public.PACK.read_bytes()).hexdigest(),blocks={},account_orders=0)
    for label,window in reg["blocks"].items():
        slots=[t for t in range(window["first"],window["end"],300) if t%3600 in (300,1200,2100)]
        assert len(slots)==1080
        labels=[classify(t,venues["production"][label],units) for t in slots]
        passed=[r for r in labels if r["state"]=="signal"]
        block=dict(window,events=passed)
        z=dict(gate_counts=Counter(r["state"] for r in labels),decisions=labels,venues={})
        for v,stored in venues.items():
            series=stored[label];scores={}
            for name,method in (("account",public.simulate),("standalone",standalone)):
                table={model:method(block,series,meta[v],model) for model in ("candidate","all_long","reversed")}
                if name=="account":
                    for m in table.values():
                        stats=m["metrics"];settled=stats["trades"];known=stats["fully_observed_admitted_exits"]
                        m["observed_net"]=stats["net_usd"] if settled else None
                        m["terminal_net"]=stats["net_usd"] if known else None
                        m["terminal_dd"]=stats["closed_drawdown_usd"] if known else None
                scores[name]=dict(models=table,paired={k:matching(table["candidate"],table[k]) for k in ("all_long","reversed")})
            scores["bars"]={s:len(series[s]) for s in SYMS}
            z["venues"][v]=scores
        q["blocks"][label]=z
    return q


if __name__=="__main__":
    out=calculate()
    raw=gzip.compress(json.dumps(out,separators=(",",":"),sort_keys=True,allow_nan=False).encode(),mtime=0)
    if RESULT.exists():assert RESULT.read_bytes()==raw
    else:RESULT.write_bytes(raw)
    for k,b in out["blocks"].items():
        print(k,b["gate_counts"])
        for venue,z in b["venues"].items():
            for mode in ("account","standalone"):
                m=z[mode]["models"]["candidate"]
                print(venue,mode,m["statuses"],{k:v for k,v in m["metrics"].items() if k in ("wins","gross_usd","fees_usd","drag_usd","net_usd","stress_net_usd","closed_drawdown_usd","trading_days")},m.get("terminal_net"))
    print(sha256(raw).hexdigest())

