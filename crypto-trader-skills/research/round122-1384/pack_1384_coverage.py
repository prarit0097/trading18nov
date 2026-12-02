"""Join the checked opening and response-path evidence for workbook intake."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path


here = Path(__file__).resolve().parent
primary_name = "round122-santos1384-native-boundary.json"
addendum_name = "round122-1384-opening-addendum.json"
primary_bytes = (here / primary_name).read_bytes()
addendum_bytes = (here / addendum_name).read_bytes()
primary = json.loads(primary_bytes)
addendum = json.loads(addendum_bytes)
assert primary["strategy_id"] == addendum["strategy_id"] == 1384
assert addendum["primary_report_sha256"] == sha256(primary_bytes).hexdigest()
bound = primary["source_execution_bound"]
inventory = Decimal(bound["base_inventory_upper_bound"])
flow = addendum["sell_control_flow"]
quantity = Decimal(flow["nonthrowing_null_return"]["sample"][0]["base_qty"])
assert inventory < quantity and flow["nonthrowing_null_return"]["code_returned"]
assert flow["throwing_response"]["modeled_sell_request_count"] == 36
report = {
    "strategy_id": 1384,
    "results": [],
    "coverage": [[1384, "Pending · alternate listing replay cannot cover the sell size",
                  f"In the SANTOS modeled opening from the first captured quote, the observed budgets could acquire at most {inventory:.3f} tokens before fees, below its {quantity} token sale. A nonthrowing sell return does not check a fill. SANTOS and OP have missing initial book intervals, and the original DAR execution remains unverified."]],
    "receipts": {primary_name: sha256(primary_bytes).hexdigest(), addendum_name: sha256(addendum_bytes).hexdigest()},
}
(here / "round122-1384-coverage.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
)
