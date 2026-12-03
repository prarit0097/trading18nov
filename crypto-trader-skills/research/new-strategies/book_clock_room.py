"""Separate local packet timing and exchange publication age on frozen native quotes."""
from collections import Counter
from hashlib import sha256
import gzip
import json
import sys

import abstention_verified as control

OUTPUT = control.ROOT / "book_clock_room_results.json"


def explain(phase, books):
    due, at = phase["due"], phase["at"]
    if len(books) != 4:
        return {"state": "unobserved_packet"}
    if any(v["bid"] <= 0 or v["ask"] <= v["bid"] or min(v["bid_size"],v["ask_size"]) < 3 for v in books):
        return {"state": "price_or_size"}
    if any(v["updated_at"] > v["received"] for v in books):
        return {"state": "clock_inconsistent"}
    oldest = min(v["updated_at"] for v in books)
    newest = max(v["updated_at"] for v in books)
    latest_allowed = min(due+3, oldest+3)
    earliest_knowable = max(due,newest)
    all_received = max(v["received"] for v in books)
    actual = at <= latest_allowed
    minimal_local = all_received <= latest_allowed
    ideal = earliest_knowable <= latest_allowed
    assert earliest_knowable <= all_received <= at and actual <= minimal_local <= ideal
    return dict(state="priced" if actual else "local_processing" if minimal_local else
                "delivery_or_exchange_timing" if ideal else "no_common_instant",
                actual=actual, immediate_processing=minimal_local, instantaneous_delivery=ideal,
                stale_at_due=oldest+3<due, span_over_three=newest-oldest>3,
                newest_past_deadline=newest>due+3, available_window_s=latest_allowed-earliest_knowable,
                seconds_between_exchange_updates=newest-oldest)


def calculate():
    raw=control.INPUT.read_bytes()
    data=json.loads(gzip.decompress(raw))
    verified=control.evaluate(data)
    rows=[]
    for row,proof in zip(data["rows"],verified["rows"],strict=True):
        for kind in ("entry","exit"):
            status=proof[kind]["state"]
            record=dict(t=row["t"],phase=kind,original=status)
            if row[kind] is None or status=="missed":
                analysis=dict(state=status)
            else:
                p=control.unpack(row[kind])
                analysis=explain(p,list(p["packets"].values()))
                assert (analysis.get("actual") is True)==(status=="usable")
            rows.append(dict(record,**analysis))
    return dict(input_sha256=sha256(raw).hexdigest(),cutoff=data["cutoff"],
                registered=verified["registered"],elapsed=len(data["rows"]),rows=rows,
                counts=dict(Counter(r["state"] for r in rows)),orders=0)


if __name__=="__main__":
    out=calculate()
    if "--write" in sys.argv:
        control.replace(OUTPUT,control.encoded(out)+b"\n")
    assert out == json.loads(OUTPUT.read_bytes())
    print(out["counts"])
