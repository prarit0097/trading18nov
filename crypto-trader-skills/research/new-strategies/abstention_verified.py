"""Strictly bind public control receipts to their registered clock and residual decision."""
import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

import abstention_books as original
import residual_forward as residual
from residual_forward_review import require,verify_receipts
from round7_replay import index

ROOT=original.ROOT
INPUT=ROOT/"abstention_inputs.json.gz"
RESULT=ROOT/"abstention_results.json"
NAMES=set(original.SYMBOLS)
LABELS={"missing_history","inactive_history","opposing_anchors","zero_forecast","below_cost","signal"}
CONTROL_REG="2bf488e1cd40b101b321d1dc410b445f174b270b8eeb8806acb84921745654bf"
RESIDUAL_REG="8214eb6e7b6298c759030a0fe21ff2efcbf00dc6daa8710025d7deb938f04f12"


def grid():
    require(original.SPEC.exists() and residual.filehash(original.SPEC)==CONTROL_REG and
            residual.filehash(residual.REG)==RESIDUAL_REG,"Pinned registrations changed")
    clocks=original.enroll()
    require(len(clocks)==132 and clocks==sorted(set(clocks)),"Changed control schedule")
    return clocks


def encoded(v):
    return json.dumps(v,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


def wrapper(raw,mtime=None):
    return dict(raw=raw.decode(),sha256=sha256(raw).hexdigest(),written=mtime)


def unpack(ref):
    require(sha256(ref["raw"].encode()).hexdigest()==ref["sha256"],"Original receipt hash mismatch")
    return json.loads(ref["raw"])


def snapshot(cutoff):
    clocks=grid()
    with closing(sqlite3.connect((residual.RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT hash FROM registration").fetchall()==[(residual.filehash(residual.REG),)],"Residual database registration")
        decs={}
        for slot,raw in db.execute("SELECT slot,payload FROM receipt WHERE phase='decision'"):
            rec=json.loads(raw)
            if rec["status"]!="in_progress" and rec["finished"]<=cutoff:
                decs[slot]=wrapper(raw.encode())
    rows=[]
    for t in clocks:
        if t>cutoff:break
        event=dict(t=t,decision=decs.get(t))
        for phase in ("entry","exit"):
            path=original.FOLDER/f"{t}-{phase}.json"
            event[phase]=None
            if path.is_file():
                written=path.stat().st_mtime
                if written<=cutoff:
                    raw=path.read_bytes()
                    if json.loads(raw).get("at",written)<=cutoff:
                        event[phase]=wrapper(raw,written)
        rows.append(event)
    return dict(schema=1,cutoff=cutoff,abstention_spec=residual.filehash(original.SPEC),
                residual_spec=residual.filehash(residual.REG),rows=rows)


def decision(t,ref,cutoff,products):
    if ref is None:return None
    row=unpack(ref);status=row["status"];now=row["finished"]
    require(t+1<=now<=cutoff,"Decision outside original opportunity")
    require(status in LABELS|{"late","missed_wall_clock","incomplete_response","invalid_data"},"Unknown decision label")
    if status=="missed_wall_clock":
        require(now>t+30 and "receipts" not in row,"Invalid missed decision")
    else:
        verify_receipts("decision",t,row,t+1,t+30)
    if status=="late":require(now>t+30,"Incorrect late decision label")
    if status=="incomplete_response":require(row.get("errors") or len(row.get("receipts",{}))!=8,"Incorrect incomplete label")
    if status in LABELS:
        receipts=row["receipts"]
        require(set(receipts)==set(residual.STREAMS),"Source coverage mismatch")
        for observed in receipts.values():
            ts=[v["time"] for v in observed["bars"]]
            require(len(set(ts))==len(ts) and all(k%300==0 for k in ts),"Duplicate or unaligned decision candles")
        why,proposal=residual.frozen.propose(index({s:r["bars"] for s,r in receipts.items()}),t,products)
        require(why==status and (proposal[0] if proposal is not None else None)==row.get("directions"),"Original decision mismatch")
    return dict(status=status,finished=now,sha256=ref["sha256"],directions=row.get("directions"))


def bound_phase(t,kind,ref,cutoff):
    due=t+{"entry":30,"exit":630}[kind]
    if ref is None:
        return dict(state="awaiting_window" if cutoff<=due+3 else "missing_receipt",due=due),None
    p=unpack(ref)
    require(p["due"]==due,"Phase bound to wrong clock")
    require(due<=ref["written"]<=cutoff,"Invalid published receipt time")
    if "at" not in p:
        require(p==dict(due=due,status="missed",valid=[]) and ref["written"]>due+3,"Invalid missed phase")
        return dict(state="missed",due=due,sha256=ref["sha256"]),None
    at=p["at"];packets=p["packets"];errors=p["errors"]
    require(set(p)=={"due","at","packets","errors","valid"} and due<=at<=cutoff,
            "Invalid phase shape or observation time")
    require(set(packets).isdisjoint(errors) and set(packets)|set(errors)==NAMES,"Unexpected or incomplete response map")
    valid=[]
    for s,q in packets.items():
        require(q["symbol"]==s and q["url"]==residual.BASE+"/l2orderbook/"+s+"?depth=1","Wrong quote source")
        fingerprint=q["body_sha256"]
        require(len(fingerprint)==64 and all(c in "0123456789abcdef" for c in fingerprint),"Invalid source hash")
        require(all(math.isfinite(q[k]) for k in ("requested","received","updated_at","bid","ask","ask_size","bid_size"))
                and due<=q["requested"]<=q["received"]<=at,"Invalid local quote chronology")
        if original.usable(q,s,due,at):valid.append(s)
    require(sorted(valid)==sorted(p["valid"]),"Claimed valid legs disagree with timed quotes")
    state="late" if at>due+3 else "usable" if len(valid)==4 else "incomplete"
    return dict(state=state,due=due,at=at,eligible=sorted(valid),sha256=ref["sha256"]),p if state=="usable" else None


def compare(entry,exit_,products):
    out=original.score(entry,exit_,products)
    require(out is not None,"Unexpected incomplete phases")
    rows={}
    for key,(net,stress) in out.items():
        sides={s:(1 if c=="L" else -1) for s,c in zip(original.SYMBOLS,key)}
        prices={s:Decimal(str(entry["packets"][s]["ask" if c==1 else "bid"])) for s,c in sides.items()}
        budget=original.reserve(original.ORDERS,prices,sides,products,original.CASH,Decimal(0))
        require(budget is not None,"Ineligible risk projection")
        rows[key]=dict(net=net,stress=stress,planned_loss=budget["planned_loss"],margin=budget["margin"])
    best=max(rows,key=lambda s:Decimal(rows[s]["net"])) if rows else None
    return dict(feasible=len(rows),all_long=rows.get("LLLL"),all_short=rows.get("SSSS"),by_direction=rows,
                retrospective_oracle=None if best is None else dict(direction=best,**rows[best]))


def evaluate(data):
    clocks=grid()
    require(data["schema"]==1 and data["abstention_spec"]==residual.filehash(original.SPEC) and
            data["residual_spec"]==residual.filehash(residual.REG),"Unregistered inputs")
    cutoff=data["cutoff"]
    require(math.isfinite(cutoff) and [r["t"] for r in data["rows"]]==[t for t in clocks if t<=cutoff],
            "Expected ordered grid prefix with every elapsed clock")
    products=json.loads(original.PRODUCTS.read_bytes())["products"]
    result=[];counts=Counter()
    for row in data["rows"]:
        t=row["t"]
        require(set(row)=={"t","decision","entry","exit"},"Unexpected clock envelope")
        label=decision(t,row["decision"],cutoff,products)
        a,entry=bound_phase(t,"entry",row["entry"],cutoff)
        b,exit_=bound_phase(t,"exit",row["exit"],cutoff)
        compare_row=compare(entry,exit_,products) if entry and exit_ else None
        for phase,value in (("entry",a),("exit",b)):counts[phase+"_"+value["state"]]+=1
        result.append(dict(t=t,decision=label,entry=a,exit=b,comparison=compare_row))
    return dict(registered=len(clocks),cutoff=cutoff,rows=result,phase_counts=dict(counts),orders=0,
                actual_fills=None,account_net=None,funding=None,protective_path=None)


def replace(path,buf):
    tmp=path.with_name(path.name+"."+uuid4().hex+".tmp")
    try:
        tmp.write_bytes(buf);tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    cli=argparse.ArgumentParser();cli.add_argument("action",choices=("publish","verify"))
    cli.add_argument("--cutoff",type=float);args=cli.parse_args()
    if args.action=="publish":
        cutoff=time.time() if args.cutoff is None else args.cutoff
        require(cutoff<=time.time(),"Future cutoff")
        data=snapshot(cutoff)
        buf=gzip.compress(encoded(data),mtime=0)
    else:
        buf=INPUT.read_bytes()
        data=json.loads(gzip.decompress(buf))
    out=dict(**evaluate(data),input_sha256=sha256(buf).hexdigest())
    if args.action=="publish":
        replace(INPUT,buf);replace(RESULT,encoded(out)+b"\n")
    require(out==json.loads(RESULT.read_bytes()),"Result disagrees with portable evidence")
    print(len(out["rows"]),"/",out["registered"],out["phase_counts"])


if __name__=="__main__":main()
