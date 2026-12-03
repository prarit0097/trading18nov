"""Recompute observed latencies and causal clock offset bounds from the public sample."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent


def stats(data):
    return {"n":len(data),"min":min(data),"median":median(data),"max":max(data)} if data else {"n":0}


def interval(rows):
    if not rows:
        return None
    low, high = max(r[0] for r in rows), min(r[1] for r in rows)
    return dict(lower_ms=low,upper_ms=high,consistent=low<=high)


def audit(file):
    raw = json.loads(file.read_bytes())
    stamps = [raw["begin"],raw["end"]]
    lag, ping_rtt, snapshot_ages, status_times, pong_fields = [],[],[],[],[]
    for group in raw["socket"]:
        stamps.extend(t for t in [group["opened"],group["ping"],group["subscription"],group["terminal"]] if t)
        if group["pong"]:
            receipt = group["pong"]["receipt"]
            stamps.append(receipt)
            assert group["pong"]["message"]["type"] == "pong" and group["ping"]["mono_us"] <= receipt["mono_us"]
            ping_rtt.append((receipt["mono_us"]-group["ping"]["mono_us"])/1000)
            pong_fields.append(sorted(group["pong"]["message"]))
        if group["snapshot"]:
            receipt = group["snapshot"]["receipt"]
            stamps.append(receipt)
            msg = group["snapshot"]["message"]
            assert msg["type"] == "system_status" and msg["event"] == "snapshot"
            status_times.append(msg["timestamp"])
            snapshot_ages.append((receipt["wall_ms"]*1000-msg["timestamp"])/1_000_000)
        for obs in group["books"]:
            receipt = obs["receipt"]
            stamps.append(receipt)
            msg = obs["message"]
            assert msg["type"] == "ob_l1" and msg["sy"] == "BTCUSD" and isinstance(msg["ts"],int)
            lag.append((msg["ts"]-receipt["wall_ms"]*1000)/1000)

    bybit,deltas,server_times = [],[],[]
    data = raw["bybit_http"]
    for family in (data,raw["delta_http"]):
        for row in family:
            stamps.extend([row["start"],row["end"]])
            assert row["end"]["mono_us"] >= row["start"]["mono_us"]
    for r in data:
        if r.get("status") == 200 and r.get("server_ns") and r["age"] in (None,"0") and "hit" not in (r["cache"] or "").lower():
            # End is likely truncated by Date.now(), so allow a full extra local millisecond.
            server_us = int(r["server_ns"])//1000
            server_times.append(server_us)
            bybit.append(((server_us - (r["end"]["wall_ms"]+1)*1000)/1000,
                          (server_us + 1 - r["start"]["wall_ms"]*1000)/1000))
    if any(a >= b for a,b in zip(server_times,server_times[1:])):
        raise ValueError("Repeated or decreasing Bybit server time")
    for r in raw["delta_http"]:
        if r.get("success") and r.get("status")==200 and r["date_header"] and r["age"] in (None,"0") and "hit" not in (r["cache"] or "").lower():
            server_ms = int(parsedate_to_datetime(r["date_header"]).timestamp())*1000
            # Whole-second header with unspecified rounding. Conditional on generation in-flight
            # and the serving HTTP clock being within one second of the printed header.
            deltas.append((server_ms-1000-r["end"]["wall_ms"]-1,server_ms+1000-r["start"]["wall_ms"]))
    wall_minus_mono = [s["wall_ms"]-raw["begin"]["wall_ms"]-(s["mono_us"]-raw["begin"]["mono_us"])/1000 for s in stamps]
    variation = max(wall_minus_mono)-min(wall_minus_mono)
    if variation > 2:
        raise ValueError("Local observed wall and monotonic clocks diverged by more than 2 ms")
    previous = json.loads((HERE/"book_transport_results.json").read_bytes())
    comparisons = {}
    for name,study in previous.items():
        prior = [q["ws"]["publication_after_local_receipt_us"]/1000 for row in study["rows"]
                 if row["status"] == "matched" for q in row["symbols"].values()
                 if q["ws"].get("publication_after_local_receipt_us",0) > 0]
        comparisons[name]=stats(prior)
    return dict(raw_sha256=sha256(file.read_bytes()).hexdigest(), started_utc=datetime.fromtimestamp(
        raw["begin"]["wall_ms"]/1000,timezone.utc).isoformat(),
        finished_utc=datetime.fromtimestamp(raw["end"]["wall_ms"]/1000,timezone.utc).isoformat(),
        local_elapsed_clock_difference_range_ms=round(variation,3), subscriptions=len(raw["socket"]),
        pong_fields=pong_fields, pong_rtt_ms=stats(ping_rtt), snapshot_distinct_times=len(set(status_times)),
        snapshot_age_seconds=stats(snapshot_ages), publish_minus_receipt_ms=stats(lag),
        positive_publication_leads=sum(v>0 for v in lag),
        conditional_book_offset_lower_ms=max(lag)-1 if lag else None,
        book_offset_upper_ms=None, public_book_clock_calibrated=False,
        bybit_usable=len(bybit), bybit_rest_offset_ms=interval(bybit),
        delta_http_usable=len(deltas), delta_http_date_offset_ms=interval(deltas),
        earlier_native_publication_leads_ms=comparisons)


if __name__ == "__main__":
    result=audit(Path(sys.argv[1]))
    print(json.dumps(result,indent=2))
