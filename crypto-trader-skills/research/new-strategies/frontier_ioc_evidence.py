"""Exact-scope, public-only readiness adapter for the one registered frontier IOC window."""
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
from pathlib import Path
import json

from basket_replay import levels
from ioc_pilot import price_cap
from mark_frontier import Tape, enterable, risk
from aligned_pair import CASH,ORDERS,reserve
from mark_frontier_checks import Oracle, match
from mark_frontier_forward import split
from pilot_lifecycle import SYMBOLS

from frontier_ioc_active import ROOT,REG,REG_SHA,STUDY,SLOT,PROTOCOL,LEGACY,LEGACY_SHA
FEE_STRESS=D(".001335")


def insist(ok,reason):
    if not ok:raise ValueError(reason)


def file_hash(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def registration():
    insist(__debug__,"Optimized Python disables native evidence assertions")
    insist(file_hash(LEGACY)==LEGACY_SHA and file_hash(REG)==REG_SHA,"Changed study registration")
    r=json.loads(REG.read_bytes())
    insist(r["slot"]==SLOT and r["study"]==STUDY and r["environment"]=="india_testnet" and
           r["registered_at"]<SLOT-35 and r["contracts"]==3 and r["submit_deadline"]==SLOT+60,
           "Wrong registration")
    insist(r["pins"][PROTOCOL.name]==file_hash(PROTOCOL),"Protocol pin missing")
    if REG!=LEGACY:
        insist(r["replaces"]==LEGACY_SHA and r["slot"]!=1796315100 and r["study"]!="delta-demo-mark-frontier-ioc-v1" and
               r["cutoff_utc"]==r["slot"]-35 and r["first_offset"]==25 and r["last_offset"]==44 and r["repeat_seconds"]==10,
               "Registration replacement or deadlines differ")
    for name,expected in r["pins"].items():insist(file_hash(ROOT/name)==expected,"Changed pinned input "+name)
    return r


def prefix_sha(rows):
    h=sha256()
    for q in rows:
        h.update(json.dumps(q,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
        h.update(b"\n")
    return h.hexdigest()


def lineage(slot,run,rec):
    r=registration()
    insist(slot==SLOT and run["slot"]==SLOT and run["protocol"]==r["pins"][PROTOCOL.name] and
           run["registered"][0]<(SLOT-35)*10**9,"Unregistered collector or public-only window")
    insist(rec["source"]=="wss://socket-ind-pub.testnet.deltaex.org" and
           rec["program_sha256"]==r["pins"]["passive_microtape.mjs"] and set(rec["symbols"])==set(SYMBOLS) and
           set(rec["channels"])=={"ob_l1","trades","mark_price"} and run["recorder_pid"]==rec["pid"] and
           (SLOT-35)*1000<=rec["start_ms"]<(SLOT-30)*1000 and rec["nominal_end_ms"]-rec["start_ms"]==690000,
           "Collector identity or recording window mismatch")


def evidence(rows,run,t):
    insist(rows and all(q["observation_seq"]==j for j,q in enumerate(rows,1)) and
           all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:])),"Incomplete native packet sequence")
    base,marks=split(rows,run)
    tape=Tape(base,marks)
    row,book=tape.second(t,True)
    oracle=Oracle(base,marks)
    match(row,oracle.second(t))
    limits=oracle.clock(t)[1]
    insist(limits and rows[-1]["received_ms"]+limits[0]>t*1000,"Unobserved decision cutoff")
    _,_,_,mm=tape.evidence(t,True)
    native={}
    if row["code"]:
        for s in SYMBOLS:
            native[s]=dict(books=[tape.by_id[i] for i in book["symbols"][s]["sequences"]],marks=mm[s])
    return row,native,book,tape.meta


def native_terms(first,second,signs,meta):
    caps={};why={};room=D(0)
    for s,d in zip(SYMBOLS,signs):
        direction=1 if d=="L" else -1
        tick=D(str(meta[s]["tick_size"]))
        snapshots=[first[s],second[s]]
        caps_seen=[];reasons=set()
        for snap in snapshots:
            for q in snap["books"]:
                bid,ask=D(q["bid"]),D(q["ask"])
                if not (0<bid<ask and (ask-bid)/bid<=D(".003")):reasons.add("spread_over_30bp_or_crossed")
                if min(D(q["bid_contracts"]),D(q["ask_contracts"]))<3:reasons.add("thin_book")
                caps_seen.append(price_cap(direction,bid,ask,tick))
        cap=min(caps_seen) if direction>0 else max(caps_seen)
        stop,target=levels(cap,tick,direction)
        lo,hi=sorted((stop,target))
        for snap in snapshots:
            if any(not lo<D(str(m["price"]))<hi for m in snap["marks"]):reasons.add("mark_outside_protection")
        if any(direction*(cap-D(q["ask"] if direction>0 else q["bid"]))<0 for snap in snapshots for q in snap["books"]):
            reasons.add("cannot_cross_all_feasible_quotes_at_cap")
        # At the frozen IOC cap, worst modeled cost can exceed the displayed-entry model.
        estimates=[]
        for q,m in product(second[s]["books"],second[s]["marks"]):
            a,b,mark=D(q["ask"]),D(q["bid"]),D(str(m["price"]))
            terminal=mark-direction*(a-b)/2
            estimates.append(3*D(str(meta[s]["contract_value"]))*(direction*(terminal-cap)-FEE_STRESS*(terminal+cap)))
        room+=min(estimates)
        caps[s]=dict(cap=str(cap),stop=str(stop),target=str(target),side="buy" if direction>0 else "sell")
        if reasons:why[s]=sorted(reasons)
    return caps,why,room


def choose(rows,run,candidate,attempt):
    first,first_levels,_,meta=evidence(rows,run,candidate)
    again,levels_at_entry,book,_=evidence(rows,run,attempt)
    insist(enterable(candidate,SLOT+655) and SLOT+25<=candidate<=SLOT+44 and attempt==candidate+10,
           "Different scheduled signal or entry")
    if not (first["code"] and first["room"] is not None and D(first["room"])>0 and
            again["code"]==first["code"] and again["room"] is not None and D(again["room"])>0):
        return dict(status="native_hurdle_or_direction_veto",decision=first,recheck=again)
    caps,issues,room=native_terms(first_levels,levels_at_entry,first["code"],meta)
    reserve_pass=risk(book,meta,first["code"]) is True
    directions=dict(zip(SYMBOLS,[1 if c=="L" else -1 for c in first["code"]]))
    cap_prices={s:D(v["cap"]) for s,v in caps.items()}
    cap_budget=reserve(ORDERS,cap_prices,directions,meta,CASH,D(0)) is not None
    if issues:status="original_price_or_mark_veto"
    elif not (reserve_pass and cap_budget):status="public_budget_veto"
    elif room<=0:status="cap_reprices_stress_room_to_zero_or_loss"
    else:status="public_review_only"
    return dict(status=status,decision=first,recheck=again,terms=caps,issues=issues,
                capped_stress_room_usd=str(room),public_budget_pass=reserve_pass,capped_budget_pass=cap_budget)
