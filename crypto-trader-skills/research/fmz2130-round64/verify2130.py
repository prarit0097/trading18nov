"""Independently reconcile the #2130 venue receipts and workbook performance rows."""

import argparse
import gzip
import json
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

COIN = 100_000_000
Q = 1000 * 100 * COIN


def checked(path, tape_path):
    raw = path.read_bytes()
    report = json.loads(raw)
    compressed = tape_path.read_bytes()
    tape = json.loads(gzip.decompress(compressed))
    assert sha256(compressed).hexdigest() == report["tape_sha256"]
    assert report["tape_provenance"] == tape["provenance"]
    assert report["poll_range_us"] == [tape["begin"], tape["end"]]
    assert report["quote_scale"] == Q
    return report, raw, tape


def audit(data, tape, ms, scope):
    config = data["wallet"]
    markets = tape["venues"]
    fee_model = config["fees_per_mille"]
    stock, cash = config["stock_each"], config["cash_per_venue"]
    cashes, balances, fees = [cash, cash], [stock, stock], [0, 0]
    usage = Counter()
    groups = defaultdict(list)
    pending = defaultdict(int)
    by_venue_id = [{r[3]: r for r in v["trades"]} for v in markets]
    quotes_ts = [[r[0] for r in m["quotes"]] for m in markets]
    level_times = [
        [[r[0] for r in m[ch]] for ch in ("depth", "quotes")] for m in markets
    ]
    closed = []
    now = scope["terminal"]["at_us"]
    assert data["poll_range_us"][0] < now < data["poll_range_us"][1]
    assert (
        scope["terminal"]["reason"] == "AttributeError"
        and "Status" in scope["terminal"]["detail"]
    )
    assert len(scope["events"]) % 2 == 0
    assert (
        scope["operations"].get("LogProfit", 0)
        == scope["operations"].get("deal transactioned", 0)
        == 0
    )
    assert (
        scope["events"][-2]["rejection"]
        == scope["events"][-1]["rejection"]
        == "min_notional"
    )

    for expected_id, order in enumerate(scope["events"], 1):
        assert order["id"] == expected_id
        venue, side = order["venue"], order["side"]
        limit, qty, submitted = (
            order["limit_cents"],
            order["quantity_atoms"],
            order["at_us"],
        )
        entry_weight = sum(x[1] for x in order["fills"])
        assert entry_weight <= qty
        assert qty % config["amount_step_atoms"] == 0
        groups[order["group"]].append(order)
        if order["rejection"]:
            assert (
                order["rejection"] == "min_notional"
                and qty * limit * 1000 < config["min_order_notional_scaled"]
            )
            assert not order["fills"] and order["status"] is None
        else:
            assert (order["status"] == 1) == (entry_weight == qty)
            assert qty * limit * 1000 >= config["min_order_notional_scaled"]
        seen = submitted
        for when, amount, p, fee, how, proof in order["fills"]:
            assert seen <= when <= now and amount > 0 and side * (p - limit) <= 0
            seen = when
            if how == "visible_book":
                book_id = tuple(proof[:3])
                latest = []
                for j, name in enumerate(("depth", "quotes")):
                    k = bisect_right(level_times[venue][j], submitted) - 1
                    assert k >= 0
                    latest.append(markets[venue][name][k])
                row = max(latest, key=lambda rec: rec[0])
                assert tuple(row[:3]) == book_id
                index = proof[3]
                assert index >= 3 and index % 4 == (3 if side == 1 else 1)
                assert (
                    row[index] == p
                    and row[0] <= submitted == when
                    and submitted - row[1] <= 2_000_000
                )
                key = (venue, "book", book_id, side, p)
                assert usage[key] == proof[4]
                usage[key] += amount
                assert usage[key] <= row[index + 1]
            else:
                assert how == "through_print"
                row = by_venue_id[venue][proof[3]]
                assert (
                    row == proof
                    and when == row[0]
                    and row[1] > submitted
                    and p == limit
                )
                assert (
                    (row[4] == 0 and row[5] < limit)
                    if side == 1
                    else (row[4] == 1 and row[5] > limit)
                )
                key = (venue, "trade", row[3])
                usage[key] += amount
                assert usage[key] <= row[6]
            assert fee == amount * p * fee_model[venue]
            fees[venue] += fee
            gross_change = -side * amount * p * 1000
            cashes[venue] += gross_change - fee
            balances[venue] += side * amount

    net_mark = 0
    equity = 0
    for v, (c, b, fee) in enumerate(zip(cashes, balances, fees, strict=True)):
        assert scope["end_balances"][v] == {
            "cash_scaled": c,
            "stock_atoms": b,
            "fees_scaled": fee,
        }
        q = markets[v]["quotes"][bisect_right(quotes_ts[v], now) - 1]
        start = markets[v]["quotes"][bisect_right(quotes_ts[v], tape["begin"]) - 1]
        equity += cash + stock * (start[3] + start[5]) * 500
        net_mark += c - cash + (b - stock) * (q[3] + q[5]) * 500
    assert [net_mark + sum(fees), net_mark] == scope["marked_gross_and_net_scaled"]

    for group, legs in sorted(groups.items()):
        assert len(legs) == 2 and {x["side"] for x in legs} == {-1, 1}
        if (
            all(x["status"] == 1 for x in legs)
            and legs[0]["quantity_atoms"] == legs[1]["quantity_atoms"]
        ):
            gross = sum(
                -o["side"] * sum(f[1] * f[2] * 1000 for f in o["fills"]) for o in legs
            )
            fee = sum(f[3] for o in legs for f in o["fills"])
            closed.append(
                {
                    "cycle": group,
                    "quantity_atoms": legs[0]["quantity_atoms"],
                    "gross_scaled": gross,
                    "fees_scaled": fee,
                    "net_scaled": gross - fee,
                    "terminal_us": max(o["fills"][-1][0] for o in legs),
                }
            )
        else:
            for order in legs:
                pending[group] += order["side"] * sum(x[1] for x in order["fills"])
    inventory_delta = sum(balances) - 2 * stock
    assert sum(pending.values()) == inventory_delta
    terminal = datetime.fromtimestamp(now / 1_000_000, tz=UTC).isoformat(
        timespec="milliseconds"
    )
    return {
        "latency_ms": int(ms),
        "terminal_utc": terminal,
        "closed": closed,
        "open_unmatched_cycles": sum(bool(x) for x in pending.values()),
        "inventory_delta_atoms": inventory_delta,
        "initial_equity_scaled": equity,
        "wallet_fees_scaled": sum(fees),
        "terminal_marked_pnl_scaled": net_mark,
        "terminal_marked_drawdown_scaled": scope["marked_dd_scaled"][1],
        "source_log_profit": scope["operations"].get("LogProfit", 0),
        "cost_scaled": Q,
        "modeled_fills": sum(len(x["fills"]) for x in scope["events"]),
        "attempted_orders": len(scope["events"]),
        "rejected_orders": sum(o["rejection"] is not None for o in scope["events"]),
    }


def dd(points, equity):
    growth = top = worst = 0
    ratio = Decimal(0)
    for point in points:
        growth += point
        top = max(top, growth)
        worst = max(worst, top - growth)
        ratio = max(ratio, Decimal(top - growth) / Decimal(equity + top))
    return worst / Q, float(ratio)


def to_row(case):
    ledger = case["closed"]
    assert ledger and all(x["gross_scaled"] > 0 and x["net_scaled"] < 0 for x in ledger)
    n = len(ledger)
    gross = sum(x["gross_scaled"] for x in ledger)
    fee = sum(x["fees_scaled"] for x in ledger)
    net = gross - fee
    before_dd, _ = dd(
        (x["gross_scaled"] for x in ledger), case["initial_equity_scaled"]
    )
    after_dd, frac = dd(
        (x["net_scaled"] for x in ledger), case["initial_equity_scaled"]
    )
    return {
        "id": 2130,
        "group": "FMZ native spot hedge / "
        + ("primary" if case["latency_ms"] == 50 else "latency sensitivity"),
        "market": "Binance + Huobi BTCUSDT",
        "currency": "USDT",
        "period": "2022-12-01 before source abort",
        "exit": "Equal filled buy and sell on separate venues",
        "trades": n,
        "unsettled": case["open_unmatched_cycles"],
        "gross_wins": n,
        "fee_wins": 0,
        "net_wins": 0,
        "gross": gross / Q,
        "fees": fee / Q,
        "after_fees": net / Q,
        "execution": 0,
        "net": net / Q,
        "gross_dd": before_dd,
        "fee_dd": after_dd,
        "net_dd": after_dd,
        "net_dd_pct": frac,
        "interval": f"{case['latency_ms']} ms per host call",
        "archive_interval": "Raw order book and signed prints",
        "order_family": "Two-venue spot hedge",
    }


def main():
    parser = argparse.ArgumentParser()
    for name in ("btc_receipt", "btc_market", "eth_receipt", "eth_market", "output"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    assets = []
    for receipt, market in (
        (a.btc_receipt, a.btc_market),
        (a.eth_receipt, a.eth_market),
    ):
        data, raw, tape = checked(receipt, market)
        scopes = [audit(data, tape, ms, scope) for ms, scope in data["results"].items()]
        assets.append(
            {
                "market": data["market"],
                "receipt": receipt.name,
                "receipt_sha256": sha256(raw).hexdigest(),
                "fees_per_mille": data["wallet"]["fees_per_mille"],
                "scope": scopes,
            }
        )
    btc, eth = assets
    assert [len(x["closed"]) for x in btc["scope"]] == [12, 20, 6]
    assert all(
        x["attempted_orders"] == 2 and x["rejected_orders"] == 2 and not x["closed"]
        for x in eth["scope"]
    )
    report = {
        "coverage": [
            [
                2130,
                "Tested · BTC hedge fills before source abort",
                (
                    "Unchanged Python on synchronized Binance and Huobi depth and signed prints. The 50 ms BTC scenario settled "
                    "12 equal-size cross-venue pairs before rejecting a dust order. Source used the cancellation branch for filled orders. "
                    "All 12 lost after fees. The ETH diagnostic stopped on its first rejected amount and produced no performance row."
                ),
            ]
        ],
        "results": [to_row(x) for x in btc["scope"]],
        "assets": assets,
        "references": {
            "source": "https://www.fmz.com/strategy/53512",
            "contemporaneous_fmz_order_status": "https://www.fmz.com/bbs-topic/672",
            "binance_btc_fee_promotion": "https://www.binance.com/en/support/announcement/detail/10435147c55d4a40b64fcbf43cb46329",
            "binance_2022_report": "https://public.bnbstatic.com/static/content/End-of-Year-Report-2022.pdf",
            "binance_historical_minimum": "https://www.binance.com/en-AE/support/announcement/detail/c4706c73b805423a8d36be948e297603",
        },
        "boundaries": [
            "Both source bodies use the default 200 ms loop. Latency is added to each simulated get, submit, status and cancel call.",
            (
                "The source's fixed fee estimate in its entry condition is unchanged. BTC applies the dated Binance 0 bp promotion. "
                "Other modeled rates are 10 bp Binance ETH and 20 bp Huobi on both pairs. Fees settle in USDT in the fixture."
            ),
            (
                "The exchange fixture uses a 10 USDT minimum and common lot increments of 0.00001 BTC and 0.0001 ETH. "
                "All BTC runs hit amounts smaller than one common increment. ETH stops at 0.0059 ETH, below the venue-minimum model."
            ),
            (
                "Closed pairs are equal-size fills across venues. Unmatched inventory remains in marked P&L. Maker fills require opposite "
                "aggressor prints trading strictly through the resting limit. Taker fills never exceed archived displayed quantity. "
                "A market timestamp plus local capture timestamp governs visibility."
            ),
            (
                "The nominal hour begins December 1, 2022 at 00:15 UTC. The original code halts before completing the hour. "
                "Latencies reuse the same window. These rows describe the observed pre-abort portion."
            ),
        ],
    }
    a.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(
        "Verified all fills, cash, source aborts and three closed-position result rows."
    )


if __name__ == "__main__":
    main()
