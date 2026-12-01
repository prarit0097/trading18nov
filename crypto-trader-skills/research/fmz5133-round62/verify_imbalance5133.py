"""Independently check source imbalance and threshold decisions, order fills and cash."""

import gzip
import json
import sys
from bisect import bisect_right
from decimal import Decimal as D
from heapq import nlargest, nsmallest
from itertools import accumulate
from pathlib import Path

import orjson
from stage30 import book_rows, byte_atoms
from verify_spot_grid import confirm_prints

from stage_imbalance5133 import ROOT, sha

UNIT = 10**8
SCALE = UNIT**2


def drawdown(points):
    peak = loss = 0
    for value in points:
        peak = max(peak, value)
        loss = max(loss, peak - value)
    return loss


def latest(rows, t):
    index = bisect_right(rows, t, key=lambda row: row[0])
    assert index
    return rows[index - 1]


def confirm_depth(path, boards, requested):
    hits = 0
    targets = iter(sorted(requested))
    now = next(targets)
    levels = [{}, {}]
    prior = None
    revision = 0
    for local, event, initial, side, raw_price, raw_amount in book_rows(
        path, "binance"
    ):
        while now < local:
            bids, asks = [nlargest(20, levels[0]), nsmallest(20, levels[1])]
            expected = [
                [[p, *levels[slot][p]] for p in prices]
                for slot, prices in enumerate((bids, asks))
            ]
            assert boards[now] == [now, revision, *expected], now
            hits += 1
            now = next(targets, None)
            if now is None:
                return hits
        update = local, event, initial
        if initial and update != prior:
            levels = [{}, {}]
        price, amount = byte_atoms(raw_price), byte_atoms(raw_amount)
        book = levels[side]
        if amount == 0:
            book.pop(price, None)
        elif book.get(price, (None,))[0] != amount:
            book[price] = (amount, local)
        prior, revision = update, local
    raise AssertionError("A depth capture was not witnessed")


def order_replay(data, boards, tape):
    orders = {o["id"]: o for o in data["orders"]}
    received = iter(data["fills"])
    next_print = iter(tape)
    poll = next(next_print, None)
    pending = None
    capacity = {}
    visited = set()
    cash, coin = int(data["openingCash"]), data["openingBase"]
    remaining = 0
    matched = []

    def fill(order, price, quantity, at, role, witness):
        nonlocal remaining, pending, cash, coin
        gross = price * quantity
        fee = gross // 1000
        expected = [
            order["id"],
            order["side"],
            at,
            price,
            quantity,
            str(fee),
            role,
            witness,
        ]
        assert expected == next(received)
        matched.append(expected)
        cash -= order["side"] * gross + fee
        coin += order["side"] * quantity
        remaining -= quantity
        if not remaining:
            pending = None
        assert cash >= 0 and coin >= 0

    def update(t):
        nonlocal poll
        while poll is not None and poll[0] <= t:
            local, exchange, trade_id, side, price, volume = poll
            poll = next(next_print, None)
            if trade_id in visited:
                continue
            visited.add(trade_id)
            if (
                pending
                and pending["side"] != side
                and pending["at"] < local
                and (price - pending["px"]) * pending["side"] < 0
            ):
                fill(
                    pending,
                    pending["px"],
                    min(remaining, volume),
                    local,
                    "resting",
                    [exchange, trade_id, price, volume],
                )

    for label, t, oid, *info in data["actions"]:
        update(t)
        order = orders[oid]
        if label == "cancel":
            assert (
                order == pending and info == [remaining] and order["left"] == remaining
            )
            pending = None
            continue
        assert label == "submit" and pending is None and order["at"] == t
        side, price, quantity = (order[k] for k in ("side", "px", "qty"))
        assert (
            abs(order["requested"][0] * UNIT - price) < 0.5
            and abs(order["requested"][1] * UNIT - quantity) < 1000.001
        )
        assert quantity >= 25_000 and quantity % 1000 == 0
        assert order.get("rejection") is None
        assert (
            (price * quantity + (price * quantity) // 1000 <= cash)
            if side == 1
            else (quantity <= coin)
        )
        remaining = quantity
        row = boards[t]
        for p, displayed, revised in row[3 if side == 1 else 2]:
            if remaining == 0 or (p - price) * side > 0:
                break
            key = side, p, revised
            used = capacity.get(key, 0)
            match = min(remaining, displayed - used)
            if match:
                fill(order, p, match, t, "crossing", [row[1], revised, displayed])
                capacity[key] = used + match
        if remaining:
            pending = order
        elif order["left"]:
            raise AssertionError("Native order shows a remainder after a full crossing")
    update(data["end"] - 1)
    assert pending is None and data["terminal"]["active"] == []
    assert (cash, coin) == (int(data["terminal"]["cash"]), data["terminal"]["base"])
    assert next(received, None) is None and matched == data["fills"]
    return matched


def buckets(ladder):
    head = ladder[0][0] // UNIT
    depth = size = 0
    for price, qty, _ in ladder:
        bucket = price // UNIT
        size += qty
        if head != bucket:
            head = bucket
            depth += 1
        if depth == 5:
            break
    return size


def audit_signals(data, boards, tape):
    depth = iter(data["depthRead"])
    formed, triggers = [], []
    streak = 0
    for row in data["signals"]:
        if len(row) == 7:
            triggers.append(row)
            continue
        at, volume_ask, volume_bid, ratio, state = row
        book = boards[at]
        assert next(depth) == [at, book[1]]
        a, b = buckets(book[3]), buckets(book[2])
        ratio_raw = D(max(a, b)) / min(a, b)
        assert D(str(volume_ask)) == D(a // 10_000) / 10**4
        assert D(str(volume_bid)) == D(b // 10_000) / 10**4
        assert abs(D(ratio[:-1]) - 100 * ratio_raw) < D("0.00011")
        side = 1 if a > b else -1
        if ratio_raw > D("2.1"):
            streak = streak + side if streak * side >= 0 else 0
        else:
            streak = 0
        assert streak == state
        if abs(streak) == 2:
            formed.append((at + 10_000_000, side))
            streak = 0
    assert next(depth, None) is None
    assert len(formed) == len(data["cycleStarts"])
    entries = [a for a in data["orders"] if a["at"] in {t for t, _ in formed}]
    assert [(r["at"], r["side"]) for r in entries] == formed
    assert all(r["qty"] == 8_000_000 for r in entries)
    assert len(triggers) == len(data["cycleEnds"])
    for (at, price, basis, amount, shown_profit, displayed_last, _), entry, (
        _,
        side,
    ) in zip(triggers, data["cycleStarts"], formed, strict=False):
        assert price == latest(tape, at)[4] and amount == entry["position"]["amount"]
        assert basis == entry["position"]["price"] and displayed_last == price / UNIT
        lower, upper = (
            entry["position"][key] for key in ("stopLossPrice", "stopProfitPrice")
        )
        expected_profit = (displayed_last - basis) * amount if side == 1 else 0
        assert abs(shown_profit - expected_profit) < 0.00011
        assert (
            (price / UNIT < lower or price / UNIT > upper)
            if side == 1
            else (price / UNIT > lower or price / UNIT < upper)
        )
        for cursor in range(entry["at"] + 1_000_000, at, 1_000_000):
            intermediate = latest(tape, cursor)[4] / UNIT
            assert min(lower, upper) <= intermediate <= max(lower, upper)
    if len(formed) > len(triggers):
        assert len(formed) == len(triggers) + 1
        last = data["cycleStarts"][-1]
        limits = [last["position"][key] for key in ("stopLossPrice", "stopProfitPrice")]
        for cursor in range(last["at"] + 1_000_000, data["end"], 1_000_000):
            assert min(limits) <= latest(tape, cursor)[4] / UNIT <= max(limits)


def closed_result(data, fills, tape):
    closes, costs, cycled = [], [], []
    first = 0
    for opening, closing in zip(data["cycleStarts"], data["cycleEnds"], strict=False):
        entries = fills[first : opening["fill_index"]]
        exits = fills[opening["fill_index"] : closing["fill_index"]]
        assert (
            entries
            and exits
            and {r[1] for r in entries} == {-exits[0][1]}
            and {r[1] for r in exits} == {exits[0][1]}
        )
        assert sum(r[4] for r in entries) == sum(r[4] for r in exits)
        gross = -sum(r[1] * r[3] * r[4] for r in (*entries, *exits))
        fee = sum(int(r[5]) for r in (*entries, *exits))
        closes.append(gross)
        costs.append(fee)
        assert (
            abs(
                (int(closing["cash"]) - int(data["openingCash"])) / SCALE
                - closing["source_value"]
            )
            < 1e-8
        )
        cycled.append(
            {
                "open_us": entries[0][2],
                "close_us": closing["at"],
                "open_side": entries[0][1],
                "gross": gross / SCALE,
                "fees": fee / SCALE,
                "net": (gross - fee) / SCALE,
            }
        )
        first = closing["fill_index"]
    marks = []
    cash, shares = int(data["openingCash"]), data["openingBase"]
    seed = cash + shares * data["seedPrice"]
    pos = 0
    for at, price, cp, inventory in data["marks"]:
        while pos < len(fills) and fills[pos][2] <= at:
            _, side, _, p, q, charge, *_ = fills[pos]
            cash -= p * q * side + int(charge)
            shares += q * side
            pos += 1
        assert (cash, shares) == (int(cp), inventory)
        assert price == latest(tape, at)[4]
        marks.append(cash + price * shares - seed)
    assert pos == len(fills)
    net = [g - f for g, f in zip(closes, costs, strict=True)]
    gross_dd, net_dd = (drawdown(accumulate(values)) for values in (closes, net))
    row = {
        "id": 5133,
        "group": "Authored FMZ depth imbalance / dated spot inventory",
        "market": "Binance BTCUSDT spot",
        "period": "2021-09-01 UTC",
        "interval": "10s depth tests, 1s price checks and template retries",
        "exit": "Source stop or target followed by both executed spot legs",
        "quote_currency": "USDT",
        "trades": len(closes),
        "unsettled": len(data["cycleStarts"]) - len(data["cycleEnds"]),
        "gross_wins": sum(x > 0 for x in closes),
        "fee_wins": sum(x > 0 for x in net),
        "net_wins": sum(x > 0 for x in net),
        "gross": sum(closes) / SCALE,
        "fees": sum(costs) / SCALE,
        "after_fees": sum(net) / SCALE,
        "net": sum(net) / SCALE,
        "execution": 0,
        "funding": 0,
        "gross_dd": gross_dd / SCALE,
        "fee_dd": net_dd / SCALE,
        "net_dd": net_dd / SCALE,
        "net_dd_pct": net_dd / seed,
    }
    return (
        row,
        cycled,
        {
            "marked_pnl": marks[-1] / SCALE,
            "marked_dd": drawdown(marks) / SCALE,
            "terminal_inventory_btc": shares / UNIT,
            "terminal_cash_usdt": cash / SCALE,
            "seed_value_usdt": seed / SCALE,
            "active_order_ids": data["terminal"]["active"],
        },
    )


def main(raw):
    first, repeat = (
        ROOT / f"imbalance5133-{label}.json" for label in ("first", "repeat")
    )
    assert sha(first) == sha(repeat)
    data = json.loads(first.read_bytes())
    job_file = ROOT / "imbalance5133-job.json"
    job = json.loads(job_file.read_bytes())
    assert data["hashes"]["job"] == sha(job_file)
    assert data["hashes"]["worker"] == sha(ROOT / "replay_imbalance5133.cjs")
    tape_file = ROOT / job["market"]["file"]
    assert sha(tape_file) == job["market"]["sha256"]
    rows, tape = orjson.loads(gzip.decompress(tape_file.read_bytes()))
    boards = {r[0]: r for r in rows}
    for filename, proof in job["market"]["raw"].items():
        assert sha(raw / filename) == proof["sha256"]
    audit_signals(data, boards, tape)
    ledger = order_replay(data, boards, tape)
    row, trades, terminal = closed_result(data, ledger, tape)
    print(row, trades, terminal, flush=True)
    confirm_prints(raw, tape)
    targets = {d[0] for d in data["depthRead"]} | {o["at"] for o in data["orders"]}
    checked = confirm_depth(raw / "binance-book.csv.gz", boards, targets)
    assert checked == len(targets) and row["trades"] > 0
    report = {
        "coverage": [
            [
                5133,
                "Tested · original depth imbalance and public FMZ spot library",
                "Published imbalance defaults and an unchanged documented FMZ spot library ran against historical Binance depth and signed trades. Two complete spot inventory cycles and a terminal open inventory difference were independently checked.",
            ]
        ],
        "results": [row],
        "closed_cycles": trades,
        "terminal": terminal,
        "scope": "20 recorded depth levels per side. Publisher left instrument, dated wallet and template settings unspecified. This modeled Binance BTCUSDT wallet started with 20000 USDT and 0.1 BTC and uses direct FMZ spot template settings, 0.01 quote price offset, 1s retries, 10 bp per fill in quote and a minimum 0.00025 BTC. Orders cross recorded visible levels or rest until a causal opposite-side print crosses strictly through the order. Spot sale reduces owned inventory. No leverage or borrowing was modeled. The short-side display computes zero dynamic P&L in the original source. An unclosed last inventory rotation stays open in the marked result.",
        "raw_capture_evidence": {
            "signed_trades_verified": len(tape),
            "depth_selections_verified": checked,
            "order_fills": len(ledger),
            "depth_decisions": len(data["depthRead"]),
        },
        "raw_inputs": job["market"]["raw"],
        "provenance": {k: v for k, v in job.items() if k not in ("source", "market")},
        "proof": {
            "receipt_sha256": sha(first),
            "worker_sha256": data["hashes"]["worker"],
            "verifier_sha256": sha(Path(__file__)),
            "stager_sha256": sha(ROOT / "stage_imbalance5133.py"),
        },
    }
    output = ROOT / "fmz-native-round62-5133-spot-imbalance.json"
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(
        "Verified",
        checked,
        "full depth selections and",
        len(tape),
        "raw trades:",
        sha(output),
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
