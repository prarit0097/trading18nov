from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT=Path(__file__).resolve().parent
name="fmz-native-round68-245-deribit-testnet-valuation"
primary=(ROOT/(name+".json")).read_bytes()
report=json.loads(primary,parse_float=Decimal)
companion=json.loads((ROOT/(name+"-workbook.json")).read_bytes())
assert companion["source_report"]["sha256"]==sha256(primary).hexdigest()
assert report["coverage"]==companion["coverage"]
assert companion["coverage"][0][0]==245 and companion["coverage"][0][1].startswith("Pending")
assert not report["results"] and not companion["results"]

def fetch(url):
    response=requests.get(url,timeout=16)
    if response.status_code != 400:
        response.raise_for_status()
    return response.json(parse_float=Decimal)

q=F("0.1")
option=report["option_leg_at_expiry_if_size_unchanged"]
screen=report["observed_author_snapshot"]["option_position"]
assert F(option["shown_cost_basis_BTC"])==q*F(screen["average_price"])
initial_mark=q*F(screen["mark_price"])
assert F(option["shown_mark_value_BTC"])==initial_mark
assert F(option["shown_snapshot_unrealized_pnl_BTC"])==F(screen["total_profit_loss"])
settle=F("34140.87")
expected=q*(settle-F(12000))/settle
assert abs(F(option["before_fee_option_intrinsic_delivery_BTC"])-expected)<F(1,10**23)
assert abs(F(option["before_fee_pnl_vs_cost_BTC"])-(expected-q*F("0.8155")))<F(1,10**23)
assert abs(F(option["mark_to_expiry_change_BTC"])-(expected-initial_mark))<F(1,10**23)
assert option["actual_terminal_quantity"] is None and option["after_fee_PnL"] is None
delta_from_option=F(screen["delta"])-initial_mark
assert delta_from_option==F("0.02023103")
assert F(report["snapshot_delta_reconciliation"]["unexplained_residual_account_delta_BTC"])==F("-.0008")-delta_from_option
assert sha256((ROOT/"245.md").read_bytes()).hexdigest()==report["prior_exact_source"]["raw_sha256"]

historical=report["historical_testnet_data"]
order_context=historical["candidate_clock_records"]
refs=[*report["matching_expiry_benchmarks"],*report["options_and_perpetual_instrument_metadata"],
      *(historical[name] for name in ("perpetual_chart","perpetual_funding","option_chart","option_historical_mark_endpoint","exact_option_all_testnet_prints","exact_option_all_production_prints")),
      *(row["public_trade_probe"] for log in order_context for row in log["clock_candidates"])]
with ThreadPoolExecutor(max_workers=6) as pool:
    fresh=list(pool.map(fetch,(r["url"] for r in refs)))
for record, body in zip(refs,fresh,strict=True):
    o=body.get("result")
    if "date" in record:
        observed=[i for i in o["data"] if i["date"]==record["date"]]
        assert len(observed)==1 and F(observed[0]["delivery_price"])==F(record["delivery_price"])
    if "instrument_id" in record:
        assert o["instrument_id"]==record["instrument_id"] and o["contract_size"]==F(record["contract_size"])
    if "one_minute_rows" in record:
        assert len(o["ticks"])==record["one_minute_rows"]
        for log in order_context:
            for row in log["clock_candidates"]:
                tick=int(datetime.fromisoformat(row["utc_minute"]).timestamp()*1000)
                p=o["ticks"].index(tick)
                assert all(F(o[field][p])==F(value) for field,value in row["testnet_chart_context"].items())
    if "hourly_records" in record:
        assert len(o)==record["hourly_records"]
        assert min(i["interest_1h"] for i in o)==Decimal(record["min_rate"])
        assert max(i["interest_1h"] for i in o)==Decimal(record["max_rate"])
    if "returned_trade_count" in record or "returned_trades" in record:
        assert len(o["trades"])==record.get("returned_trade_count",record.get("returned_trades"))
    if "error" in record:
        assert body["error"]["data"]["reason"]==record["error"]
    if "status" in record:
        assert o["status"]==record["status"]
print("Refetched 22 public archive paths, including duplicate Testnet/mainnet delivery pages, exact option instruments, known missing Testnet option marks and all eight candidate timestamp trade windows.")
print("Independently matched official one-minute context, hourly funding boundaries and rational option valuation and delta contribution.")
print("Original FMZ source SHA checks and evidence-only workbook disposition passed.")
