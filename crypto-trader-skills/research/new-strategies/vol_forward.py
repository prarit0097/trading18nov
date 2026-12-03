"""Evaluate only frozen future slots using already recorded public quote and trade receipts."""
import argparse
from collections import Counter
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from math import isfinite
import time

import abstention_verified as control
import vol_budget
from residual_forward_review import require

ROOT=vol_budget.ROOT
SPEC=ROOT/"vol_forward_protocol.md"
REG=ROOT/"vol_forward_registration.json"
INPUT=ROOT/"vol_forward_inputs.json.gz"
RESULT=ROOT/"vol_forward_results.json"
PROTOCOL="3f8ef051466992ca334d42fff17c2a70865092239a67116c46175651398fb6ae"
START=1796274300
END=1796427300
NAMES=tuple(vol_budget.SYMS)
MODELS=("hindsight","last_direction","always_long")


def enroll(create=False):
    require(sha256(SPEC.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL,"Volatility registration changed")
    grid=[t for t in control.grid() if t>=START]
    require(grid==[t for t in range(START,END+1,300) if t%3600 in (300,1200,2100)] and len(grid)==129,"Incorrect 129-clock grid")
    files=[SPEC,ROOT/"vol_budget_protocol.md",ROOT/"vol_budget.py",ROOT/"abstention_verified.py",
           control.original.SPEC,control.residual.REG,control.original.PRODUCTS,ROOT/"residual_forward_review.py"]
    spec=dict(clocks=grid,sources={p.name:control.residual.filehash(p) for p in files})
    if create and not REG.exists():
        stamp=time.time();require(stamp<START,"Cannot register retrospectively")
        with REG.open("x",encoding="utf8",newline="\n") as f:
            json.dump(dict(registered=stamp,spec=spec),f,indent=2)
    record=json.loads(REG.read_bytes())
    require(record["spec"]==spec and isfinite(record["registered"]) and record["registered"]<START,"Bad registration")
    return grid,record["registered"]


def feature(t,row):
    if row is None:return dict(state="unknown",reason="missing_decision")
    if row["status"] not in control.LABELS:return dict(state="unknown",reason=row["status"])
    expected=list(range(t-3900,t,300));units=control.original.UNITS;room=D(0);sides={}
    for s in NAMES:
        values=row["receipts"][s]["bars"]
        require(all(isfinite(float(b[k])) for b in values for k in ("open","high","low","close","volume")),"Nonfinite candle")
        require(all(0<b["low"]<=min(b["open"],b["close"])<=max(b["open"],b["close"])<=b["high"]
                    and b["volume"]>=0 and int(b["volume"])==b["volume"] for b in values),"Invalid candle or cumulative volume")
        by_time={b["time"]:b for b in values}
        require(len(by_time)==len(values),"Duplicate feature candle")
        if sorted(by_time)!=expected:return dict(state="unknown",reason="missing_trade_bars")
        if any(b["volume"]<3 for b in values):return dict(state="unknown",reason="insufficient_trade_volume")
        prices=[D(str(by_time[u]["open"])) for u in expected[::2]]
        room+=sum(units[s]*(abs(b-a)-D(".00089")*(a+b)) for a,b in zip(prices,prices[1:]))
        sides[s]=(prices[-1]>prices[-2])-(prices[-1]<prices[-2])
    return dict(state="selected" if room>0 else "declined",trailing_net=str(room),directions=sides)


def attach(t,wrapped,cutoff,products):
    require(set(wrapped)=={"t","decision","entry","exit"},"Unexpected event fields")
    ref=wrapped["decision"]
    original=control.decision(t,ref,cutoff,products)
    if ref is not None:require(ref["written"] is None,"Noncanonical decision wrapper")
    row=control.unpack(ref) if original else None;features=feature(t,row)
    qa,entry=control.bound_phase(t,"entry",wrapped["entry"],cutoff)
    qb,exit_=control.bound_phase(t,"exit",wrapped["exit"],cutoff)
    audit=dict(t=t,source=features,source_sha256=ref["sha256"] if ref else None,
               source_finished=original["finished"] if original else None,phase_entry=qa,phase_exit=qb)
    packet=control.unpack(wrapped["entry"]) if wrapped["entry"] else {}
    req=packet.get("packets",{})
    earliest=min(q["requested"] for q in req.values()) if set(req)==set(NAMES) else None
    audit["earliest_entry_request"]=earliest
    if features["state"]=="unknown":join="source_unknown"
    elif earliest is None:join="entry_requests_unknown"
    elif not original["finished"]<earliest:join="decision_not_before_entry"
    else:join="ordered"
    audit["join"]=join
    if join!="ordered" or entry is None or exit_ is None:return audit
    feasible=control.compare(entry,exit_,products)["by_direction"]
    audit["feasible_directions"]=len(feasible);out={}
    if feasible:
        best=max(feasible,key=lambda k:D(feasible[k]["net"]))
        stressed=max(feasible,key=lambda k:D(feasible[k]["stress"]))
        out["hindsight"]=dict(state="priced",direction=best,stress_direction=stressed,net=feasible[best]["net"],stress=feasible[stressed]["stress"])
    else:out["hindsight"]=dict(state="no_feasible_direction")
    actual=features["directions"];order=control.original.SYMBOLS
    for label,key in (("last_direction","".join("L" if actual[s]>0 else "S" for s in order) if all(actual.values()) else None),
                      ("always_long","L"*len(order))):
        if key is None:out[label]=dict(state="flat_previous_move")
        elif key not in feasible:out[label]=dict(state="risk_veto",direction=key)
        else:out[label]=dict(state="priced",direction=key,**feasible[key])
    audit["models"]=out
    return audit


def evaluate(data,now=None):
    grid,registered=enroll();cut=data["cutoff"]
    require(isfinite(cut) and registered<=cut<=(time.time() if now is None else now),"Cutoff outside available observation time")
    require(data["schema"]==1 and data["registration"]==control.residual.filehash(REG)
            and data["abstention_spec"]==control.CONTROL_REG and data["residual_spec"]==control.RESIDUAL_REG,"Source registration mismatch")
    elapsed=[t for t in grid if t<=cut]
    require([r["t"] for r in data["rows"]]==elapsed,"Expected all elapsed enrolled clocks in order")
    products=json.loads(control.original.PRODUCTS.read_bytes())["products"]
    rows=[attach(r["t"],r,cut,products) for r in data["rows"]]
    cohorts={}
    for group in ("selected","declined"):
        cohort=[r for r in rows if r["source"]["state"]==group]
        models={}
        for key in MODELS:
            items=[r["models"][key] for r in cohort if "models" in r]
            known=[i for i in items if i["state"]=="priced"]
            net=sum((D(i["net"]) for i in known),D(0));st=sum((D(i["stress"]) for i in known),D(0))
            models[key]=dict(observed=len(known),wins=sum(D(i["net"])>0 for i in known),stress_wins=sum(D(i["stress"])>0 for i in known),
                net=str(net) if known else None,stress=str(st) if known else None,mean=str(net/len(known)) if known else None,
                stress_mean=str(st/len(known)) if known else None,base_win_rate=sum(D(i["net"])>0 for i in known)/len(known) if known else None,
                stress_win_rate=sum(D(i["stress"])>0 for i in known)/len(known) if known else None,
                status=Counter(i["state"] for i in items),unpriced_or_unjoined=len(cohort)-len(items))
        cohorts[group]=dict(source_clocks=len(cohort),proven_order=sum(r["join"]=="ordered" for r in cohort),models=models)
    return dict(registered=len(grid),cutoff=cut,elapsed=len(elapsed),pending=len(grid)-len(elapsed),rows=rows,
                source_states=Counter(r["source"]["state"] for r in rows),join_states=Counter(r["join"] for r in rows),
                cohorts=cohorts,account_net=None,actual_fills=None,orders=0)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("register","publish","verify"))
    parser.add_argument("--cutoff",type=float);args=parser.parse_args()
    if args.action=="register":
        print("Enrolled",len(enroll(create=True)[0]));return
    if args.action=="publish":
        cutoff=time.time() if args.cutoff is None else args.cutoff
        require(cutoff<=time.time(),"Future cutoff")
        if INPUT.exists():require(cutoff>=json.loads(gzip.decompress(INPUT.read_bytes()))["cutoff"],"Cannot roll back checkpoint")
        existing=control.snapshot(cutoff)
        data=dict(existing,rows=[r for r in existing["rows"] if r["t"]>=START],registration=control.residual.filehash(REG))
        raw=gzip.compress(control.encoded(data),mtime=0)
    else:
        raw=INPUT.read_bytes();data=json.loads(gzip.decompress(raw))
    result=dict(input_sha256=sha256(raw).hexdigest(),**evaluate(data))
    if args.action=="publish":
        control.replace(INPUT,raw);control.replace(RESULT,control.encoded(result)+b"\n")
    require(result==json.loads(RESULT.read_bytes()),"Volatility evidence and output disagree")
    print(result["elapsed"],"/",result["registered"],result["source_states"])


if __name__=="__main__":main()
