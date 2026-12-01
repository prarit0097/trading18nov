
"""Recompute D-Man #5987 replay accounting and cross-check each archived fill."""
import argparse
from collections import Counter
import csv
from decimal import Decimal as D
from hashlib import file_digest, sha256
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

AGG_SHA = "721c5787abbf9a4f7a09f50e771ae88d1bdec721ec19f980ece3992e978959d1"
METADATA_SHA = "eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1"


def check_archive(path, witnesses):
    with path.open("rb") as file:
        assert file_digest(file, "sha256").hexdigest() == AGG_SHA
    assert path.with_suffix(".zip.CHECKSUM").read_text().split()[0] == AGG_SHA
    needed = dict(witnesses)
    matches = {}
    with ZipFile(path) as zip_file:
        [entry] = zip_file.namelist()
        with zip_file.open(entry) as raw:
            for row in csv.DictReader(TextIOWrapper(raw, encoding="utf8", newline="")):
                start, end = int(row["first_trade_id"]), int(row["last_trade_id"])
                for trade_id, witness in list(needed.items()):
                    if start <= trade_id <= end:
                        assert D(row["price"]) == D(witness["price"])
                        assert D(row["quantity"]) >= D(witness["amount"])
                        assert (row["is_buyer_maker"] == "true") == (witness["side"] == "sell")
                        assert abs(int(row["transact_time"]) * 1000 - witness["exchange_us"]) <= 100_000
                        matches[str(trade_id)] = row
                        del needed[trade_id]
                if not needed:
                    break
    assert not needed
    return matches


def check_window(root, manifest):
    for name, pin in manifest.items():
        with (root / f"{name}.csv").open("rb") as fh:
            assert file_digest(fh, "sha256").hexdigest() == pin["window_sha256"]
    with (root / "book_snapshot_5.csv").open(encoding="utf8", newline="") as fh:
        depth = {int(row["local_timestamp"]): row for row in csv.DictReader(fh)}
    return depth


def main(args):
    raw = args.first.read_bytes()
    assert raw == args.repeat.read_bytes()
    replay = json.loads(raw)
    fast, baseline = replay["results"]
    assert fast["fixed_delay_us"] == 250_000
    assert baseline["fixed_delay_us"] == 1_000_000
    depth = check_window(args.window, replay["market_input"])
    fail = fast["witness"]
    earlier_book = depth[fail["book_receipt_us"]]
    assert fast["scope"] == "insufficient first-level depth"
    assert fail["order_side"] == "SELL" and fail["order_action"] == "CLOSE"
    assert int(earlier_book["timestamp"]) == fail["book_exchange_us"]
    assert D(earlier_book["bids[0].price"]) == D(fail["first_level_price"])
    assert D(earlier_book["bids[0].amount"]) == D(fail["first_level_available_eth"]) < D(fail["order_amount_eth"])

    allocated_trades, allocated_books = Counter(), Counter()
    trade_witnesses, periods = {}, []
    for cycle in baseline["closed"]:
        assert cycle["side"] == "BUY" and cycle["close_type"] == "TAKE_PROFIT"
        quantities, notionals, fees = Counter(), Counter(), D(0)
        for fill in cycle["fills"]:
            action, witness = fill["action"], fill["receipt"]
            size, price = D(fill["amount"]), D(fill["price"])
            assert size > 0 and price > 0
            assert fill["eligible_from_us"] <= fill["filled_us"] == witness["receipt_us"]
            assert witness["exchange_us"] <= witness["receipt_us"] <= cycle["end_s"] * 1_000_000
            if action == "OPEN":
                assert fill["side"] == "BUY" and witness["side"] == "sell"
                assert witness["type"] == "strict_signed_print" and D(witness["price"]) < price
                assert fill["eligible_from_us"] <= witness["exchange_us"]
                trade_id = int(witness["id"])
                trade_witnesses[trade_id] = witness
                allocated_trades[trade_id] += size
                assert allocated_trades[trade_id] <= D(witness["amount"])
                fee = price * size * D("0.0002")
            else:
                assert action == "CLOSE" and fill["side"] == "SELL" and witness["type"] == "event_grid_cross"
                assert 0 <= witness["receipt_us"] - witness["exchange_us"] <= 250_000
                assert witness["receipt_us"] - fill["eligible_from_us"] <= 250_000
                book = depth[witness["receipt_us"]]
                assert int(book["timestamp"]) == witness["exchange_us"]
                assert price == D(book["bids[0].price"])
                allocated_books[witness["receipt_us"]] += size
                assert allocated_books[witness["receipt_us"]] <= D(book["bids[0].amount"])
                fee = price * size * D("0.0005")
            assert fee == D(fill["fee"])
            quantities[action] += size
            notionals[action] += price * size
            fees += fee
        assert quantities["OPEN"] == quantities["CLOSE"] == D(cycle["base_qty"])
        gross = notionals["CLOSE"] - notionals["OPEN"]
        net = gross - fees
        assert gross == D(cycle["gross"]) and fees == D(cycle["fees"]) and net == D(cycle["net"])
        periods.append((gross, fees, net))
    assert len(periods) == 2 and not baseline["unsettled_exposure"]
    official = check_archive(args.agg, trade_witnesses)
    gross, fees, net = (sum(column) for column in zip(*periods, strict=True))

    def drawdown(column):
        peak = equity = worst = D(0)
        for value in column:
            equity += value
            peak = max(peak, equity)
            worst = max(worst, peak - equity)
        return float(worst)

    model_dd = drawdown(p[2] for p in periods)
    row = {
        "id": 5987, "group": "Hummingbot V2 / D-Man ETH ladder", "market": "Binance ETHUSDT perpetual",
        "period": "2026-02-01 23:05 UTC, 45-minute replay", "exit": "Native take profit",
        "interval": "1 s fixed transport", "archive_interval": "Event stream", "order_family": "Maker ladder + market",
        "repairs": "Explicit equivalent values and 2,000 USDT budget", "quote_currency": "USDT",
        "trades": len(periods), "unsettled": 0, "gross_wins": sum(p[0]>0 for p in periods),
        "fee_wins": sum(p[2]>0 for p in periods), "net_wins": sum(p[2]>0 for p in periods),
        "gross": float(gross), "fees": float(fees), "after_fees": float(net), "net": float(net),
        "funding": 0, "execution": 0, "gross_dd": drawdown(p[0] for p in periods), "fee_dd": model_dd,
        "net_dd": model_dd, "net_dd_pct": model_dd/float(baseline["start_usdt"]),
        "realized_gross": float(gross), "realized_after_fees": float(net), "realized_net": float(net),
    }
    report = {
        "coverage": [[5987, "Tested · ETH perpetual D-Man with explicit 2,000 USDT budget",
                      "Pinned controller and DCA executor closed two ETH ladders in the fixed 1-second delay model. "
                      "Three maker prints cross-check with Binance aggregate IDs. At 250 ms the same market exit "
                      "failed the first-level depth model. Raw defaults, production deployment and robustness remain unverified."]],
        "results": [row],
        "scope": "Public market replay with explicit equivalent configuration, isolated 2,000 USDT quote budget, and 5,000 USDT modeled starting capital. Market orders use the first witnessed level only.",
        "limitations": ["One selected high-movement ETH window, from the preexisting Round 76 candidate screen.",
                        "Rung fills require a strict historical trade through the limit with unallocated signed volume.",
                        "The model uses event receipt clocks and a fixed latency. It does not infer real private queue position.",
                        "The venue rules fixture was archived after the replay date. Trading fees are modeled.",
                        "No residual ETH position in the scored run. Sixteen unfilled working orders are reported separately.",
                        "Raw authored defaults and original WLD deployment remain untested."],
        "source_prerequisite": "../nonpine-round76-hummingbot-dman-maker-5987.json",
        "venue_rules_archive_sha256": METADATA_SHA,
        "binance_agg_trades_sha256": AGG_SHA,
        "binance_agg_trades_archive": "https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2026-02-01.zip",
        "binance_agg_trades_matched": official,
        "replay_sha256": sha256(raw).hexdigest(),
        "replay": replay,
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf8", newline="\n")
    print("Verified event capacity, receipts and closed ledger:", gross, fees, net, model_dd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "repeat", "window", "agg", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    main(parser.parse_args())
