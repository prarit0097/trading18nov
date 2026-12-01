"""Verify the original source replay's order, fill, available wallet and FIFO facts."""

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict, deque
from decimal import Decimal
from hashlib import file_digest, sha256
from itertools import accumulate
from pathlib import Path

import orjson

ATOM = 100_000_000
SCALE = ATOM * ATOM
SEED = 50_000 * SCALE


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def drawdown(samples):
    high = loss = 0
    for value in samples:
        high = max(high, value)
        loss = max(loss, high - value)
    return loss


def read_native(root, report):
    first = root / "spot-grid-first.json"
    assert digest(first) == digest(root / "spot-grid-repeat.json")
    receipt = json.loads(first.read_bytes())
    for name, key in (
        ("spot-grid-job.json", "job_sha256"),
        ("replay_spot_grid.cjs", "worker_sha256"),
    ):
        assert digest(root / name) == receipt[key]
    for sid, item in report["source"].items():
        doc = root / f"{sid}.md"
        body = doc.read_bytes().decode().split("``` javascript\n")[1].split("\n```")[0]
        assert body == item["source"]
        assert (digest(doc), sha256(body.encode()).hexdigest()) == (
            item["document_sha256"],
            item["source_sha256"],
        )
    return receipt, digest(first)


def confirm_prints(raw, signed):
    """Match the independently decoded raw trade tape in its archived order."""
    with gzip.open(raw / "binance-trades.csv.gz", "rt", newline="") as raw_rows:
        archive = csv.DictReader(raw_rows)
        for observed in signed:
            r = next(archive)
            assert [
                int(r["local_timestamp"]),
                int(r["timestamp"]),
                r["id"],
                1 if r["side"] == "buy" else -1,
                int(Decimal(r["price"]) * ATOM),
                int(Decimal(r["amount"]) * ATOM),
            ] == observed
        assert next(archive, None) is None


def confirm_crossings(raw, outputs):
    """Check every consumed crossing level against the original L2 rows."""
    checks = defaultdict(list)
    for run in outputs.values():
        sides = {order["id"]: order["side"] for order in run["orders"]}
        for fill in run["fills"]:
            if fill["type"] == "crossing":
                key = (b"ask" if sides[fill["order"]] == 1 else b"bid", fill["p"])
                checks[fill["time"]].append((key, *fill["witness"]))
    if not checks:
        return 0
    wanted = {key for targets in checks.values() for key, *_ in targets}
    epochs = iter(sorted(checks))
    next_time = next(epochs)
    levels = {}
    last = 0
    prev_snapshot = None
    verified = 0
    with gzip.open(raw / "binance-book.csv.gz", "rb") as stream:
        next(stream)
        for row in stream:
            _, _, exchange, arrived, reset, side, price, size = row.rstrip().split(b",")
            time = int(arrived)
            while next_time < time:
                for key, snapshot, revision, shown in checks[next_time]:
                    assert snapshot == last and levels[key] == (shown, revision)
                    verified += 1
                next_time = next(epochs, None)
                if next_time is None:
                    return verified
            if reset == b"true" and (exchange, arrived) != prev_snapshot:
                levels.clear()
                prev_snapshot = exchange, arrived
            last = time
            if side not in (b"bid", b"ask"):
                raise AssertionError(side)
            unsigned = price.split(b".")
            base_price = int(unsigned[0]) * ATOM + (
                int(unsigned[1].ljust(8, b"0")) if len(unsigned) > 1 else 0
            )
            key = side, base_price
            if key in wanted:
                size = int(Decimal(size.decode()) * ATOM)
                if size == 0:
                    levels.pop(key, None)
                elif levels.get(key, (None,))[0] != size:
                    levels[key] = size, time
    raise AssertionError("Unwitnessed crossing records at end of archive")


def verify_ledger(run, boards, signed):
    orders = {item["id"]: item for item in run["orders"]}
    time = run["start"]
    quote = {row[0]: row for row in boards}
    accepted = {}
    thresholds = {}
    used = defaultdict(int)
    witnessed = iter(run["fills"])
    fills = []
    signed = iter(signed)
    upcoming = next(signed, None)
    seen = set()
    cash, stock = SEED, ATOM

    def apply(order, px, qty, when, kind, proof):
        received = next(witnessed)
        assert received == {
            "order": order["id"],
            "p": px,
            "q": qty,
            "time": when,
            "type": kind,
            "witness": proof,
        }
        value = px * qty
        fee = value // 1000
        nonlocal cash, stock
        cash -= order["side"] * value + fee
        stock += order["side"] * qty
        left = thresholds[order["id"]] - qty
        assert left >= 0 and cash >= 0 and stock >= 0
        thresholds[order["id"]] = left
        if left == 0:
            accepted.pop(order["id"], None)
        fills.append((when, order["side"], px, qty, fee))

    def advance(when):
        nonlocal upcoming, time
        assert when >= time
        time = when
        while upcoming and upcoming[0] <= when:
            event = upcoming
            upcoming = next(signed, None)
            observed, exchange, trade_id, sign, px, qty = event
            if trade_id in seen:
                continue
            seen.add(trade_id)
            eligible = [
                o
                for o in accepted.values()
                if o["side"] != sign
                and o["time"] < observed
                and (px < o["p"] if sign == -1 else px > o["p"])
            ]
            for order in sorted(eligible, key=lambda o: (sign * o["p"], o["id"])):
                consumed = min(thresholds[order["id"]], qty)
                if not consumed:
                    break
                apply(
                    order,
                    order["p"],
                    consumed,
                    observed,
                    "resting",
                    [trade_id, exchange, px, event[5]],
                )
                qty -= consumed

    def available():
        reserved = sum(
            o["p"] * thresholds[i] + (o["p"] * thresholds[i]) // 1000
            for i, o in accepted.items()
            if o["side"] == 1
        )
        held = sum(thresholds[i] for i, o in accepted.items() if o["side"] == -1)
        return cash - reserved, stock - held

    for action, timestamp, i, *rem in run["actions"]:
        advance(timestamp)
        if action == "cancel":
            order = accepted.pop(i, None)
            assert rem == [thresholds[i] if order else 0]
            continue
        assert action == "send"
        order = orders[i]
        side, price, qty = (order[k] for k in ("side", "p", "q"))
        assert order["time"] == timestamp
        assert abs(order["limitRequested"] * ATOM - price) < 10
        assert 0 <= order["quantityRequested"] * ATOM - qty + 1e-6 < 1001
        thresholds[i] = qty
        free_cash, free_stock = available()
        notional = price * qty
        rejects = None
        if price <= 0 or notional < 10 * SCALE:
            rejects = "minimum"
        elif (side == 1 and notional + notional // 1000 > free_cash) or (
            side == -1 and qty > free_stock
        ):
            rejects = "balance"
        elif any(
            o["side"] != side and (price - o["p"]) * side >= 0
            for o in accepted.values()
        ):
            rejects = "self-cross"
        assert rejects == order.get("reject")
        if rejects:
            continue
        _, revision, bid, ask = quote[timestamp]
        for level, visible, changed in ask if side == 1 else bid:
            if (level - price) * side > 0 or not thresholds[i]:
                break
            key = side, level, changed
            units = min(thresholds[i], visible - used[key])
            assert units >= 0
            if units:
                apply(
                    order,
                    level,
                    units,
                    timestamp,
                    "crossing",
                    [revision, changed, visible],
                )
                used[key] += units
        if thresholds[i]:
            accepted[i] = order
    advance(run["end"] - 1)
    assert next(witnessed, None) is None
    assert all(o["left"] == thresholds[i] for i, o in orders.items())
    assert list(accepted) == run["terminalIds"]
    assert (cash, stock) == (int(run["cash"]), run["stock"])
    assert available() == (cash - int(run["frozenCash"]), stock - run["frozenStock"])
    return fills


def metrics(sid, run, trades, seed_price):
    closed_gross, closed_fees = [], []
    coins = deque([(ATOM, seed_price, Decimal(0), True)])
    all_fees = 0
    for _, side, price, qty, fee in trades:
        all_fees += fee
        if side == 1:
            coins.append((qty, price, Decimal(fee), False))
            continue
        gross = 0
        paid = Decimal(fee)
        while qty:
            remainder, entry, entry_fee, seed = coins.popleft()
            matched = min(remainder, qty)
            proportional = entry_fee * matched / remainder
            gross += (price - entry) * matched
            paid += proportional
            qty -= matched
            if remainder > matched:
                coins.appendleft(
                    (remainder - matched, entry, entry_fee - proportional, seed)
                )
        closed_gross.append(gross)
        closed_fees.append(paid)
    gross = Decimal(sum(closed_gross))
    fees = sum(closed_fees, Decimal(0))
    net_series = [g - f for g, f in zip(closed_gross, closed_fees, strict=True)]
    realized_dd = drawdown(accumulate(net_series))
    cumulative = 0
    verified_cash, verified_stock = SEED, ATOM
    marked = []
    fill_idx = 0
    for time, price, cash, balance in run["marks"]:
        while fill_idx < len(trades) and trades[fill_idx][0] <= time:
            _, sign, fill_price, qty, charge = trades[fill_idx]
            verified_cash -= sign * fill_price * qty + charge
            verified_stock += sign * qty
            cumulative += charge
            fill_idx += 1
        assert (int(cash), balance) == (verified_cash, verified_stock)
        net_mark = int(cash) + price * balance - SEED - seed_price * ATOM
        marked.append(net_mark)
    assert cumulative == all_fees
    assert sum(o[0] for o in coins) == run["stock"]
    result = {
        "id": sid,
        "group": "Authored FMZ spot / dated Binance L2 and trades",
        "period": "2021-09-01 00:00 to 2021-09-02 00:00 UTC",
        "market": "Binance BTCUSDT spot",
        "interval": "60s strategy polling, dated L2/prints"
        if sid == 4620
        else "1s strategy polling, dated L2/prints",
        "exit": "FIFO sale-fill slices at matched market events",
        "quote_currency": "USDT",
        "trades": len(net_series),
        "unsettled": sum(not o[3] for o in coins),
        "gross_wins": sum(g > 0 for g in closed_gross),
        "fee_wins": sum(n > 0 for n in net_series),
        "net_wins": sum(n > 0 for n in net_series),
        "gross": float(gross / SCALE),
        "fees": float(fees / SCALE),
        "net": float((gross - fees) / SCALE),
        "after_fees": float((gross - fees) / SCALE),
        "funding": 0,
        "execution": 0,
        "gross_dd": float(drawdown(accumulate(closed_gross)) / SCALE),
        "fee_dd": float(realized_dd / SCALE),
        "net_dd": float(realized_dd / SCALE),
        "net_dd_pct": float(realized_dd / (SEED + seed_price * ATOM)),
    }
    audit = {
        "id": sid,
        "requests": len(run["orders"]),
        "rejected": dict(Counter(o["reject"] for o in run["orders"] if "reject" in o)),
        "cancellations": sum(a[0] == "cancel" for a in run["actions"]),
        "fill_slices": len(trades),
        "fee_all_fills": all_fees / SCALE,
        "marked_net": marked[-1] / SCALE,
        "marked_net_dd": drawdown(marked) / SCALE,
        "terminal_base": run["stock"] / ATOM,
        "terminal_quote": int(run["cash"]) / SCALE,
        "terminal_resting_orders": len(run["terminalIds"]),
        "buy_fill_slices": sum(x[1] == 1 for x in trades),
        "sell_fill_slices": sum(x[1] == -1 for x in trades),
        "orders_with_any_fill": len({f["order"] for f in run["fills"]}),
    }
    return result, audit


def main(root, raw, output):
    job = json.loads((root / "spot-grid-job.json").read_bytes())
    receipt, receipt_hash = read_native(root, job)
    market = job["market"]
    for path, meta in market["raw"].items():
        assert digest(raw / path) == meta["sha256"]
    assert digest(root / market["file"]) == market["sha256"]
    boards, prints = orjson.loads(gzip.decompress((root / market["file"]).read_bytes()))
    assert (
        len(boards) == market["polls_available"]
        and len(prints) == market["signed_prints"]
    )
    confirm_prints(raw, prints)
    raw_crossings = confirm_crossings(raw, receipt["outputs"])
    assert raw_crossings == sum(
        f["type"] == "crossing"
        for run in receipt["outputs"].values()
        for f in run["fills"]
    )
    rows, audits = [], []
    for sid, run in receipt["outputs"].items():
        trades = verify_ledger(run, boards, prints)
        row, audit = metrics(int(sid), run, trades, boards[0][2][0][0])
        rows.append(row)
        audits.append(audit)
        print(row, audit, flush=True)
    results = [row for row in rows if row["trades"]]
    coverage = [
        [
            row["id"],
            "Tested · authored Binance spot order lifecycle"
            if row["trades"]
            else "Pending · exact Binance replay without completed allocations",
            "Published defaults replayed against recorded Binance BTCUSDT L2 and all signed trades. Crossing and strict-through resting fills, cancellations, ledger reserves and modeled fees validated."
            if row["trades"]
            else "Unchanged source ran on public Binance depth and trades; no completed allocation was measured in this window.",
        ]
        for row in rows
    ]
    proof = {
        k: {f: v for f, v in item.items() if f != "source"}
        for k, item in job["source"].items()
    }
    report = {
        "coverage": coverage,
        "results": results,
        "all_run_audits": audits,
        "market": market,
        "publisher": proof,
        "independently_verified_raw_crossings": raw_crossings,
        "scope": "One complete dated BTCUSDT spot search window, publisher-selected parameters with first eligible book start, scenario seed 50,000 USDT and one BTC, modeled 10 bp quote fee per fill. FIFO closes include sales of initial value-at-first-bid inventory. Active residual buys remain unsettled and mark separately. Resting orders fill only from signed prints strictly through the submitted level with one shared print budget. Crossing fills use visible L2 capacity. Host models no request transmission latency and excludes self-crosses. This alternate USDT venue scenario does not recreate the source author's historical CNY platform or proprietary simulation.",
        "proof": {
            "receipt_sha256": receipt_hash,
            "worker_sha256": receipt["worker_sha256"],
            "stager_sha256": digest(root / "stage_spot_grid.py"),
            "verifier_sha256": digest(Path(__file__)),
        },
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
