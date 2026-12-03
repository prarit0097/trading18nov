"""Seal raw public tapes, verify every prospective timestamp, and reconcile live decisions."""
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
import gzip
import json
import sys

from aligned_pair import scenarios
from mark_book_window_checks import read_chunks
from mark_frontier import ARMS, STRESS, SYMBOLS, Tape, enterable, risk
from mark_frontier_checks import Oracle, match
from mark_frontier_forward import PIN, REG, ROOT, SCRATCH, SLOTS, filehash
from quote_queue import project_capture


def digest(data):
    return sha256(data).hexdigest()


def pack(path, obj):
    data=json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if path.exists():
        assert gzip.decompress(path.read_bytes())==data
    else:
        with path.open("xb") as f:
            f.write(gzip.compress(data,mtime=0))


def source(slot):
    folder=SCRATCH/str(slot)
    group,=folder.glob("run-*")
    data=project_capture(slot,PIN)
    rows=[]
    for chunk in data["recorder"]["chunks"]:
        body=(group/chunk["file"]).read_bytes()
        assert digest(body)==chunk["sha256"]
        rows.extend(json.loads(x) for x in gzip.decompress(body).splitlines())
    marks=[r for r in rows if r["kind"]=="mark"]
    assert read_chunks(slot,data["recorder"],data,marks)==len(rows)
    receipts=[]
    for t in range(slot+25,slot+45):
        decision=folder/f"frontier-decision-{t}.json"
        saved=folder/f"frontier-saved-{t}.json"
        units=[json.loads(p.read_bytes()) if p.exists() else None for p in (decision,saved)]
        raw=units[0]
        if raw and "seq" in raw:
            last=rows[raw["seq"]-1]
            assert last["received_ms"]==raw["prefix_ms"] and last["observation_seq"]==raw["seq"]
        else:last=None
        receipts.append(dict(t=t,decision=raw,saved=units[1],source_hashes=[
            digest(p.read_bytes()) if p.exists() else None for p in (decision,saved)],
            last_packet=None if last is None else {k:last[k] for k in ("observation_seq","received_ms","kind")}))
    return dict(data=data,marks=marks,receipts=receipts)


def decomposition(tape,t):
    _,_,books,marks=tape.evidence(t)
    gross=D(0);spreads=D(0);expenses=D(0)
    min_spread_only=D(0);min_base_net=D(0)
    by_coin={}
    for symbol in SYMBOLS:
        possible=[]
        qty=3*D(str(tape.meta[symbol]["contract_value"]))
        for seq,m in product(books["symbols"][symbol]["sequences"],marks[symbol]):
            b=tape.by_id[seq];bid,ask,p=map(D,(b["bid"],b["ask"],m["price"]))
            mid=(bid+ask)/2;side=1 if p>mid else -1
            movement=qty*abs(p-mid);spread=qty*(ask-bid)
            entry=ask if side>0 else bid
            exit_=p-side*(ask-bid)/2
            cost=qty*STRESS*(entry+exit_)
            possible.append((movement-spread-cost,movement,spread,cost))
        _,move,width,charge=min(possible)
        gross+=move;spreads+=width;expenses+=charge
        by_coin[symbol]=dict(direction="L" if p>mid else "S",mark_move=str(move),
                             combined_spread=str(width),stressed_charge=str(charge),
                             room=str(move-width-charge))
        min_spread_only+=min(m-s for _,m,s,c in possible)
        min_base_net+=min(m-s-c/D("1.5") for _,m,s,c in possible)
    return dict(mark_move=str(gross),two_half_spreads=str(spreads),stressed_charges=str(expenses),
                after_spread=str(gross-spreads),worst_spread_only=str(min_spread_only),
                worst_base_net=str(min_base_net),room=str(gross-spreads-expenses),by_coin=by_coin)


def verify_endpoints(tape, entry, exit_, model, code):
    if not entry["usable"] or not exit_["usable"]:
        assert all(model.get(k) is None for k in ARMS)
        return
    for arm,side_code in zip(ARMS,(code,code.translate(str.maketrans("LS","SL")),"LLLL")):
        estimate=model[arm]
        if estimate["status"]=="risk_veto":continue
        assert estimate["status"]=="priced_public_endpoint"
        for cost,key in ((D(".00089"),"net"),(D(".001335"),"stress_net")):
            lows=[]; highs=[]
            for s,c in zip(SYMBOLS,side_code):
                sign=1 if c=="L" else -1
                priced=[]
                qty=D(str(tape.meta[s]["contract_value"]))*3
                for first,last in product(entry["symbols"][s]["sequences"],exit_["symbols"][s]["sequences"]):
                    buy=tape.by_id[first];sell=tape.by_id[last]
                    opened=D(buy["ask" if sign==1 else "bid"])
                    closed=D(sell["bid" if sign==1 else "ask"])
                    gross=sign*qty*(closed-opened)
                    priced.append(gross-cost*qty*(closed+opened))
                lows.append(min(priced));highs.append(max(priced))
            assert [sum(lows),sum(highs)]==list(map(D,estimate[key]))


def evidence_at_witness(item,archive,ref,row,oracle):
    z=item["decision"];done=item["saved"];t=item["t"]
    if not z or not done or "row" not in z:
        return dict(t=t,verified=False,reason="missing_live_decision")
    assert t==z["t"]==done["t"] and z["protocol"]==PIN
    seq=z["seq"]
    prefix=dict(archive["data"],books_and_controls=[r for r in archive["data"]["books_and_controls"] if r["observation_seq"]<=seq])
    past_marks=[r for r in archive["marks"] if r["observation_seq"]<=seq]
    match(z["row"],Oracle(prefix,past_marks).second(t))
    expected=oracle.second(t)
    match(row,expected)
    try:
        match(z["row"],row)
    except AssertionError:
        return dict(t=t,verified=False,reason="live_partial_prefix_differed")
    bounds=oracle.clock(t)[1];end=oracle.clock(t+10)[1]
    if bounds is None or end is None:
        return dict(t=t,verified=False,reason="uncalibrated")
    early=z["begin"];late=done["saved"]
    aligned=all(abs((p[0]-ref[0])-(p[1]-ref[1]))<=10_000_000 for p in (early,late))
    strict=aligned and early[1]<=late[1] and F(early[0],10**9)+bounds[0]/1000>t and F(late[0],10**9)+end[1]/1000<t+10
    cut_proven=F(z["prefix_ms"])+bounds[0]>t*1000
    certain=bool(strict and cut_proven)
    return dict(t=t,verified=certain,clock_timely=bool(strict),cut_complete=bool(cut_proven))


def run(slot,raw):
    assert slot in SLOTS and filehash(REG)==PIN
    p=ROOT/f"mark_frontier_forward_{slot}_public.json.gz"
    if raw:pack(p,source(slot))
    a=json.loads(gzip.decompress(p.read_bytes())); data=a["data"];marks=a["marks"]
    oracle=Oracle(data,marks);tape=Tape(data,marks)
    joint=[];rows=[];witnesses=[];g=Counter();best=None;action=None
    witness={v["t"]:v for v in a["receipts"]}
    for t in range(slot+25,slot+646):
        row,book=tape.second(t)
        match(row,oracle.second(t))
        rows.append(row)
        schedule=enterable(t,slot+655)
        for key,passes in (("books",row["books"]),("marks",row["marks"]),("joint",row["books"] and row["marks"]),("consistent",row["code"] is not None),("schedule",schedule)):
            g[key]+=int(passes)
        if schedule:
            check=evidence_at_witness(witness[t],a,data["run"]["start"],row,oracle)
            witnesses.append(check)
        if row["room"] is None:continue
        d=decomposition(tape,t)
        assert D(d["room"])==D(row["room"])
        joint.append(dict(t=t,**d))
        if best is None or D(d["room"])>D(best["room"]):best=dict(t=t,code=row["code"],**d)
        g["positive_before_charges"]+=int(D(d["worst_spread_only"])>0)
        g["positive_base_cost"]+=int(D(d["worst_base_net"])>0)
        positive=D(d["room"])>0
        g["positive"]+=int(positive)
        if not (positive and schedule):continue
        g["positive_and_schedule"]+=1
        if action is not None:continue
        at,entry=tape.second(t+10); _,_,exit_,_=tape.evidence(t+610)
        all_witnessed=all(w["verified"] for w in witnesses)
        side=at["code"]==row["code"] and at["room"] is not None and D(at["room"])>0
        allowed=risk(entry,tape.meta,row["code"]) if side and all_witnessed else None
        outcome={}
        if allowed:
            label=dict(status="signal",directions={s:(1 if c=="L" else -1) for s,c in zip(SYMBOLS,row["code"])})
            outcome=scenarios(entry,exit_,tape.meta,label)
            verify_endpoints(tape,entry,exit_,outcome,row["code"])
        action=dict(t=t,complete_live_witness=all_witnessed,entry=at,side_and_cost_pass=side,risk_pass=allowed,
                    exit_epoch=t+610,exit_book_usable=exit_["usable"],models={k:outcome.get(k) for k in ARMS})
    checks=dict(witness_count=len(witnesses),strictly_verified=sum(w["verified"] for w in witnesses),compared_seconds=len(rows),
                original_packets=data["total_rows"])
    assert len(rows)==621 and len(witnesses)==20
    outcome=dict(slot=slot,protocol=PIN,public_source_sha256=digest(p.read_bytes()),gates=dict(g),
                 checks=checks,peak=best,first_qualifying_attempt=action,live=witnesses,seconds=rows,
                 decomposition=joint,orders=0,account_pnl=None)
    pack(ROOT/f"mark_frontier_forward_{slot}_results.json.gz",outcome)
    print(slot,checks,dict(g),best,action,flush=True)


def prior_room():
    from mark_frontier import HISTORICAL, load_short
    from mark_frontier_checks import PARTIAL
    from mark_frontier_forward import split
    out={}
    for slot in HISTORICAL+(PARTIAL,):
        name=ROOT/f"mark_frontier_{slot}{'_partial' if slot==PARTIAL else ''}.json.gz"
        report=json.loads(gzip.decompress(name.read_bytes()))
        if slot==PARTIAL:
            pause=json.loads((ROOT/f"mark_convergence_{slot}_pause.json").read_bytes())
            raw=gzip.decompress((ROOT/f"mark_convergence_{slot}_partial.jsonl.gz").read_bytes())
            rows=[json.loads(r) for r in raw.splitlines()]
            tape=Tape(*split(rows,dict(start=pause["start"],probes={"entry":pause["entry_clock"]})))
            observed=report["observed_seconds"]
        else:
            tape=load_short(slot)[0];observed=report["seconds"]
        figures=[]
        for row in observed:
            if row["room"] is None:continue
            d=decomposition(tape,row["t"])
            assert D(row["room"])==D(d["room"])
            figures.append(dict(t=row["t"],**{k:v for k,v in d.items() if k!="by_coin"}))
        out[slot]=dict(source_sha256=digest(name.read_bytes()),consistent=len(figures),spread_only=sum(
            D(r["worst_spread_only"])>0 for r in figures),base=sum(D(r["worst_base_net"])>0 for r in figures),
            stress=sum(D(r["room"])>0 for r in figures),peak=max(figures,key=lambda r:D(r["room"])))
    print(json.dumps(out,indent=2))
    pack(ROOT/"mark_frontier_prior_costs.json.gz",out)


def witness_fixtures():
    from mark_frontier_checks import PARTIAL
    from mark_frontier_forward import split
    stem=ROOT/f"mark_convergence_{PARTIAL}"
    read=lambda suffix:json.loads((ROOT/(stem.name+suffix)).read_bytes())
    pause=read("_pause.json");w=read("_witness.json")
    raw=gzip.decompress((ROOT/(stem.name+"_partial.jsonl.gz")).read_bytes())
    rows=[json.loads(r) for r in raw.splitlines()]
    run=dict(start=pause["start"],probes={"entry":pause["entry_clock"]})
    data,marks=split(rows,run);ref=Oracle(data,marks);t=PARTIAL+35
    signal=ref.second(t)
    z=dict(t=t,protocol=PIN,seq=w["prefix_end_seq"],prefix_ms=w["prefix_end_ms"],
           begin=w["began"],row=signal)
    item=dict(t=t,decision=z,saved=dict(t=t,saved=w["completed"]))
    def verify(x):
        return evidence_at_witness(x,dict(data=data,marks=marks),run["start"],signal,ref)
    assert verify(item)["verified"]
    late=[i+12_000_000_000 for i in w["completed"]]
    assert not verify(dict(item,saved=dict(t=t,saved=late)))["verified"]
    assert not verify(dict(item,decision=dict(z,prefix_ms=t*1000-2000)))["verified"]
    assert not verify(dict(item,decision=None))["verified"]
    print("Four independently reconciled decision-witness fixtures passed")


if __name__=="__main__":
    if sys.argv[1]=="--prior":
        prior_room()
    elif sys.argv[1]=="--fixtures":
        witness_fixtures()
    else:
        run(int(sys.argv[1]),"--raw" in sys.argv)
