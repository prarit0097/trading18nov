"""Check stable native receipts and publish only the verified closed lots."""
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys


def main(folder, target):
    first = (folder / "receipt5984.json").read_bytes()
    assert first == (folder / "repeat5984.json").read_bytes()
    evidence = json.loads(first)
    assert evidence["unmodified_startup_key_error"] == "'BBB_100_2.0'"
    rows = []
    for replay, expected in zip(evidence["replays"], (25, 20), strict=True):
        trades = replay["round_trips"]
        assert len(trades) == replay["completed_round_trips"] == expected
        assert replay["unsettled_levels"] == 20 and D(replay["unsettled_base_eth"]) == D(".0743")
        fills = {f["order_id"]: f for f in replay["fills"]}
        assert len(fills) == 2 * expected + replay["unsettled_levels"]
        gross, fee, net = D(0), D(0), D(0)
        for trade in trades:
            buy, sell = (fills[trade[f"{kind}_id"]] for kind in ("entry", "exit"))
            q = D(buy["size_eth"])
            assert q == D(sell["size_eth"])
            assert buy["side"] == "BUY" and sell["side"] == "SELL"
            assert buy["filled_us"] < sell["filled_us"]
            p, r = (D(f["executed_price"]) for f in (buy, sell))
            assert D(trade["gross_usdt"]) == q * (r - p) > 0
            assert D(trade["fees_usdt"]) == q * (r + p) * D(".001")
            assert D(trade["net_usdt"]) == q * (r - p) - D(trade["fees_usdt"]) < 0
            gross += D(trade["gross_usdt"])
            fee += D(trade["fees_usdt"])
            net += D(trade["net_usdt"])
        assert gross - fee == net == D(replay["net_pnl_usdt"])
        assert D(replay["net_closed_drawdown_usdt"]) == -net
        for f in fills.values():
            proof, receipt = f["fill_evidence"], f["official_aggregate_receipt"]
            assert f["acknowledged_us"] < proof["exchange_us"] <= proof["local_receipt_us"] == f["filled_us"]
            assert D(proof["price"]) == D(receipt["trade_price"])
            assert receipt["first_trade_id"] <= proof["tardis_trade_id"] <= receipt["last_trade_id"]
            assert D(receipt["base_eth"]) >= D(f["size_eth"])
        lag = replay["acknowledgments_assumed_us"] // 1000
        rows.append({"id": 5984, "period": "2026-03-01 00:01–00:06 UTC", "group": "Hummingbot / ETH grid allocator",
                     "market": "Binance ETHUSDT spot", "interval": f"1s + {lag}ms ack",
                     "archive_interval": "1s + event stream", "order_family": "Maker grid",
                     "exit": "Maker TP; 20 lots retained at grid limit",
                     "quote_currency": "USDT", "trades": expected, "unsettled": 20,
                     "gross_wins": expected, "fee_wins": 0, "net_wins": 0,
                     "gross": float(gross), "fees": float(fee), "after_fees": float(net), "net": float(net),
                     "execution": 0, "funding": 0, "gross_dd": 0, "fee_dd": float(-net), "net_dd": float(-net),
                     "net_dd_pct": float(replay["net_closed_drawdown_ratio_of_grid_quote_allocation"]),
                     "realized_gross": float(gross), "realized_after_fees": float(net), "realized_net": float(net),
                     "repairs": "Width column alias only"})
    report = {
        "coverage": [[5984, "Tested · ETH grid lots with compatible width label",
                      "Exact allocator and executor used one compatibility alias and ETH portfolio weight. 25 maker round trips with 250ms acknowledgment, 20 with 1s. Both retained 20 lots at the limit. Official trades corroborate all modeled fill capacity. The timing sensitivity and original SOL deployment remain separate."]],
        "results": rows,
        "full_receipt_sha256": sha256(first).hexdigest(),
        "scope": "One natural source-driven first grid episode. Uses the authored allocation interface with 50% ETH substituted for 50% SOL. Underweight ETH selects the buy-only grid with 150.737266875 USDT allocated. Neither acknowledgment scenario models the same order on the exchange or measures independent win probability.",
        "compatibility": "The pinned setup declares pandas-ta>=0.4.71b. Version 0.4.71b0 produces BBB_100_2.0_2.0. Replaying with the unmodified library fails with KeyError for BBB_100_2.0 and no order runs. Alias only that output column before passing it to the official code, retaining its numeric values. The static-range selection never consumes the width.",
        "execution": "Use the Round 69 full-day Binance quote/print host with Binance minimum order filters and atomic strict-through print capacity. Own counterfactual fills occur at resting maker prices. Acknowledgments at 250ms and 1s are modeled separately, with 10 bp fees each way. No short, borrow or funding applies in this spot buy grid. Closed drawdown is divided by the 150.737266875 USDT grid allocation. Indicative top-bid marks of the open lots do not assume that all base could be sold there.",
        "sources": {
            "pinned_controller": "https://raw.githubusercontent.com/hummingbot/hummingbot/3351adad0a09f6a57a202219d3e52fe794672421/controllers/generic/quantum_grid_allocator.py",
            "pinned_tracked_order": "https://raw.githubusercontent.com/hummingbot/hummingbot/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/models/executors.py",
            "package_pin": "https://raw.githubusercontent.com/hummingbot/hummingbot/3351adad0a09f6a57a202219d3e52fe794672421/setup.py",
            "binance_native_candle_files": {name: "https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1s/"+name for name in evidence["market_input_sha256"]},
            "reused_quote_and_trade_manifest": "nonpine-round69-hummingbot-grid-strike-5978.json",
        },
        "verified_evidence": evidence,
    }
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf8", newline="\n")
    print("Verified both closure ledgers, matched source holds and checked 130 modeled fill records against native prints.")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
