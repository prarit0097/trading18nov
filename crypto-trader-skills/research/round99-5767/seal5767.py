"""Seal two separately reproducible KuCoin cohort outputs for workbook intake."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def main(folder, output):
    trade = (folder / "trade-clock-screen.json").read_bytes()
    quotes = (folder / "quote-replay.json").read_bytes()
    screen, replay = json.loads(trade), json.loads(quotes)
    assert replay["trade_screen_sha256"] == sha(trade)
    assert screen["source_sha256"] == replay["source_sha256"]
    assert len(screen["cases"]) == 10
    selected = [c for c in screen["cases"] if any(c[x]["closing"] is not None for x in ("main", "zero_threshold"))]
    assert len(selected) == 7
    assert {c["date"] for c in selected} == {c["date"] for c in replay["cases"]}
    stops = Counter()
    for case in replay["cases"]:
        assert len(case["runs"]) == 4
        for r in case["runs"]:
            stops[r["stop"]] += 1
            assert len(r["orders"]) == len(r["modeled_fills"]) + 1
            order = r["orders"][-1]
            quote = order["quote"]
            assert int(quote["timestamp"]) <= int(quote["local_timestamp"]) < order["arrival_us"]
            age = order["arrival_us"] - int(quote["local_timestamp"])
            if r["stop"] == "stale_order_book":
                assert age > 5_000_000 and len(r["modeled_fills"]) == 1
                assert order["side"] == "sell" and Decimal(quote["bid_price"]) < Decimal(order["limit"])
            else:
                assert r["stop"] == "unverified_resting_or_partial_limit"
                px = Decimal(quote["ask_price"] if order["side"] == "buy" else quote["bid_price"])
                limit = Decimal(order["limit"])
                assert px > limit if order["side"] == "buy" else px < limit
                assert age <= 5_000_000 and not r["modeled_fills"]
    assert stops == {"stale_order_book": 12, "unverified_resting_or_partial_limit": 16}
    report = {
        "strategy_id": 5767,
        "coverage": [[5767, "Pending · paired KuCoin predicates found, immediate fills unsupported",
                      "Ten fixed delivery-month dates were screened on checksum-verified KuCoin trades. Seven reached apparent entry and exit predicates. Exact source on archived order books stopped at the first leg in 16 scenarios and after one modeled leg in 12. Quarterly quotes also fell below the relevant limit. No fully closed spread or attributable 2020 operator configuration."]],
        "results": [],
        "primary_sources": {"strategy": "https://www.fmz.com/strategy/207009",
                            "archive": "https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/trades/",
                            "quotes": "https://docs.tardis.dev/historical-data-details/kucoin-futures",
                            "fees": "https://www.kucoin.com/support/26686077277721"},
        "diagnostic_summary": {"fixed_dates": len(screen["cases"]), "runs": sum(stops.values()), "run_boundaries": stops,
                               "paired_closed": 0},
        "component_sha256": {"trade_clock_screen": sha(trade), "quote_replay": sha(quotes)},
        "trade_clock_screen": screen, "quote_replay": replay,
    }
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.folder, args.output)
