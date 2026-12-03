"""Replay strict per-leg REST-to-WebSocket failover at the original R6 decision instant."""
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import zlib

from executable_ceiling import micros
from round6_gate_audit import describe
from round6_live_status import check
from round6_rules import SYMBOLS


ROOT = Path(__file__).resolve().parent
REST = Path("F:/codex-temp/round6-registered-20261203T0215Z")
TAPE = Path("F:/Trade-research-scratch/depth-replenishment-dec03/tape.jsonl.gz")
PACK = ROOT / "stream_feasibility_evidence.json.gz"
REPORT = ROOT / "stream_feasibility_results.json"
SCHEDULE = "417af157b8176a0a91267982c6e8f0f0362543f25d48a61281584971ed89cdc7"


def freeze():
    """Only preserve bounded, contiguous slices, never the private account state."""
    schedule = (REST / "schedule.json").read_bytes()
    assert sha256(schedule).hexdigest() == SCHEDULE
    manifest = json.loads(schedule)
    raw = TAPE.read_bytes()
    # The collector may still be sealing later clocks. Only complete lines are usable.
    messages = [json.loads(line) for line in zlib.decompressobj(31).decompress(raw).split(b"\n")[:-1]]
    wall = [r["wall_ms"] for r in messages]
    assert all(r["sequence"] == i for i,r in enumerate(messages))
    assert all(a["wall_ms"] <= b["wall_ms"] and a["mono_us"] <= b["mono_us"] for a,b in zip(messages,messages[1:]))
    packet = dict(source_prefix_sha256=sha256(raw).hexdigest(),source_prefix_bytes=len(raw),
                  schedule=schedule.decode(),start=messages[0],last_observed=messages[-1]["wall_ms"],
                  control=[r for r in messages if r["message"].get("type") != "ob_l2"],slots=[])
    for slot in range(manifest["first"], manifest["last"] + 1, 300):
        rest = (REST / f"{slot}.json").read_bytes()
        cutoff = micros(json.loads(rest)["observed_at"])
        low = bisect_left(wall,cutoff//1000-3000)
        high = bisect_right(wall,cutoff//1000)
        matched = 0 < low <= high < len(wall)
        packet["slots"].append(dict(slot=slot,rest=rest.decode(),messages=messages[low-1:high+1] if matched else []))
    packed = gzip.compress(json.dumps(packet,separators=(",",":")).encode(),mtime=0)
    with PACK.open("xb") as stream:
        stream.write(packed)


def native(messages,symbol,slot_us,decision):
    bucket = decision//1000
    publications = [r for r in messages if r["message"].get("type") == "ob_l2" and r["message"].get("sy") == symbol]
    if any(r["wall_ms"] == bucket for r in publications):
        return dict(reason="same_millisecond_as_decision")
    observed = [r for r in publications if r["wall_ms"] < bucket]
    if not observed:
        return dict(reason="no_quote_in_observed_interval")
    r = observed[-1]
    m = r["message"]
    # The socket recorder serializes full snapshots on one process with a monotonic sequence.
    local = r["wall_ms"] * 1000
    exchange,publication = m["lts"],m["ts"]
    bids,asks = [[(Decimal(p),Decimal(q)) for p,q in m[k]] for k in ("b","a")]
    depth = bool(bids and asks and 0 < bids[0][0] < asks[0][0] and min(bids[0][1],asks[0][1]) >= 3
                 and all(min(p,q)>0 for p,q in bids+asks)
                 and all(a[0]>b[0] for a,b in zip(bids,bids[1:])) and all(a[0]<b[0] for a,b in zip(asks,asks[1:])))
    fresh = min(local,exchange,publication) >= decision-3000000 and max(local,exchange,publication) <= decision
    timing = 0 < exchange <= publication <= local
    passed = timing and fresh and depth and local >= slot_us
    return dict(sequence=r["sequence"],depth=depth,fresh_at_decision=fresh,received_since_slot=local>=slot_us,
                chronology=timing,publication_minus_receipt_us=publication-local,exchange_age_us=decision-exchange,
                reason=None if passed else "unusable_snapshot")


def verify():
    raw=PACK.read_bytes()
    data=json.loads(gzip.decompress(raw))
    assert sha256(data["schedule"].encode()).hexdigest()==SCHEDULE
    schedule=json.loads(data["schedule"])
    assert [v["slot"] for v in data["slots"]]==list(range(schedule["first"],schedule["last"]+1,300))
    start=data["start"]
    assert start["message"]["endpoint"]=="wss://socket-ind-pub.testnet.deltaex.org" and set(start["message"]["symbols"])==set(SYMBOLS)
    result=dict(archive_sha256=sha256(raw).hexdigest(),schedule_sha256=SCHEDULE,rows=[])
    total=Counter()
    for row in data["slots"]:
        text=row["rest"].encode()
        r=json.loads(text)
        check(r)
        slot=r["slot"]
        assert slot==row["slot"]
        clock=micros(r["observed_at"])
        signal=r["findings"]["large_trader_divergence"]["sides"]
        decomposed=describe(r)
        assert decomposed["evaluable"] and decomposed["frozen_signal"]==bool(signal)
        out=dict(slot=slot,decision_us=clock,receipt_sha256=sha256(text).hexdigest(),divergence=signal)
        result["rows"].append(out)
        total["scheduled"]+=1
        total["divergence_signals"]+=bool(signal)
        seq=row["messages"]
        if not seq:
            assert clock<start["wall_ms"]*1000 or clock>data["last_observed"]*1000
            out["status"]="outside_websocket_tape"
            continue
        assert seq[0]["wall_ms"]<clock//1000-3000 and seq[-1]["wall_ms"]>clock//1000
        assert all(a["sequence"]+1==b["sequence"] and a["wall_ms"]<=b["wall_ms"] and a["mono_us"]<=b["mono_us"] for a,b in zip(seq,seq[1:]))
        controls=[v["message"] for v in data["control"] if v["wall_ms"]<=clock//1000]
        assert [v["type"] for v in controls]==["capture_start","connection_open","subscriptions"]
        assert any(ch["name"]=="ob_l2" and set(ch["symbols"])==set(SYMBOLS) for ch in controls[-1]["channels"])
        legs={}
        for s in SYMBOLS:
            book=r["books"][s]
            end=r["observed_at"]
            assert book["fresh"]==(slot<=book["received_at"]<=end and book["exchange_at"]<=book["received_at"]
                    and 0<=end-book["received_at"]<=3 and 0<=end-book["exchange_at"]<=3 and book["bid"]<book["ask"])
            qualified=(book["fresh"] is True and book["bid"]>0 and book["bid"]<book["ask"] and
                       min(book["bid_contracts"],book["ask_contracts"])>=3)
            ws=native(seq,s,slot*1000000,clock)
            alt=ws["reason"] is None
            legs[s]=dict(rest=qualified,ws=ws,selected="REST" if qualified else "WS" if alt else None)
            total["rest_eligible_legs"]+=qualified
            total["stream_eligible_legs"]+=alt
            total["rest_failed_legs_rescued"]+=alt and not qualified
        out.update(status="matched",legs=legs,rest_all=all(x["rest"] for x in legs.values()),
                   ws_all=all(x["ws"]["reason"] is None for x in legs.values()),combined_all=all(x["selected"] for x in legs.values()))
        total["overlap"]+=1
        total["overlap_signals"]+=bool(signal)
        for name in ("rest_all","ws_all","combined_all"):
            total[name]+=out[name]
        total["combined_and_signal"]+=bool(out["combined_all"] and signal)
    result.update(counts=dict(total),orders=0,account_pnl=None)
    return result


if __name__=="__main__":
    if "--freeze" in sys.argv:
        freeze()
    result=verify()
    if "--publish" in sys.argv:
        REPORT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    elif REPORT.exists():
        assert result==json.loads(REPORT.read_bytes())
    print(result["counts"])
