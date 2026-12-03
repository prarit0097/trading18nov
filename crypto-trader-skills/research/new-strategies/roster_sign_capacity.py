"""Freeze which directional baskets could enter, then measure independent endpoint bounds."""
from collections import Counter
from decimal import Decimal as D
from itertools import combinations,product
from pathlib import Path
import argparse
import os
import time

from basket_replay import levels
from lead_roster_socket import F,T
from roster_books import FIVE,ROOT,blob,budget,read,sha
from roster_books_ioc import inspect
from roster_books_replay import markout

SPEC="52bdfda99d6548aa6c4fa50fc2916a62d98691e6525d4fc71a354ba003956371"


def calculations(prior,current,terms):
    result={}
    for s in FIVE:
        result[s]={}
        for direction in (-1,1):
            early=inspect(s,direction,prior["books"][s],prior["marks"][s],terms[s])
            check=inspect(s,direction,current["books"][s],current["marks"][s],terms[s],early["caps"])
            why=set(early["reasons"]+check["reasons"])
            caps=list(map(D,early["caps"]+check["caps"]))
            cap=None
            if caps:
                cap=min(caps) if direction==1 else max(caps)
                stop,take=sorted(levels(cap,D(terms[s]["tick_size"]),direction))
                for phase in (prior,current):
                    if any(not stop<D(x["price"])<take for x in phase["marks"][s]):
                        why.add("final_mark_bracket")
                    executable=(all(D(x["ask"])<=cap for x in phase["books"][s]["books"]) if direction==1
                                else all(D(x["bid"])>=cap for x in phase["books"][s]["books"]))
                    if not executable:why.add("final_limit_not_marketable")
            if cap is None:why.add("missing_cap")
            result[s][str(direction)]=dict(cap=str(cap) if cap is not None else None,reasons=sorted(why))
    options=[]
    for roster in combinations(FIVE,4):
        for vector in product((-1,1),repeat=4):
            sides=dict(zip(roster,vector))
            accepted=all(not result[s][str(v)]["reasons"] for s,v in sides.items())
            reserved=None
            if accepted:
                caps={s:result[s][str(v)]["cap"] for s,v in sides.items()}
                as_books={s:{"books":[dict(ask=c,bid=c)]} for s,c in caps.items()}
                reserved=budget(roster,sides,as_books,terms)
            options.append(dict(sides=sides,state="entry_gate_failed" if not accepted else
                                "risk_veto" if reserved is None else "compatible",reserve=reserved))
    assert len(options)==80
    return dict(legs=result,options=options)


def entry(t):
    assert t in T and t<=time.time()<t+300
    paths=[F/f"phase-{s}.json" for s in (t-10,t)]
    if not all(p.is_file() for p in paths):return False
    meta=F/"products.json"
    data=[read(p) for p in paths]
    out=calculations(*data,read(meta)["products"])
    with (F/f"capacity-entry-{t}.json").open("xb") as f:
        f.write(blob(dict(epoch=t,before_exit=time.time(),protocol=SPEC,source=[sha(p.read_bytes()) for p in [*paths,meta]],**out)))
        f.flush();os.fsync(f.fileno())
    return True


def sequential():
    for t in T:
        while time.time()<t+300:
            if (F/"STOP").exists():return
            if time.time()>=t and entry(t):break
            time.sleep(min(2,max(.1,t-time.time())))


def evaluate(t):
    proof=read(F/f"capacity-entry-{t}.json")
    assert t<=proof["before_exit"]<t+300 and proof["protocol"]==SPEC
    phase_paths=[F/f"phase-{u}.json" for u in (t-10,t,t+600)]
    prior,current,ending=[read(p) for p in phase_paths]
    meta=F/"products.json";terms=read(meta)["products"]
    assert [sha(p.read_bytes()) for p in [*phase_paths[:2],meta]]==proof["source"]
    check=calculations(prior,current,terms)
    assert all(proof[k]==v for k,v in check.items())
    rows=[]
    for option in proof["options"]:
        sides=option["sides"];out=None
        if option["state"]=="compatible":
            pnl=markout(tuple(sides),sides,current["books"],ending["books"],terms)
            out=pnl["portfolio"] if pnl else None
        rows.append(dict(**option,endpoint=out))
    totals=Counter(x["state"] for x in rows)
    known=[x["endpoint"] for x in rows if x["endpoint"]]
    winner_counts={k:sum(D(p[k][0])>0 for p in known) for k in ("net","stress")}
    extremes={k:[str(op(D(p[k][0]) for p in known)) for op in (min,max)] if known else None for k in winner_counts}
    receipt=dict(protocol=SPEC,epoch=t,inputs=[sha(p.read_bytes()) for p in [*phase_paths,meta]],
                 entry_witness=sha((F/f"capacity-entry-{t}.json").read_bytes()),sealed=proof["before_exit"],
                 coverage=dict(totals),priced=len(known),unpriced=totals["compatible"]-len(known),positive=winner_counts,
                 lower_bound_extremes=extremes,legs=proof["legs"],configurations=rows,account_net=None,orders=0)
    from seasonal_room import save
    save(ROOT/f"roster_sign_capacity_{t}.json.gz",receipt)
    print(t,dict(totals),"priced",len(known),"positive",winner_counts,"range",extremes)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["witness","score"])
    parser.add_argument("--slot",type=int,choices=T)
    args=parser.parse_args()
    assert sha((ROOT/"roster_sign_capacity_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==SPEC
    if args.action=="witness":sequential()
    else:
        for t in [args.slot] if args.slot else T:evaluate(t)
