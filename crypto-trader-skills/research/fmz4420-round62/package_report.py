from hashlib import file_digest
from pathlib import Path
import json

def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()

oct_file = Path("oct01-detail.json")
nov_file = Path("nov01-detail.json")
nov_repeat = Path("nov01-repeat.json")
assert digest(nov_file) == digest(nov_repeat)
october = json.loads(oct_file.read_text(encoding="utf-8"))
november = json.loads(nov_file.read_text(encoding="utf-8"))
assert october["source"] == november["source"] and october["parameters"] == november["parameters"]
assert not october["results"]
assert november["results"][0]["trades"] == 2
assert november["per_symbol"]["BTCUSDT"]["trades"] == 0 and november["per_symbol"]["ETHUSDT"]["trades"] == 2

report = {
    "coverage": [[4420, "Tested - published Binance BTC/ETH grid source in chronological market replays",
        "The unchanged public script replayed two separate calendar days with historical book, print, mark and funding data. "
        "ETH closed two naturally settled simulated cohorts on Nov 1. BTC exercised entry and adds but never closed on either day. "
        "The original private robot account was not accessed and no actual orders or transfers occurred."]],
    "results": november["results"],
    "source": november["source"],
    "primary_references": november["primary_references"],
    "parameters": november["parameters"],
    "assumptions": november["assumptions"],
    "author_scope": november["author_scope"],
    "archive_date_selection": "First two free monthly sample dates following the pinned 2022-09-14 archive revision, followed in timestamp order. "
                              "Each date starts flat with a fresh 500 USDT simulated wallet. Positions are never carried across the missing October segment.",
    "verification": {
        "raw": "Independent Python reader matched the latest available signed prints, quotes, five-level books and marks to each fill. "
               "Raw hashes, funding charges, book walking, fee arithmetic, closed cohorts, cash and marked drawdowns independently audited.",
        "repeat_november_sha256": digest(nov_file),
        "october_detail_sha256": digest(oct_file),
        "pinned_source_sha256": november["source"]["pinned_document_sha256"]
    },
    "periods": {
        "2022-10-01": {key: october[key] for key in ("market_inputs", "baseline", "per_symbol", "fee_sensitivity")},
        "2022-11-01": {key: november[key] for key in ("market_inputs", "baseline", "per_symbol", "fee_sensitivity")}
    },
    "native_fault_controls": november["collateral_and_rejection_controls"],
    "findings": [
        "Published OpType=0 and IsAuto=false bypass trend indicators. The unchanged defaults primarily exercise unconditional long entry, averaging down and trailing profit exits.",
        "Order rejections remain materially relevant. The original sets its order-price reference even when a local order returns null. "
        "A Binance string-balance account does not trigger the automatic USDT 600 threshold even when numeric balance is 650. "
        "The counterfactual numeric host tries the transfer and increments its transfer ledger on null, then requests both closes and logs a flat account even though the two local rejects leave both positions open.",
        "Oct 1 produced initial BTC/ETH buys plus three adds, with no realized cohorts. Nov 1 closed two ETH positions and left BTC and reopened ETH exposure at end of window. "
        "The two-trade win rate is a descriptive sample statistic. It cannot quantify expected profitability."
    ]
}
out = Path("fmz-native-round62-4420-binance-perpetual.json")
out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(out.name, digest(out))
