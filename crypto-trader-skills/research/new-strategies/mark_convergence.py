"""Four signed executable quotes relative to contemporaneous testnet mark publications."""
from decimal import Decimal as D
from itertools import product
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json

from aligned_pair import calibrated, scenarios, PRODUCTS
from aligned_pair_checks import options
from quote_queue import SYMBOLS, quote_snapshot, SOURCES, digest
from quote_queue_capture import ROOT, SCRATCH
from residual_forward import filehash

SPEC = ROOT/"mark_convergence_protocol.md"
PIN = "9b8b59ff3e4ce34d3061adc22a8ce427932984a7afa7dcb26906f106337107a4"
HISTORICAL = (1796276100,1796277900,1796278800,1796279700)
FORWARD = tuple(int(datetime(2026,12,3,h,m,tzinfo=timezone.utc).timestamp()) for h,m in ((13,45),(14,5)))
STRESS = D("0.001335")


def jsonzip(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def save_json(p,obj):
    if p.exists():
        assert json.loads(p.read_bytes()) == obj
        return
    with p.open("x",encoding="utf8",newline="\n") as f:
        json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False)
        f.write("\n")


def mark_quotes(t,marks,controls,bounds):
    if bounds is None:
        return None
    low,high=bounds
    latest=t*1000-low
    seen=[r for r in controls if r["received_ms"]<=latest]
    ack=any(r["event"]=="subscribed" and r["received_ms"]+1<t*1000-high and
            any(c["name"]=="mark_price" and set(c["symbols"])=={"MARK:"+s for s in SYMBOLS} for c in r["channels"])
            for r in seen)
    interrupted=any(r["event"] in ("connection_end","subscription_error") or
                    r["event"]=="invalid_market_message" and r.get("channel")=="mark_price" for r in seen)
    if not ack or interrupted or sum(r["event"]=="connection_open" for r in seen)!=1:
        return None
    selected={}
    for s in SYMBOLS:
        prefix=[r for r in marks if r["symbol"]==s and r["received_ms"]<=latest]
        choices=options(prefix,t,low,high)
        if not choices or any(a["publish_us"]>b["publish_us"] for a,b in zip(prefix,prefix[1:])):
            return None
        for r in choices:
            if not (r["exchange_us"]==r["publish_us"] and r["publish_us"]<=1000*(r["received_ms"]+low)
                    and 0<=t*10**6-r["publish_us"]<=3*10**6 and t*1000-r["received_ms"]-low<=3000
                    and D(str(r["price"])).is_finite() and D(str(r["price"]))>0):
                return None
        selected[s]=choices
    return selected


def snapshot(t,stage,tape,marks):
    rows=tape["books_and_controls"]
    by_id={r["observation_seq"]:r for r in rows}
    run=tape["run"];probes=run.get("probes") or {k:v["before"] for k,v in run["phases"].items()}
    book=quote_snapshot(t,stage,probes,run,rows,by_id)
    bounds=calibrated(probes[stage],run["start"],t,True)["range_ms"]
    quotes=mark_quotes(t,marks,[r for r in rows if r["kind"]=="control"],bounds)
    verdict=dict(book_usable=bool(book["usable"]),mark_usable=quotes is not None,code=None,
                 hurdle=None,minimum_stress_room_usd=None,legs={})
    if not book["usable"] or quotes is None:
        return verdict,book
    sides=[];total=D(0)
    for s in SYMBOLS:
        prices=[];signs=set()
        for i,m in product(book["symbols"][s]["sequences"],quotes[s]):
            r=by_id[i];bid=D(r["bid"]);ask=D(r["ask"]);mark=D(str(m["price"]))
            mid=(bid+ask)/2
            sign=(mark>mid)-(mark<mid)
            signs.add(sign)
            entry=ask if sign>0 else bid
            predicted=mark-sign*(ask-bid)/2
            units=3*D(str(tape["products"][s]["contract_value"]))
            prices.append(units*(sign*(predicted-entry)-STRESS*(entry+predicted)))
        verdict["legs"][s]=dict(book_seq=book["symbols"][s]["sequences"],
                               mark_seq=[q["observation_seq"] for q in quotes[s]],signs=sorted(signs),
                               worst_usd=str(min(prices)))
        if len(signs)==1 and 0 not in signs:
            sides.append("L" if 1 in signs else "S")
        total+=min(prices)
    if len(sides)==4:
        verdict.update(code="".join(sides),hurdle=total>0,minimum_stress_room_usd=str(total))
    return verdict,book


def paths(slot):
    books=SOURCES.get(slot) or ROOT/f"vol_queue_{slot}_native.json.gz"
    marks=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    if slot==HISTORICAL[-1]:
        marks=ROOT/f"vol_queue_path_{slot}_marks.json.gz"
    if slot in FORWARD:
        books=ROOT/f"mark_convergence_{slot}_books.json.gz"
    return books,marks


def evaluate(slot):
    assert filehash(SPEC)==PIN
    books,mpath=paths(slot)
    tape=jsonzip(books);pack=jsonzip(mpath);marks=pack["marks"]
    assert pack["chunk_hashes"]==[c["sha256"] for c in tape["recorder"]["chunks"]]
    first,_=snapshot(slot+35,"entry",tape,marks)
    second,attempt=snapshot(slot+45,"entry",tape,marks)
    run=tape["run"];probes=run.get("probes") or {k:v["before"] for k,v in run["phases"].items()}
    rows=tape["books_and_controls"];by_id={r["observation_seq"]:r for r in rows}
    exit_book=quote_snapshot(slot+645,"exit",probes,run,rows,by_id)
    confirmed=None; witness_hash=None
    if slot in FORWARD:
        p=ROOT/f"mark_convergence_{slot}_witness.json"
        confirmed=False
        if p.exists():
            witness=json.loads(p.read_bytes());witness_hash=digest(p.read_bytes())
            assert witness["protocol"]==PIN and witness["slot"]==slot
            if witness.get("before_entry"):
                assert witness["decision"]==first
                confirmed=True
    code=first["code"] if first["hurdle"] and second["hurdle"] and first["code"]==second["code"] and confirmed is not False else None
    label=dict(status="signal",directions={s:(1 if side=="L" else -1) for s,side in zip(SYMBOLS,code)}) if code else None
    arms=scenarios(attempt,exit_book,tape["products"],label)
    result=dict(slot=slot,protocol=PIN,books_sha256=digest(books.read_bytes()),marks_sha256=digest(mpath.read_bytes()),
                witness_sha256=witness_hash,confirmed=confirmed,decision=first,attempt=second,exit_usable=exit_book["usable"],
                direction=code,candidate=arms["candidate"],reverse=arms["reverse"],long=arms["always_long"],orders=0,account_pnl=None)
    save_json(ROOT/f"mark_convergence_{slot}_result.json",result)
    return result


if __name__=="__main__":
    import sys
    for value in sys.argv[1:]:
        r=evaluate(int(value))
        print(r["slot"],r["decision"]["minimum_stress_room_usd"],r["attempt"]["minimum_stress_room_usd"],r["direction"],r["candidate"])
