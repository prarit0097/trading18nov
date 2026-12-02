import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

root = Path(sys.argv[1])
names = ["round123-39-high-volatility-spot.json", "absolute-range/round123-39-absolute-range-spot.json"]
inputs = [(name,(root/name).read_bytes()) for name in names]
reports = [(name,hashlib.sha256(data).hexdigest(),json.loads(data)) for name,data in inputs]
assert [report[2]["counts"]["route_days"] for report in reports] == [45,10]
routes = [r for _,_,report in reports for r in report["routes"]]
assert len({(x["date"],str(x["route"])) for x in routes}) == len(routes) == 55
counts = {key:sum(report["counts"][key] for _,_,report in reports) for key in reports[0][2]["counts"]}
assert counts["raw_500ms_threshold_polls"] == counts["raw_all_event_threshold_polls"] == counts["event_threshold_polls_causal_5s"] == 0
bytes_downloaded = sum(report["new_download_bytes"] for _,_,report in reports)
assert bytes_downloaded == 199_303_656 < 230_000_000
max_by_date = {day: peak for _,_,report in reports for day,peak in report["date_max_event_quotes"].items()}
best = max((r["receipt_and_native_within_5s"] for r in max_by_date.values()), key=lambda w:Decimal(w["gap_decimal"]))
report = {
    "id":39,
    "coverage":[[39,"Pending · 55 volatile historical route-days below the entry threshold",
         "The scan checked 92,951,933 quote-event times and 9,503,712 fixed-cadence polls on May 1 and August 1, 2021 and April 1, 2022. The highest gap was 0.0004109174 BTC per ETH. None passed the source's strict 0.0007 gate. No simulated three-leg cycle qualified."]],
    "results":[],
    "source":"https://www.fmz.com/strategy/144257",
    "counts":counts,
    "compressed_quote_bytes":bytes_downloaded,
    "conditions":{"threshold_strict_btc_per_eth":"0.0007","hedge_amount_eth":"0.1","shared_spot_bc":True},
    "peak_causal_quote":best,
    "per_date_event_extrema":max_by_date,
    "child_reports":[{"name":name,"sha256":digest,"date_selection":sub["date_selection"]} for name,digest,sub in reports],
}
print(json.dumps(report,indent=2))
