"""Recheck the pinned portfolio rebalancer and its immediate-cancel ledger."""

import csv
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import orjson

D = Decimal
FEE = D("0.002")
EPS = D("1e-8")
ZERO = D(0)
START_CASH = D(50000)
START_BASE = D(4)


def d(value):
    return D(str(value))


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def close_enough(value, expected):
    assert abs(d(value) - expected) <= EPS, (value, expected)


def sha_market(root, depth, prints, market):
    tape = root / f"{market['symbol']}-book-latest.json.gz"
    assert sha(tape) == market["sha256"]
    staged = orjson.loads(gzip.decompress(tape.read_bytes()))
    rows = staged["records"]
    assert len(rows) == market["sample_count"]
    for item in market["depth_inputs"]:
        assert sha(depth / item["name"]) == item["sha256"]
    for item in market["print_inputs"]:
        assert sha(prints / item["name"]) == item["sha256"]
    return rows


def verify_last_prints(records, archives, folder):
    """Locate the exact latest public print at each sample with bounded memory."""
    targets = iter(records)
    target = next(targets, None)
    prev = None
    verified = 0
    for archive in archives:
        with gzip.open(folder / archive["name"], "rt", newline="") as stream:
            for row in csv.DictReader(stream):
                timestamp = int(row["timestamp"])
                while target is not None and target[0] < timestamp:
                    assert prev == (target[2], d(target[3]), target[4])
                    verified += 1
                    target = next(targets, None)
                if target is None:
                    return verified
                if prev is not None:
                    assert timestamp >= prev[0]
                prev = (timestamp, D(row["price"]), int(row["id"]))
    assert target is None
    return verified


def verify_depth(records, archives, folder):
    """Independently match the full recorded bid and ask ladders at each poll."""
    polls = iter(records)
    poll = next(polls, None)
    book_time = None
    verified = 0
    sides = {key: {} for key in ("b", "a")}
    for archive in archives:
        with (
            ZipFile(folder / archive["name"]) as payload,
            payload.open(payload.namelist()[0]) as stream,
        ):
            for line in stream:
                event = orjson.loads(line)
                time = event["ts"]
                while poll is not None and poll[0] < time:
                    assert poll[1] == book_time
                    for key, witness, reverse in zip(
                        ("b", "a"), poll[5:], (True, False), strict=True
                    ):
                        ladder = sorted(sides[key].items(), reverse=reverse)
                        assert ladder == [tuple(level) for level in witness], (
                            poll[0],
                            key,
                        )
                    verified += 1
                    poll = next(polls, None)
                if poll is None:
                    return verified
                data = event["data"]
                if event["type"] == "snapshot":
                    sides = {key: {} for key in ("b", "a")}
                for key, levels in sides.items():
                    for price, size in data[key]:
                        price, size = float(price), float(size)
                        if size == 0:
                            levels.pop(price, None)
                        else:
                            levels[price] = size
                book_time = time
    assert poll is None
    return verified


def rejected(mode, price, nearest, qty, limit, side, cash, stock):
    if mode == "tick-respecting requests" and abs(price - nearest) > 1e-7:
        return "off observed price lattice"
    if qty <= 0 or qty * limit < 5:
        return "modeled minimum notional"
    if side == 1 and qty * limit * (1 + FEE) > cash + EPS:
        return "insufficient available modeled balance"
    if side == -1 and qty > stock + D("1e-10"):
        return "insufficient available modeled balance"
    return None


def closes_fifo(lots, amt, unit, fee):
    gross, fees = ZERO, fee
    while amt > D("1e-12"):
        balance, entry, entry_fee, is_seed = lots.popleft()
        matched = min(balance, amt)
        prorated = entry_fee * matched / balance
        gross += (unit - entry) * matched
        fees += prorated
        amt -= matched
        if balance > matched:
            lots.appendleft((balance - matched, entry, entry_fee - prorated, is_seed))
    return gross, fees


def verify_run(run, rows):
    mode = run["mode"]
    tick, step = run["tick"], run["baseStep"]
    cash, stock = START_CASH, START_BASE
    internal_cash, internal_stock = float(cash), float(stock)
    intro = d(math.floor(rows[0][3] * 1000) / 1000)
    seed_equity = cash + stock * intro
    lots = deque([(stock, intro, ZERO, True)])
    all_fees = ZERO
    closed, net_marks, gross_marks = [], [], []
    partial, genuine = 0, 0
    reasons = defaultdict(int)
    receipts = defaultdict(list)
    for fill in run["filled"]:
        receipts[fill["order"]].append(fill)
    for index, (row, order, reported) in enumerate(
        zip(rows, run["admissions"], run["reported"], strict=True), 1
    ):
        time, arrival, last_seen, last, _, bids, asks = row
        assert (
            0 <= time - arrival < 2000 and 0 <= time - last_seen and reported[0] == time
        )
        price = math.floor(last * 1000) / 1000
        equity = internal_stock * price + internal_cash
        side = -1 if internal_stock * price / equity > 0.418 else 1
        limit = price + 0.01 * side
        wanted = abs(equity * 0.418 - internal_stock * price) / limit
        assert (
            order["id"] == index
            and order["time"] == time
            and order["bookTime"] == arrival
            and order["side"] == side
        )
        close_enough(order["askedQty"], d(wanted))
        close_enough(order["askedPrice"], d(limit))
        qty = D(math.floor(wanted / step + 1e-8)) * d(step)
        nearest = round(limit / tick) * tick
        sent = d(
            nearest
            if mode == "tick-respecting requests"
            else math.floor(limit / tick + 1e-8) * tick
        )
        close_enough(order["qty"], qty)
        close_enough(order["price"], sent)
        reason = rejected(mode, limit, nearest, qty, sent, side, cash, stock)
        assert order.get("rejected") == reason
        fills = receipts[order["id"]]
        amount, value, cost = ZERO, ZERO, ZERO
        if reason:
            reasons[reason] += 1
            assert not fills and order["status"] == 0
        else:
            expected = []
            remaining = qty
            for observed_price, observed_qty in asks if side == 1 else bids:
                level = d(observed_price)
                if (level - sent) * side > EPS or remaining < D("1e-12"):
                    break
                volume = min(remaining, d(observed_qty))
                expected.append((level, volume))
                remaining -= volume
            for actual, (level, volume) in zip(fills, expected, strict=True):
                assert actual["time"] == time and d(actual["level"]) == level
                close_enough(actual["matched"], volume)
                close_enough(actual["fee"], level * volume * FEE)
                amount += volume
                value += volume * level
            cost = value * FEE
            cash -= side * value + cost
            stock += side * amount
            all_fees += cost
            assert cash >= -EPS and stock >= -EPS
            assert order["status"] == (1 if remaining < D("1e-12") else 2)
            if order["status"] == 1:
                internal_stock += side * float(amount)
                internal_cash -= side * float(amount) * order["price"]
            elif amount:
                partial += 1
            if amount:
                genuine += 1
                if side == 1:
                    lots.append((amount, value / amount, cost, False))
                else:
                    closed.append(closes_fifo(lots, amount, value / amount, cost))
        close_enough(order["filled"], amount)
        close_enough(order["gross"], value)
        close_enough(order["fees"], cost)
        close_enough(reported[2], d(internal_stock))
        close_enough(reported[3], d(internal_cash))
        close_enough(
            reported[1], d(internal_stock) * d(price) + d(internal_cash) - seed_equity
        )
        live = cash + stock * d(price) - seed_equity
        net_marks.append(live)
        gross_marks.append(live + all_fees)
    close_enough(run["cash"], cash)
    close_enough(run["inventory"], stock)
    close_enough(run["storedInventory"], d(internal_stock))
    close_enough(run["storedCash"], d(internal_cash))
    gross = sum((a for a, _ in closed), ZERO)
    fees = sum((b for _, b in closed), ZERO)
    gross_dd = drawdown(running(a for a, _ in closed))
    net_dd = drawdown(running(a - b for a, b in closed))
    result = {
        "id": 1313,
        "group": f"FMZ 0.418 spot allocation / {mode}",
        "period": "2025-04-29 04:00 to 2025-05-02 23:58 UTC",
        "market": f"Bybit {run['symbol']} spot",
        "currency": "USDT",
        "exit": "Closed FIFO allocation reductions, including canceled partial reductions",
        "interval": "1m latest public trade and full causal limit book",
        "trades": len(closed),
        "unsettled": sum(not lot[3] for lot in lots),
        "gross": float(gross),
        "fees": float(fees),
        "after_fees": float(gross - fees),
        "net": float(gross - fees),
        "execution": 0.0,
        "funding": 0.0,
        "gross_wins": sum(a > 0 for a, b in closed),
        "fee_wins": sum(a > b for a, b in closed),
        "net_wins": sum(a > b for a, b in closed),
        "gross_dd": float(gross_dd),
        "fee_dd": float(net_dd),
        "net_dd": float(net_dd),
        "net_dd_pct": float(net_dd / seed_equity),
    }
    effects = {
        "symbol": run["symbol"],
        "mode": mode,
        "orders": len(rows),
        "orders_with_fills": genuine,
        "fill_slices": len(run["filled"]),
        "partial_canceled_orders_with_unrecorded_inventory_in_source": partial,
        "rejections": dict(reasons),
        "marked_gross": str(gross_marks[-1]),
        "marked_after_fees": str(net_marks[-1]),
        "marked_after_fee_drawdown": str(drawdown(net_marks)),
        "all_fees_usdt": str(all_fees),
        "actual_quote_usdt": str(cash),
        "actual_base": str(stock),
        "source_quote_usdt": str(internal_cash),
        "source_base": str(internal_stock),
        "source_logged_profit_usdt": str(run["reported"][-1][1]),
        "price_increment_on_tape": tick,
    }
    return result, effects


def running(changes):
    total = ZERO
    for change in changes:
        total += change
        yield total


def drawdown(marks):
    peak = result = ZERO
    for mark in marks:
        peak = max(peak, mark)
        result = max(result, peak - mark)
    return result


def main(root, depth, prints, output):
    first = root / "replay-1313-first.json"
    assert first.read_bytes() == (root / "replay-1313-repeat.json").read_bytes()
    receipt = json.loads(first.read_bytes())
    assert receipt["fee_per_side"] == 0.002 and receipt["minimum_notional"] == 5
    assert receipt["initial"] == {"cash": 50000, "stock": 4}
    doc = root / "1313.md"
    assert sha(doc) == receipt["document_sha256"]
    source = (
        doc.read_text(encoding="utf8")
        .split("``` javascript\n", 1)[1]
        .split("\n```", 1)[0]
    )
    assert hashlib.sha256(source.encode()).hexdigest() == receipt["source_sha256"]
    assert sha(root / "replay_r58_fmz_1313.cjs") == receipt["worker_sha256"]
    assert sha(root / "author-1313-args.json") == receipt["publisher_parameters_sha256"]
    assert receipt["args"] == {
        "UseAccount": True,
        "InitMoney": 10000,
        "InitStock": 5,
        "StockRatio": 0.418,
        "InvestInterval": 1,
        "ErrorInterval": 300,
        "SlidePrice": 0.01,
    }
    results, cases = [], []
    for market in receipt["market_inputs"]:
        rows = sha_market(root, depth, prints, market)
        assert verify_last_prints(rows, market["print_inputs"], prints) == len(rows)
        market["independently_verified_depth_polls"] = verify_depth(
            rows, market["depth_inputs"], depth
        )
        assert market["independently_verified_depth_polls"] == len(rows)
        for run in receipt["runs"]:
            if run["symbol"] == market["symbol"]:
                row, case = verify_run(run, rows)
                results.append(row)
                cases.append(case)
    assert len(results) == len(receipt["runs"]) and any(
        r["trades"] > 0 for r in results
    )
    report = {
        "coverage": [
            [
                1313,
                "Tested · recorded 41.8% spot rebalancing and cancel paths",
                "Unchanged source and numeric publisher defaults ran on raw BTC and ETH spot depth and prints. A separate order and wallet replay verified tick-sensitive admissions, immediate cancellation, all fills and realized results. Adapter rounding assumptions are explicit.",
            ]
        ],
        "results": results,
        "cases": cases,
        "markets": receipt["market_inputs"],
        "proof": {
            key: receipt[key]
            for key in (
                "document_sha256",
                "source_sha256",
                "worker_sha256",
                "publisher_parameters_sha256",
            )
        },
        "scope": "Publisher left date, instrument and starting wallet unspecified. Alternative archived Bybit spot scopes use seeded inventory and cash, actual latest trade and admission books, exchange-model 5 USDT minimum and 0.20% quote fees. The zero-latency host lets source cancellation remove every unmatched remainder immediately. One model requires published requests to align to the observed price lattice. The tick-floor adapter is a sensitivity for instruments whose observed tick exceeds the source slide. FIFO initially values seeded inventory at first source-marked price. Marked P&L separately reprices all held inventory. The strategy logging balances omit canceled partial fills and exchange fees.",
        "source": {
            "publisher": "https://www.fmz.com/strategy/10744",
            "order_codes": "https://www.fmz.com/syntax-guide/var/order_state",
            "order_fields": "https://www.fmz.com/syntax-guide/struct/order",
        },
    }
    report["proof"].update(
        {
            "receipt_sha256": sha(first),
            "stager_sha256": sha(root / "stage_r58_fmz_1313.py"),
            "verifier_sha256": sha(Path(__file__)),
        }
    )
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    for row, scenario in zip(results, cases, strict=True):
        print(
            row["market"],
            scenario["mode"],
            row["trades"],
            row["net"],
            scenario["marked_after_fees"],
            scenario["partial_canceled_orders_with_unrecorded_inventory_in_source"],
        )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
