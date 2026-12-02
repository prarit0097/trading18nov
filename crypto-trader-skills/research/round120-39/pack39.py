from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys


D = Decimal
root = Path(sys.argv[1])
scan_path = root / "screen39-r81.json"
scan = json.loads(scan_path.read_bytes())
routes = scan["routes"]
counts = scan["counts"]
assert counts["route_days"] == len(routes) == 42
assert {r["day"] for r in routes} == {"2021-06-01", "2021-12-01"}
assert len(scan["feed_manifest"]) == 28
assert scan["threshold_strict_btc_per_eth"] == 0.0007

def witnessed_gap(event):
    a, b, c = event["lanes"]
    if event["direction"] == "direct sell":
        return D(str(a["bid"])) - D(str(b["ask"])) / D(str(c["bid"]))
    assert event["direction"] == "direct buy"
    return D(str(b["bid"])) / D(str(c["ask"])) - D(str(a["ask"]))

def check_report_clock(route, clock):
    both = route[clock]["both"]
    for witness in both:
        for key in ("max_gap", "max_both_clocks_recent_gap"):
            event = witness[key]
            if event is not None:
                assert abs(witnessed_gap(event) - D(str(event["gap_btc_per_eth"]))) < D("1e-16")
    return both

events = [(route, witness) for route in routes for witness in check_report_clock(route, "market_change_clock")]
fixed = [witness for route in routes for witness in check_report_clock(route, "utc_500ms")]
assert counts["raw_all_event_threshold_polls"] == sum(w["raw_trigger_polls"] for _, w in events) == 0
assert counts["raw_500ms_threshold_polls"] == sum(w["raw_trigger_polls"] for w in fixed) == 0
assert counts["event_threshold_polls_causal_5s"] == sum(w["trigger_polls_exchange_causal_and_5s_last_update"] for _, w in events) == 0
strongest_route, high = max(events, key=lambda pair: witnessed_gap(pair[1]["max_gap"]))
fresh_route, fresh = max((pair for pair in events if pair[1]["max_both_clocks_recent_gap"] is not None),
                        key=lambda pair: witnessed_gap(pair[1]["max_both_clocks_recent_gap"]))
raw_peak = witnessed_gap(high["max_gap"])
fresh_peak = witnessed_gap(fresh["max_both_clocks_recent_gap"])
assert fresh_peak <= raw_peak < D("0.0007")

def receipt(event, route):
    return {"day": route["day"], "route": route["route"], "at_utc": event["asof_utc"],
            "side": event["direction"], "gap": str(witnessed_gap(event)),
            "age_us": event["oldest_latest_update_age_us"], "market_clock_causal": event["all_exchange_clock_le_cut"]}

payload = {
    "id": 39,
    "results": [],
    "coverage": [[39, "Pending · 42 venue routes below the source entry threshold",
                  f"June and December 2021 screens covered 42 full route-days and {counts['usable_event_polls']:,} usable receipt-time events. The largest raw gap was {raw_peak:.8f} BTC per ETH and none passed 0.0007. The configured routes are alternate deployments. Original accounts and completed legs remain unverified."]],
    "scope": scan["scope"],
    "settings": {"threshold_btc_per_eth": "0.0007", "hedge_amount_eth": "0.1", "fixed_clock_seconds": "0.5"},
    "counts": counts,
    "largest_raw": receipt(high["max_gap"], strongest_route),
    "largest_two_clock_recent": receipt(fresh["max_both_clocks_recent_gap"], fresh_route),
    "routes": [{"day": r["day"], "route": r["route"], "fixed_usable": r["utc_500ms"]["valid"],
                "event_usable": r["market_change_clock"]["valid"],
                "event_threshold_counts": [v["raw_trigger_polls"] for v in r["market_change_clock"]["both"]]}
               for r in routes],
    "feed_receipts": scan["feed_manifest"],
    "scan_sha256": hashlib.sha256(scan_path.read_bytes()).hexdigest(),
    "protocol_sha256": hashlib.sha256((root / "protocol.md").read_bytes()).hexdigest(),
    "source_document_sha256": hashlib.sha256((root / "39.md").read_bytes()).hexdigest(),
    "source": "https://www.fmz.com/strategy/144257",
}
target = root / "round120-triangle39-wide-stress.json"
target.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+"\n", encoding="utf-8", newline="\n")
print(hashlib.sha256(target.read_bytes()).hexdigest())
print(payload["counts"], payload["largest_raw"], payload["largest_two_clock_recent"])
