import hashlib
import json
from pathlib import Path
from sys import argv

root = Path(argv[2]) if len(argv) > 2 else Path(__file__).parent
old = Path(argv[1])
receipts = json.loads((root / "capture-receipts.json").read_bytes())

def capture(name):
    rec = receipts[name]
    raw = (root / (name + ".body")).read_bytes()
    assert rec["status"] == 200 and rec["bytes"] == len(raw)
    assert rec["sha256"] == hashlib.sha256(raw).hexdigest()
    return rec, raw.decode("utf-8")

hist_change, change_text = capture("CHANGELOG-2021")
hist_rest, rest_text = capture("rest-api-2021")
hist_errors, errors_text = capture("errors-2021")
current_change, current_text = capture("spot-changelog")
assert "Quote Order Qty Market orders have been enabled on all symbols." in change_text.split("## 2019-11-22")[1].split("## 2019-11-13")[0]
assert "The exact timing that `quoteOrderQty` MARKET orders will be enabled is TBD" in change_text.split("## 2019-11-13")[1].split("\n## ")[0]
assert "`MARKET` | `quantity` or `quoteOrderQty`" in rest_text
assert "will not break `LOT_SIZE` filter rules" in rest_text
assert "orders using the parameter `quoteOrderQty` are not enabled on the symbol" in errors_text
breakpoint = current_text.split("### 2023-07-11")[1].split("### 2023-06-06")[0]
assert "Fixed multiple bugs with orders" in breakpoint and "maxQty" in breakpoint
windows = []
for name in ["api3-all", "api3-symbol"]:
    rec, text = capture(name)
    assert json.loads(text) == []
    windows.append({"url": rec["url"], "status": rec["status"], "sha256": rec["sha256"], "records": 0})
history = []
old_bytes = old.read_bytes()
for a in json.loads(old_bytes)["archives"]:
    market = a["markets"]["DARUSDT"]
    assert market["status"] == "TRADING" and market["quote_order_qty_market_allowed"]
    history.append({"capture": a["capture"], "url": a["url"], "sha256": a["sha256"], "DARUSDT": market})
assert [entry["capture"] for entry in history] == ["20211121030201", "20220102134838"]
result = {
    "strategy_id": 1384,
    "results": [],
    "coverage": [1384, "Pending · Binance opening-day symbol rule unverified",
                 "Binance's pre-listing docs confirm quote-sized market orders can be disabled per symbol. The first DARUSDT-specific archive with the setting enabled is November 21. The November 4 launch setting, executable fills and costs remain unverified."],
    "listing": {
        "url": "https://www.binance.com/en/support/announcement/detail/28c68286fe9340cd97740774b4e13af9",
        "published_date": "2021-10-28",
        "scheduled_open_utc": "2021-11-04T08:00:00Z",
        "pairs": ["DARBTC", "DARBNB", "DARBUSD", "DARUSDT"],
        "zone": "Innovation Zone",
        "quote_order_qty_rule_found": False,
        "inspection": "Issuer announcement inspected as rendered page. A separate command-line request returned 202 with an empty body."
    },
    "binance_spot_historical_docs": [
        {"date": "2019-11-13", "fact": "The issuer documented the per-symbol quoteOrderQtyMarketAllowed field and quoteOrderQty parameter. Activation timing was pending.", "anchor": "2019-11-13", "input": hist_change},
        {"date": "2019-11-22", "fact": "The issuer documented activation on all then-listed symbols and BUY spend / SELL receive semantics.", "anchor": "2019-11-22", "input": hist_change},
        {"date": receipts["rest-api-commit"]["commit_date"], "fact": "The REST revision before the listing documents quote-sized MARKET acceptance syntax, liquidity-dependent base quantity and compliance with LOT_SIZE.", "anchor": "new-order-trade", "input": hist_rest},
        {"date": receipts["errors-commit"]["commit_date"], "fact": "The errors revision before the listing documents that MARKET using quoteOrderQty can be disabled at the symbol level.", "anchor": "messages-for--1010-error_msg_received--2010-new_order_rejected-and--2011-cancel_rejected", "input": hist_errors},
        {"date": "2023-07-11", "fact": "The issuer published fixes to extreme-market partial, zero or negative results and to enforcing MARKET_LOT_SIZE.maxQty for reverse MARKET orders. Effect was scheduled approximately a week after release.", "anchor": "2023-07-11", "input": current_change},
    ],
    "additional_cdx": windows,
    "prior_pair_capture_report_sha256": hashlib.sha256(old_bytes).hexdigest(),
    "prior_pair_captures": history,
    "qualification_boundary": "The historical interface supported quote-sized MARKET requests at listing time. The venue's DARUSDT-specific support flag and opening filters are unverified for November 4. The earliest retained pair evidence is November 21. A quote budget or public print alone cannot establish account-specific acceptance, executed quantity or fees."
}
(root / "round119-dar1384-market-client-boundary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
