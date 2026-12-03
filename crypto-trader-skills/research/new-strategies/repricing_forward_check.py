"""Read-only, cutoff-bounded evaluation of preregistered displayed-price forecasts."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json
import time

from basket_replay import CASH,PRODUCTS,plan,reserve
from repricing_transfer import targets
from residual_forward_review import book_check,encoded,obs,pnl_legs,require,snapshot,verify_receipts
from residual_newdays import ASSETS,propose
from round7_replay import index

ROOT=Path(__file__).resolve().parent
REG=ROOT/"repricing_forward_registration.json"


def enrolled():
    reg=json.loads(REG.read_bytes())
    all_clocks=json.loads(obs.REG.read_bytes())["spec"]["clocks"]
    assert reg["clocks"]==[c for c in all_clocks if c>=reg["first"]]
    assert len(reg["clocks"])==132 and reg["registered_at"]<reg["first"] and reg["last"]==reg["clocks"][-1]
    for f,digest in reg["files"].items():
        assert obs.filehash(ROOT/f)==digest
    return reg


def classify(entry,targets_,dirs,products):
    p={s:D(str(entry["receipts"]["book/"+s]["ask" if dirs[s]>0 else "bid"])) for s in ASSETS}
    units={s:3*D(products[s]["contract_value"]) for s in ASSETS}
    gap=sum(dirs[s]*(targets_[s]-p[s])*units[s] for s in ASSETS)
    hurdle=D(".00267")*sum(p[s]*units[s] for s in ASSETS)
    return ("retained" if gap>hurdle else "rejected"),p,dict(gross=str(gap),hurdle=str(hurdle))


def score_slot(t,phases,cutoff,products):
    row=dict(slot=t)
    def missing(key,end):
        return "pending_"+key if cutoff<=end else "missing_"+key
    if "decision" not in phases:
        return dict(row,status=missing("decision",t+30))
    d=phases["decision"]
    verify_receipts("decision",t,d,t+1,t+30)
    why=d["status"]
    if why not in ("signal","opposing_anchors","inactive_history","missing_history","below_cost","zero_forecast"):
        return dict(row,status="unavailable_decision",source_state=why)
    feature=index({s:x["bars"] for s,x in d["receipts"].items()})
    label,proposal=propose(feature,t,products)
    require(label==why,"Stored residual decision differs")
    if not proposal:return dict(row,status="no_signal",source_state=why)
    ds,history=proposal;require(ds==d["directions"],"Stored residual directions differ")
    fixed,_=targets(feature,t,products,ds);row.update(directions=ds,target={s:str(p) for s,p in fixed.items()})
    e=phases.get("entry")
    if e is None:return dict(row,status=missing("entry",t+55))
    verify_receipts("entry",t,e,d["finished"],t+55)
    if e["status"] in ("observed","stale_or_unusable_price"):book_check(e)
    if e["status"]!="observed":
        return dict(row,status="unusable_entry",source_state=e["status"],symbols=e.get("symbols"))
    grp,px,calc=classify(e,fixed,ds,products)
    p=plan(history,ds,t,products,CASH,D(0));budget=reserve(p[0],px,ds,products,CASH,D(0)) if p else None
    row.update(status=grp,standalone_risk_eligible=budget is not None,reserve=budget,projection=calc)
    deadline=e["finished"]+600;exit_=phases.get("exit")
    if exit_ is None:return dict(row,endpoint=missing("exit",deadline+5))
    verify_receipts("exit",t,exit_,deadline,deadline+5)
    if exit_["status"] in ("observed","stale_or_unusable_price"):book_check(exit_)
    if exit_["status"]!="observed":
        return dict(row,endpoint="unusable_exit",source_state=exit_["status"],symbols=exit_.get("symbols"))
    outcomes={}
    for variant,side in (("candidate",ds),("long",dict.fromkeys(ASSETS,1)),("mirror",{s:-v for s,v in ds.items()})):
        legs=pnl_legs(e,exit_,side,products)
        totals={k:str(sum(D(v[k]) for v in legs.values())) for k in ("gross","fee","drag","net","stress_net")}
        outcomes[variant]=dict(legs=legs,**totals)
    return dict(row,endpoint="priced",actual_elapsed_seconds=exit_["finished"]-e["finished"],outcomes=outcomes)


def report(snap):
    reg=enrolled()
    require(snap["registration_sha256"]==obs.filehash(obs.REG),"Source registration differs")
    cutoff=datetime.fromisoformat(snap["cutoff_utc"]).timestamp()
    require(cutoff>=reg["registered_at"],"Cutoff predates enrollment")
    products=json.loads(PRODUCTS.read_bytes())["products"]
    data={}
    for t,k,v in snap["records"]:
        require(t in reg["clocks"] and t<=cutoff and v["finished"]<=cutoff and k in {"decision","entry","exit"},"Invalid recorded cutoff")
        require(k not in data.setdefault(t,{}),"Duplicate phase")
        data[t][k]=v
    past=[t for t in reg["clocks"] if t<=cutoff]
    rows=[score_slot(t,data.get(t,{}),cutoff,products) for t in past]
    totals={}
    for g in ("retained","rejected"):
        cohort=[r for r in rows if r["status"]==g]
        totals[g]={}
        for sub,eligible in (("all_fresh_entries",cohort),("standalone_risk_eligible",[r for r in cohort if r["standalone_risk_eligible"]])):
            complete=[r for r in eligible if r["endpoint"]=="priced"]
            aggregate={}
            for name in ("candidate","long","mirror"):
                vectors=[r["outcomes"][name] for r in complete]
                aggregate[name]={k:str(sum(D(v[k]) for v in vectors)) if vectors else None for k in ("gross","fee","drag","net","stress_net")}
                aggregate[name]["positive_endpoints"]=sum(D(v["net"])>0 for v in vectors)
            totals[g][sub]=dict(entries=len(eligible),paired_endpoints=len(complete),outcomes=aggregate)
    return dict(registered=len(reg["clocks"]),elapsed=len(rows),scheduled_future=len(reg["clocks"])-len(rows),
                cutoff=snap["cutoff_utc"],counts=Counter(r["status"] for r in rows),grouped=totals,
                events=rows,orders=0,account_net=None,protected_outcomes=None)


def export(cutoff):
    reg=enrolled()
    source=snapshot(obs.RUN/"receipts.sqlite",cutoff);clocks=set(reg["clocks"])
    source["records"]=[r for r in source["records"] if r[0] in clocks and r[1] in {"decision","entry","exit"}]
    out=report(source);buf=gzip.compress(encoded(source),mtime=0)
    (ROOT/"repricing_forward_inputs.json.gz").write_bytes(buf)
    out["source_sha256"]=sha256(buf).hexdigest()
    (ROOT/"repricing_forward_results.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("export","verify"));p.add_argument("--utc-cutoff");args=p.parse_args()
    if args.action=="export":
        cutoff=datetime.fromisoformat(args.utc_cutoff).timestamp() if args.utc_cutoff else time.time()
        require(cutoff<=time.time(),"Cutoff is in the future");r=export(cutoff)
    else:
        buf=(ROOT/"repricing_forward_inputs.json.gz").read_bytes()
        r=report(json.loads(gzip.decompress(buf)));r["source_sha256"]=sha256(buf).hexdigest()
        require(r==json.loads((ROOT/"repricing_forward_results.json").read_bytes()),"Output drift")
    print({k:r[k] for k in ("registered","elapsed","scheduled_future","counts","account_net")})
