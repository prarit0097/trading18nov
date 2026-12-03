"""Attribute native gap closure to tradable quotes and changes to the mark."""
from decimal import Decimal as D
from itertools import product
from math import floor,ceil
import sys

from aligned_pair import phase
from ioc_pilot import price_cap, levels
from mark_convergence import ROOT, SYMBOLS, filehash
from mark_frontier import HISTORICAL, Tape, load_short
from mark_frontier_checks import Oracle
from mark_frontier_forward import SLOTS
from seasonal_room import read, save

PIN="ced6f0a2a280d5f1cb624453860b4f554b1594e902d78633a33a4819914b37f8"


def load_tape(slot):
    if slot in HISTORICAL:
        tape,_,_,src=load_short(slot)
        return tape,src
    path=ROOT/f"mark_frontier_forward_{slot}_public.json.gz"
    data=read(path)
    return Tape(data["data"],data["marks"]),dict(public_sha256=filehash_bytes(path))


def filehash_bytes(path):
    from hashlib import sha256
    return sha256(path.read_bytes()).hexdigest()


def points(tape, oracle, t):
    _,rational=oracle.clock(t)
    if rational is None:
        return {s:dict(reason="clock_unverified") for s in SYMBOLS}
    low,high=rational
    possible=floor(t*1000-low)
    definite=ceil(t*1000-high)-2
    book=phase(t,tape.rows,rational)
    ctrl=[r for r in tape.controls if r["received_ms"]<=possible]
    stream=(sum(r["event"]=="connection_open" for r in ctrl)==1 and
            any(r["event"]=="subscribed" and r["received_ms"]<=definite and
                any(c["name"]=="mark_price" and set(c["symbols"])=={"MARK:"+s for s in SYMBOLS} for c in r["channels"]) for r in ctrl) and
            not any(r["event"] in {"connection_end","subscription_error"} or
                    r["event"]=="invalid_market_message" and r.get("channel")=="mark_price" for r in ctrl))
    out={}
    for s in SYMBOLS:
        quotes=book["symbols"][s]
        history=[r for r in oracle.raw["mark"][s] if r["received_ms"]<=possible]
        certain=[i for i,r in enumerate(history) if r["received_ms"]<=definite]
        marks=history[certain[-1]:] if certain else []
        valid=(stream and bool(marks) and all(a["publish_us"]<=b["publish_us"] for a,b in zip(history,history[1:])) and
               all(r["exchange_us"]==r["publish_us"] and 0<=t*10**6-r["exchange_us"]<=3_000_000 and
                   r["publish_us"]<=1000*(r["received_ms"]+low) and t*1000-r["received_ms"]-low<=3000 and
                   D(r["price"])>0 for r in marks))
        out[s]=dict(book_reasons=quotes["reasons"],mark_usable=valid,quotes=[],marks=[])
        if not quotes["reasons"]:
            out[s]["quotes"]=[[tape.by_id[i][k] for k in ("bid","ask","observation_seq")] for i in quotes["sequences"]]
        if valid:
            out[s]["marks"]=[[r["price"],r["observation_seq"]] for r in marks]
    joint=oracle.second(t)
    assert all(v["quotes"] for v in out.values())==joint["books"]
    assert all(v["marks"] for v in out.values())==joint["marks"]
    return out


def states(p):
    return [(D(b),D(a),D(m),(D(b)+D(a))/2) for (b,a,_),(m,_) in product(p.get("quotes",[]),p.get("marks",[]))]


def calculate(start,end,meta):
    initial,final=states(start),states(end)
    if not initial:
        return dict(status="unmeasured_entry")
    signs={(m>mid)-(m<mid) for _,_,m,mid in initial}
    if len(signs)!=1 or 0 in signs:
        return dict(status="indeterminate_initial_direction")
    side,=signs
    tick=D(str(meta["tick_size"]))
    qty=3*D(str(meta["contract_value"]))
    gates=[]
    for bid,ask,mark,_ in initial:
        cap=price_cap(side,bid,ask,tick)
        stop,target=levels(cap,tick,side)
        gates.append(dict(spread_bp=str((ask/bid-1)*10000),cap=str(cap),stop=str(stop),target=str(target),mark=str(mark),
                          spread_pass=(ask-bid)<=D(".003")*bid,bracket_pass=min(stop,target)<mark<max(stop,target)))
    out=dict(status="unmeasured_exit",direction=side,initial_controls=gates,
             execution_compatible=all(row["spread_pass"] and row["bracket_pass"] for row in gates))
    if not final:
        return out
    values=[]
    for (b,a,m,p),(B,A,M,P) in product(initial,final):
        quote=qty*side*(P-p)
        revaluation=qty*side*(m-M)
        closure=qty*side*((m-p)-(M-P))
        assert closure==quote+revaluation
        entry,exit_=(a,B) if side>0 else (b,A)
        gross=qty*side*(exit_-entry)
        cost=qty*D(".00089")*(exit_+entry)
        values.append([closure,quote,revaluation,gross,cost,gross-cost,gross-D("1.5")*cost])
    out["status"]="measured"
    fields=("gap_closed","midpoint_contribution","mark_contribution","executable_gross","commission_and_allowance","net","stress_net")
    for k,col in zip(fields,zip(*values)):
        out[k]=[str(min(col)),str(max(col))]
    return out


def run(slot):
    assert filehash(ROOT/"gap_attribution_protocol.md")==PIN
    tape,source=load_tape(slot)
    oracle=Oracle(tape.tape,tape.marks)
    first,last=[points(tape,oracle,slot+offset) for offset in (35,635)]
    result={s:calculate(first[s],last[s],tape.meta[s]) for s in SYMBOLS}
    save(ROOT/f"gap_attribution_{slot}.json.gz",dict(slot=slot,entry=first,exit=last,results=result,protocol=PIN,source=source,orders=0))
    print(slot,[(s,r["status"],r.get("net"),r.get("execution_compatible")) for s,r in result.items()])


if __name__=="__main__":
    for arg in sys.argv[1:]:
        slot=int(arg)
        assert slot in HISTORICAL+tuple(SLOTS)
        run(slot)
