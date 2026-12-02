import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path

root = Path(sys.argv[1])
scan_file = root / "screen39-r81.json"
scan = json.loads(scan_file.read_bytes())
routes = scan["routes"]
counts = scan["counts"]
assert scan["threshold_strict_btc_per_eth"] == 0.0007
assert counts["route_days"] == len(routes)
assert {route["day"] for route in routes} == {"2021-11-01", "2021-12-01"}
assert len({(route["day"], tuple(tuple(leg) for leg in route["route"])) for route in routes}) == len(routes)
new_a = {"gate-io", "ftx"}
new_bc = {"bitfinex", "gate-io", "kraken", "ftx"}

def exact_gap(event):
    a, b, c = event["lanes"]
    if event["direction"] == "direct sell":
        return D(str(a["bid"])) - D(str(b["ask"])) / D(str(c["bid"]))
    assert event["direction"] == "direct buy"
    return D(str(b["bid"])) / D(str(c["ask"])) - D(str(a["ask"]))

def witnessed(event, route):
    gap = exact_gap(event)
    assert abs(gap - D(str(event["gap_btc_per_eth"]))) < D("1e-16")
    return {**event, "gap_decimal": str(gap), "date": route["day"], "route": route["route"]}

summary, all_max, all_fresh, matched = [], [], [], []
for r in routes:
    a, b, c = [leg[0] for leg in r["route"]]
    assert a != b == c
    if r["day"] == "2021-12-01":
        assert a in new_a or b in new_bc
    clocks = {}
    for clock in ("utc_500ms", "market_change_clock"):
        found = r[clock]
        side_counts = [s["raw_trigger_polls"] for s in found["both"]]
        fresh_counts = [s["trigger_polls_exchange_causal_and_5s_last_update"] for s in found["both"]]
        clocks[clock] = {
            "usable": found["valid"],
            "usable_causal_and_fresh": found["valid_both_clocks_within_5s"],
            "raw_counts": side_counts,
            "fresh_counts": fresh_counts,
        }
        for v in found["both"]:
            all_max.append((clock, witnessed(v["max_gap"], r)))
            if v["max_both_clocks_recent_gap"]:
                all_fresh.append((clock, witnessed(v["max_both_clocks_recent_gap"], r)))
            if v["raw_trigger_polls"]:
                assert exact_gap(v["max_gap"]) > D("0.0007")
                for hit in v["earliest_strict_witnesses"]:
                    assert exact_gap(hit) > D("0.0007")
                    assert hit["all_exchange_clock_le_cut"] and hit["oldest_latest_update_age_us"] <= 5_000_000
                    matched.append({"polling_clock": clock, **witnessed(hit, r)})
    summary.append({"date": r["day"], "route":r["route"], "clocks":clocks})
for key, row, clock, count_type in (
    ("raw_500ms_threshold_polls", "500 ms", "utc_500ms", "raw_counts"),
    ("raw_all_event_threshold_polls", "event", "market_change_clock", "raw_counts"),
    ("event_threshold_polls_causal_5s", "fresh", "market_change_clock", "fresh_counts"),
):
    assert counts[key] == sum(sum(r["clocks"][clock][count_type]) for r in summary), row
book_rows = []
for row in scan["feed_manifest"]:
    clean = row.copy()
    if clean.get("file"):
        clean["file"] = Path(clean["file"]).name
    book_rows.append(clean)
assert sum(r.get("bytes", 0) for r in book_rows if not r.get("reused_prior_capture")) < 290_000_000
threshold = "0.0007"
def peak(results, clock, day=None):
    candidates = [w for k,w in results if k == clock and (day is None or w["date"] == day)]
    return max(candidates, key=lambda w: D(w["gap_decimal"])) if candidates else None

result = {
    "strategy_id": 39,
    "results": [],
    "coverage": [[39, "Pending · expanded venue scan found no qualifying entry",
                  f"{counts['route_days']} new route-days and {counts['usable_event_polls']:,} receipt-time checks produced {counts['event_threshold_polls_causal_5s']} fresh strict-threshold events. The original account settings and settled order legs remain unverified."]],
    "qualification": "Quotes provide source-price threshold observations only. No executed order, lifecycle or performance is inferred.",
    "source": "https://www.fmz.com/strategy/144257",
    "source_sha256": hashlib.sha256((root/"39.md").read_bytes()).hexdigest(),
    "protocol_sha256":hashlib.sha256((root/"protocol.md").read_bytes()).hexdigest(),
    "scan_sha256": hashlib.sha256(scan_file.read_bytes()).hexdigest(),
    "conditions":{"threshold_strict_btc_per_eth":threshold, "hedge_amount_eth":"0.1",
                  "spot_shared_pair_account":True, "direct_spot_account_distinct":True},
    "scope": "November 1, 2021 was not screened in the prior rounds. December 1 combines reused verified quotes with at least one new venue route leg. Provider venue data available only as public first-day captures. A shared B/C quote account is a modeled configuration.",
    "counts": counts,
    "new_download_bytes":sum(r.get("bytes", 0) for r in book_rows if not r.get("reused_prior_capture")),
    "max_gaps": {c:{"receipt":peak(all_max,c),"receipt_and_native_within_5s":peak(all_fresh,c)} for c in ("utc_500ms","market_change_clock")},
    "date_max_event_quotes": {day: {"receipt":peak(all_max,"market_change_clock",day), "receipt_and_native_within_5s":peak(all_fresh,"market_change_clock",day)} for day in sorted({route["date"] for route in summary})},
    "first_causal_quotes":sorted(matched,key=lambda x:x["asof_utc"])[:25],
    "routes":summary,
    "feed_receipts":book_rows,
}
target = root / "round121-triangle39-november-and-new-venues.json"
target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"counts":counts,"max_gaps":result["max_gaps"],"first_causal_quotes":result["first_causal_quotes"][:3]},indent=2))
print(target.name, hashlib.sha256(target.read_bytes()).hexdigest())
