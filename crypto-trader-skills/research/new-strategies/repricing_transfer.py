"""Frozen residual targets tested on the exact original March signal list."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from math import exp,log
from statistics import median
import gzip
import json

from account_edge_replay import alternatives,modeled,units_of
from basket_replay import CASH,PRODUCTS,plan,reserve
from crosslead_v2 import endpoints
from repricing_transfer_capture import PACK,ROOT,SOURCES,SYMS,PROTOCOL,verify_freeze
from residual_newdays import DEFAULT,propose
from round7_replay import deserialize,index


def date(t):
    return datetime.fromtimestamp(t,timezone.utc).date().isoformat()


def targets(tape,t,products,expected):
    why,orig=propose(tape,t,products)
    assert why=="signal" and orig[0]==expected
    history=orig[1]; residual={}
    for s in SYMS:
        b=history[s]
        bases=[log(v["close"]/tape["MARK:"+s][v["time"]]["close"]) for v in b if v["volume"]>0]
        residual[s]=bases[-1]-median(bases[:-1])
    shared=(residual["BTCUSD"]+residual["ETHUSD"])/2
    target={s:D(str(history[s][-1]["close"]*exp(shared-residual[s]))) for s in SYMS}
    assert all((shared-residual[s])*expected[s]>0 for s in SYMS)
    return target,history


def state():
    return dict(cash=CASH,loss=defaultdict(D),suspended=False,peak=CASH,known_drawdown=D(0))


def admission(st,t,history,px,side,products,group,model,veto):
    if st["suspended"]:return "suspended_after_unknown"
    loss=st["loss"][date(t+19800)]
    order=plan(history,side,t,products,st["cash"],loss)
    if order is None:return "planning_veto"
    if px is None:return "missing_or_small_entry"
    if reserve(order[0],px,side,products,st["cash"],loss) is None:return "reserve_veto"
    if veto and group=="rejected":return "entry_repricing_veto"
    if model["net"] is None:
        st["suspended"]=True;return "unresolved_exit"
    st["cash"]+=D(str(model["net"]));st["peak"]=max(st["cash"],st["peak"])
    st["known_drawdown"]=max(st["known_drawdown"],st["peak"]-st["cash"])
    for leg in model["legs"].values():
        st["loss"][date(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
    return "modeled"


def aggregate(rows):
    def summary(rows,key):
        vectors={}
        for leg in ("candidate","long","mirror"):
            sample=[(r[key] or {}).get(leg) for r in rows]
            values=[x["net"] if isinstance(x,dict) else x for x in sample]
            good=[v for v in values if v is not None]
            vectors[leg]=dict(priced=len(good),wins=sum(x>0 for x in good),net=sum(good) if good else None)
        return vectors
    result={}
    for group in ("retained","rejected","entry_unavailable"):
        selected=[r for r in rows if r["group"]==group]
        standalone=[r for r in selected if r["standalone_baseline"] in ("modeled","unresolved_exit")]
        result[group]=dict(n=len(selected),mark=summary(selected,"marks"),trade=summary(selected,"models"),
                           standalone_admitted=len(standalone),standalone=summary(standalone,"models"),
                           account_states={k:dict(Counter(r[k] for r in selected)) for k in ("baseline","transfer")})
        for field,subsample in (("paired_admitted",standalone),("paired_priceable",selected)):
            paired={}
            pairs=[r["models"] for r in subsample if r["models"] is not None and r["models"]["candidate"]["net"] is not None]
            for name in ("long","mirror"):
                matched=[r for r in pairs if r[name]["net"] is not None]
                paired[name]=dict(n=len(matched),candidate=sum(r["candidate"]["net"] for r in matched) if matched else None,
                                   control=sum(r[name]["net"] for r in matched) if matched else None)
            result[group][field]=paired
    return result


def run():
    verify_freeze()
    src=(ROOT/"residual_newdays_results.json").read_bytes(); obs=json.loads(src)["blocks"]["march"]["observations"]
    cap=json.loads(gzip.decompress(PACK.read_bytes()))
    assert cap["source_sha256"]==sha256(src).hexdigest() and cap["protocol"]==PROTOCOL
    assert sorted(r["t"] for r in obs)==cap["clocks"] and len(obs)==140
    prior=index(deserialize(DEFAULT)["march"]);products=json.loads(PRODUCTS.read_bytes())["products"]
    units=units_of(products);tapes={s:{} for s in SOURCES}
    for rc in cap["receipts"]:
        for r in rc["bars"]:
            series=tapes[rc["symbol"]]
            assert r[0] not in series;series[r[0]]=dict(zip(("time","open","high","low","close","volume"),r))
    paths={k:state() for k in ("baseline","transfer")};rows=[]
    for o in sorted(obs,key=lambda r:r["t"]):
        t=o["t"];sides=o["sides"];target,history=targets(prior,t,products,sides)
        available=all(tapes[s].get(t) and tapes[s][t]["volume"]>=3 for s in SYMS)
        px={s:D(str(tapes[s][t]["open"])) for s in SYMS} if available else None
        marks={k:endpoints(tapes,products,t,vector) for k,vector in alternatives(sides).items()}
        vals=None;models=None;group="entry_unavailable"
        if available:
            gross=sum(sides[s]*(target[s]-px[s])*units[s] for s in SYMS)
            hurdle=sum(px[s]*units[s] for s in SYMS)*D(".00267")
            group="retained" if gross>hurdle else "rejected"
            vals=dict(at_price={s:str(v) for s,v in px.items()},gross=float(gross),hurdle=float(hurdle))
            models={k:modeled(tapes,products,t,vector) for k,vector in alternatives(sides).items()}
        candidate=models["candidate"] if models is not None else None
        record=dict(t=t,partition="first" if date(t)<="2026-03-23" else "second",sides=sides,
                    target={s:str(v) for s,v in target.items()},group=group,repricing=vals,marks=marks,models=models)
        record["standalone_baseline"]=admission(state(),t,history,px,sides,products,group,candidate,False)
        for k,st in paths.items():record[k]=admission(st,t,history,px,sides,products,group,candidate,k=="transfer")
        rows.append(record)
    accounts={}
    for k,st in paths.items():
        closed=[r["models"]["candidate"] for r in rows if r[k]=="modeled"]
        agg={v:sum(x[v] for x in closed) if closed else None for v in ("gross","fee","drag","net","stress")}
        accounts[k]=dict(counts=Counter(r[k] for r in rows),wins=sum(x["net"]>0 for x in closed),known=agg,
                         full_account_net=agg["net"] if not st["suspended"] else None,
                         observed_close_drawdown=float(st["known_drawdown"]) if closed else None)
    return dict(protocol=PROTOCOL,source_capture_sha256=sha256(DEFAULT.read_bytes()).hexdigest(),
                price_capture_sha256=sha256(PACK.read_bytes()).hexdigest(),accounts=accounts,all=aggregate(rows),
                partitions={p:aggregate([r for r in rows if r["partition"]==p]) for p in ("first","second")},events=rows,orders=0)


if __name__=="__main__":
    out=run()
    (ROOT/"repricing_transfer_results.json").write_text(json.dumps(out,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(out["accounts"]);print(out["all"])
