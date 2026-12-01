"""Verify each authored order decision, raw witness, fee, and portfolio mark."""

import csv
import gzip
import json
import math
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import accumulate
from pathlib import Path

import orjson

from stage_pair5549 import DAY, ROOT, native_bands, sha

D = Decimal
ZERO = D(0)
EPS = D("1e-7")
PAIR = {"BTC_USDT.swap": "BTC-USDT-SWAP", "ETH_USDT.swap": "ETH-USDT-SWAP"}


def d(x):
    return D(str(x))


def check(actual, expected):
    assert abs(d(actual) - d(expected)) <= EPS, (actual, expected)


def dd(values):
    peak = loss = ZERO
    for x in values:
        peak = max(peak, x)
        loss = max(loss, peak - x)
    return loss


def truncate(x, digits):
    return math.trunc(x * 10**digits + math.copysign(1e-9, x)) / 10**digits


def read_tape(file, kind, symbol):
    with gzip.open(file, "rt", encoding="ascii", newline="") as data:
        for row in csv.DictReader(data):
            assert row["symbol"] == symbol
            at = int(row["local_timestamp"])
            if kind == 0:
                arrays = tuple(
                    [
                        [
                            float(row[f"{side}[{i}].price"]),
                            float(row[f"{side}[{i}].amount"]),
                        ]
                        for i in range(5)
                        if row[f"{side}[{i}].price"]
                    ]
                    for side in ("bids", "asks")
                )
                yield [at, list(arrays)]
            elif kind == 1:
                if (
                    row["bid_price"]
                    and row["ask_price"]
                    and float(row["bid_price"]) <= float(row["ask_price"])
                ):
                    yield [at, float(row["bid_price"]), float(row["ask_price"])]
            elif kind == 2:
                yield [at, int(row["timestamp"]), float(row["price"]), row["id"]]
            elif row["mark_price"]:
                yield [at, float(row["mark_price"])]


def verify_raw_data(raw, job, witnesses):
    """Look up the last applicable received event without using the stager's selection."""
    checks = 0
    bands = native_bands()
    for market in PAIR.values():
        pre = f"{DAY}-okex-swap-{market}"
        files = [
            raw / f"{pre}-book_snapshot_5.csv.gz",
            raw / f"{pre}-quotes.csv.gz",
            ROOT / f"{market}-trades.csv.gz",
            raw / f"{pre}-derivative_ticker.csv.gz",
        ]
        m = job["market"][market]
        for rawfile in files:
            evidence = m["raw"].get(rawfile.name) or job["input_files"][rawfile.name]
            assert sha(rawfile) == evidence["sha256"]
        times = sorted(witnesses[market])
        streams = [read_tape(p, k, market) for k, p in enumerate(files)] + [
            iter(bands[market])
        ]
        for k, stream in enumerate(streams):
            pending = iter(times)
            idx = next(pending)
            previous = None
            for value in stream:
                while value[0] > job["clock"][idx]:
                    assert m["polls"][idx][k] == previous, (market, k, idx)
                    checks += 1
                    idx = next(pending, None)
                    if idx is None:
                        break
                if idx is None:
                    break
                previous = value
            assert idx is None
        native_h = json.loads((ROOT / f"{market}-hourly.json").read_bytes())["data"]
        assert m["hourly"] == sorted([int(bar[0]), float(bar[4])] for bar in native_h)
        assert all(d(bar[5]) * d(m["contract"]) == d(bar[6]) for bar in native_h)
    return checks


def selection(job, case, idx, pair):
    m = job["market"][PAIR[pair]]
    now_ms = job["clock"][idx] // 1000
    closes = [bar for bar in m["hourly"] if bar[0] <= now_ms - 3_600_000]
    if case["forming"]:
        bucket = now_ms // 3_600_000 * 3_600_000
        trade = m["polls"][idx][2]
        assert bucket <= trade[1] // 1000 <= now_ms
        closes.append([bucket, trade[2]])
    return closes[-job["scenario"]["N"] :]


def case_metrics(job, case):
    cfg = job["scenario"]
    seed = d(job["seed_cash"])
    fee = d(job["fee"])
    book = [job["market"][p] for p in PAIR.values()]
    units = [d(m["contract"]) for m in book]
    state = [[ZERO, ZERO, ZERO], [ZERO, ZERO, ZERO]]
    fills = iter(case["fills"])
    cancellations = iter(case["cancellations"])
    reads = iter(case["ratioReads"])
    logs = iter(case["values"])
    orders = defaultdict(list)
    for o in case["orders"]:
        orders[o["i"]].append(o)
    cash, realized, fee_paid = seed, ZERO, ZERO
    gross, closed_fees, full_marks, raw_checks = [], [], [], defaultdict(set)
    last_idx = -1
    order_number = 0

    def marked_account(marks):
        return cash + sum(
            s[0] * (m - s[1]) * unit
            for s, m, unit in zip(state, marks, units, strict=True)
        )

    for idx, (timestamp, after) in enumerate(
        zip(job["clock"], case["snapshots"], strict=True)
    ):
        points = [market["polls"][idx] for market in book]
        marks = [d(point[3][1]) for point in points]
        if last_idx == -1 or timestamp - job["clock"][last_idx] > 600_000_000:
            values = []
            for name, market in PAIR.items():
                bars = selection(job, case, idx, name)
                assert len(bars) == cfg["N"]
                assert next(reads) == [idx, name, bars[0][0], bars[-1]]
                values.append(bars)
                raw_checks[market].add(idx)
            a, b = values
            ratio = sum(
                x[1] / y[1] for x, y in reversed(list(zip(a, b, strict=True)))
            ) / len(a)
            log_idx, value = next(logs)
            assert log_idx == idx
            check(value, marked_account(marks) - seed)
            last_idx = idx
        delta = (points[0][2][2] / points[1][2][2] - ratio) / ratio
        target = -cfg["Trade_Value"] * delta / case["pct"]
        desired = [target, -target]
        actual = [
            float(s[0] * unit) * point[2][2]
            for s, unit, point in zip(state, units, points, strict=True)
        ]
        wanted = [
            (slot, side)
            for side in (-1, 1)
            for slot in range(2)
            if (desired[slot] - actual[slot]) * side > cfg["Trade_Value"]
            and actual[slot] * side < cfg["Max_Value"]
        ]
        # The source groups A sell/B buy, then A buy/B sell.
        wanted.sort(
            key=lambda item: (
                (0 if item[1] == -1 else 1)
                if item[0] == 0
                else (0 if item[1] == 1 else 1),
                item[0],
            )
        )
        placed = []
        for (slot, side), o in zip(wanted, orders[idx], strict=True):
            order_number += 1
            market = book[slot]
            pair = tuple(PAIR)[slot]
            raw_checks[PAIR[pair]].add(idx)
            point, unit = points[slot], units[slot]
            qty, basis, carry_fee = state[slot]
            quote = point[1][2 if side == 1 else 1]
            price = d(truncate(quote * (1 + 0.01 * side), market["price_precision"]))
            volume = d(
                truncate(
                    cfg["Ice_Value"] / (quote * float(unit)), market["amount_precision"]
                )
            )
            assert (o["id"], o["pair"], o["side"], d(o["qty"]), d(o["limit"])) == (
                order_number,
                pair,
                side,
                volume,
                price,
            )
            cap = point[4][2 if side == 1 else 1]
            proposed = qty + side * volume
            margin = (
                abs(proposed) * price * unit
                + abs(state[1 - slot][0]) * marks[1 - slot] * units[1 - slot]
            )
            reason = None
            if volume < d(market["minimum"]):
                reason = "order minimum"
            elif (price - d(cap)) * side > 0:
                reason = "causal venue price cap"
            elif abs(proposed) > abs(
                qty
            ) and margin + volume * price * unit * fee > marked_account(marks):
                reason = "modeled margin"
            assert reason == o.get("reject")
            if reason is not None:
                continue
            remainder = volume
            for level, available in point[0][1][1 if side == 1 else 0]:
                price_level = d(level)
                if not remainder or (price_level - price) * side > 0:
                    break
                matched = min(remainder, d(available))
                if not matched:
                    continue
                close = min(abs(qty), matched) if qty * side < 0 else ZERO
                clip = (price_level - basis) * close * -side * unit
                charged = price_level * matched * unit * fee
                if close:
                    fee_basis = carry_fee * close / abs(qty)
                    closed_fees.append(fee_basis + price_level * close * unit * fee)
                    gross.append(clip)
                    carry_fee -= fee_basis
                next_qty = qty + matched * side
                if next_qty and next_qty * qty <= 0:
                    basis = price_level
                elif qty * side > 0:
                    basis = (abs(qty) * basis + matched * price_level) / abs(next_qty)
                elif not next_qty:
                    basis = ZERO
                carry_fee += price_level * (matched - close) * unit * fee
                fill = next(fills)
                assert (
                    fill["order"],
                    fill["pair"],
                    fill["side"],
                    d(fill["price"]),
                    d(fill["qty"]),
                    d(fill["closed"]),
                ) == (o["id"], pair, side, price_level, matched, close)
                check(fill["fee"], charged)
                check(fill["gross"], clip)
                check(fill["after"], next_qty)
                cash += clip - charged
                fee_paid += charged
                realized += clip
                qty = next_qty
                remainder -= matched
            check(o["remaining"], remainder)
            state[slot] = [qty, basis, carry_fee]
            placed.append((slot, o["id"], remainder))
        for _, order_id, remainder in sorted(placed):
            tick, removed, unfilled = next(cancellations)
            assert (tick, removed, d(unfilled)) == (idx, order_id, remainder)
        now_marked = marked_account(marks)
        for x, y in zip(after[:4], [now_marked, cash, realized, fee_paid], strict=True):
            check(x, y)
        for position, (qty, avg, _) in zip(after[4:], state, strict=True):
            check(position[0], qty)
            check(position[1], avg)
        full_marks.append(now_marked - seed)

    assert all(next(it, None) is None for it in (fills, cancellations, reads, logs))
    net = [g - c for g, c in zip(gross, closed_fees, strict=True)]
    realized_dd = dd(accumulate(net))
    result = {
        "id": 5549,
        "group": f"FMZ paired OKX perpetual / {case['name']}",
        "market": "OKX BTC and ETH USDT perpetual",
        "period": "2024-07-01 00:15–04:15 UTC",
        "interval": "2s decisions and 100 H1 ratio bars",
        "exit": "Weighted-entry position reductions, one leg per fill",
        "quote_currency": "USDT",
        "trades": len(net),
        "unsettled": sum(bool(s[0]) for s in state),
        "gross_wins": sum(x > 0 for x in gross),
        "net_wins": sum(x > 0 for x in net),
        "fee_wins": sum(x > 0 for x in net),
        "gross": float(sum(gross)),
        "fees": float(sum(closed_fees)),
        "after_fees": float(sum(net)),
        "net": float(sum(net)),
        "execution": 0,
        "funding": 0,
        "gross_dd": float(dd(accumulate(gross))),
        "fee_dd": float(realized_dd),
        "net_dd": float(realized_dd),
        "net_dd_pct": float(realized_dd / seed),
        "realized_gross": float(realized),
        "realized_after_fees": float(cash - seed),
        "realized_net": float(cash - seed),
    }
    audit = {
        "case": case["name"],
        "cap_or_margin_rejections": dict(
            Counter(o["reject"] for o in case["orders"] if "reject" in o)
        ),
        "fill_slices": len(case["fills"]),
        "close_slices": len(net),
        "fee_all_fills": float(fee_paid),
        "marked_pnl": float(full_marks[-1]),
        "marked_dd": float(dd(full_marks)),
        "terminal_contracts": [str(s[0]) for s in state],
    }
    return result, audit, raw_checks


def main(raw, output):
    tape = ROOT / "pair5549-input.json.gz"
    first, repeat = (ROOT / f"pair5549-{name}.json" for name in ("first", "repeat"))
    assert sha(first) == sha(repeat)
    job = orjson.loads(gzip.decompress(tape.read_bytes()))
    report = json.loads(first.read_bytes())
    assert report["digest"] == {
        "input": sha(tape),
        "worker": sha(ROOT / "replay_pair5549.cjs"),
    }
    for name, item in job["input_files"].items():
        assert sha(ROOT / name) == item["sha256"]
    results, traces, targets = [], [], defaultdict(set)
    for case in report["cases"]:
        row, audit, needs = case_metrics(job, case)
        results.append(row)
        traces.append(audit)
        for market, indices in needs.items():
            targets[market].update(indices)
        print(row["group"], row["trades"], row["net"], row["net_dd"], audit, flush=True)
    witnesses = verify_raw_data(raw, job, targets)
    assert any(r["trades"] for r in results)
    final = {
        "coverage": [
            [
                5549,
                "Tested · authored OKX paired perpetual lifecycle",
                "Unchanged source and authentic publisher settings ran on historical OKX BTC/ETH trades, depth, venue price limits, marks and H1 inputs. A separately labeled tutorial 0.1% grid sensitivity exercises closed reductions without changing the code.",
            ]
        ],
        "results": results,
        "audits": traces,
        "scope": "One-way position model, 10,000 USDT starting cash, full-notional margin, 5 bp fee per fill, zero added request latency, observed top-five crossing and immediate unmatched cancellation. The observed dated one-decimal lot differs from current metadata, while exchange H1 volume confirms dated contract values. Marked output samples two-second polls. Closed rows count individual position-reduction fill slices, not paired flat-to-flat campaigns. No funding timestamp fell inside the sample.",
        "raw_order_and_indicator_witnesses_checked": witnesses,
        "source": {k: v for k, v in job["source"].items() if k != "code"},
        "adapters": {
            name: {k: v for k, v in market.items() if k not in ("polls", "hourly")}
            for name, market in job["market"].items()
        },
        "input_files": job["input_files"],
        "hashes": {
            "receipt": sha(first),
            **report["digest"],
            **{
                name: sha(ROOT / name)
                for name in (
                    "fetch_pair5549.py",
                    "stage_pair5549.py",
                    "verify_pair5549.py",
                )
            },
        },
    }
    output.write_text(
        json.dumps(final, indent=2, ensure_ascii=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print("Independently verified", witnesses, "raw market observations", flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
