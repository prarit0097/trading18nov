"""Independently replay source decisions, BitMEX FIFO and inverse Bybit fill accounting."""

import csv
import gzip
import hashlib
import json
import math
import pathlib
import sys
from collections import deque
from decimal import Decimal

FEE = Decimal("0.00075")
US = 1_000_000


def decimal(x):
    return Decimal(str(x))


def match(x, y, tolerance=1e-12):
    assert math.isclose(float(x), float(y), abs_tol=tolerance, rel_tol=0), (x, y)


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as raw:
        return json.load(raw)


def sha(path):
    with path.open("rb") as raw:
        return hashlib.file_digest(raw, "sha256").hexdigest()


def validate_book(path, targets):
    if not targets:
        return {}
    match_rows = {}
    both = {"bid": {}, "ask": {}}
    first = None
    last = None
    items = iter(sorted(targets))
    stop = next(items)
    with gzip.open(path, "rt", encoding="utf-8", newline="") as raw:
        for lineno, line in enumerate(csv.DictReader(raw), 1):
            exchange = int(line["timestamp"])
            local = int(line["local_timestamp"])
            now = max(exchange, local)
            while now > stop:
                assert first and last and both["bid"] and both["ask"]
                match_rows[stop] = [last, first[0]] + [
                    [
                        [p, *both[side][p]]
                        for p in sorted(both[side], reverse=side == "bid")[:5]
                    ]
                    for side in ("bid", "ask")
                ]
                stop = next(items, None)
                if stop is None:
                    return match_rows
            identity = (now, exchange)
            if line["is_snapshot"] == "true" and first != identity:
                both = {"bid": {}, "ask": {}}
                first = identity
            pairs = both[line["side"]]
            price = float(line["price"])
            size = int(line["amount"])
            if size:
                pairs[price] = [size, lineno, now, exchange]
            else:
                pairs.pop(price, None)
            last = now
    raise AssertionError("book archive ended before verified fills")


def audit(path, input_path):
    receipt = load(path)
    tape = load(input_path)
    seen = receipt["summary"]
    start = tape["start"]
    end = tape["end"]
    cadence = tape["step"]
    assert (
        end > start
        and cadence == 600_000
        and seen["controls"] == {"margin": 3, "contract": "swap", "delay": 100}
    )
    assert not any(start < t <= end for t in tape["funding_timestamps"])
    rows = tape["steps"]
    native = tape["liquidation_messages"]
    polls = receipt["polls"]
    order_iter = iter(receipt["fills"])
    books = validate_book(
        path.parent.parent / f"{tape['day']}-bybit-incremental_book_L2.csv.gz",
        {o["time"] for o in receipt["fills"]},
    )
    hist = {b[0]: b for b in tape["history"][-seen["preload"] :]}
    last = None
    basis = Decimal(0)
    entry_fee = Decimal(0)
    wallet = Decimal(1)
    signed = 0
    now = start
    maximum_signed = 0
    book_used = {}
    full = []
    read_cursor = 0
    pending = deque()
    reads = []
    max_queue = 0
    high = 0
    low = 0
    mark_dd = Decimal(0)
    peak = wallet
    total_fills = 0
    fee_hist = []
    funding_times = tape["funding_timestamps"]
    missing_bbo_or_mismatch = 0

    def mark(price):
        nonlocal peak, mark_dd
        pnl = (
            Decimal(0)
            if signed == 0
            else (1 if signed > 0 else -1) * (basis - Decimal(abs(signed)) / price)
        )
        equity = wallet + pnl
        peak = max(peak, equity)
        mark_dd = max(mark_dd, peak - equity)
        assert equity - basis * (Decimal(1) / 3 + FEE * 2) > 0
        return equity

    def check_fill(
        direction,
        quantity,
        reason,
        board,
        matches,
        mark_price,
        value,
        last_price,
        msg_idx,
    ):
        nonlocal \
            signed, \
            basis, \
            entry_fee, \
            wallet, \
            maximum_signed, \
            total_fills, \
            missing_bbo_or_mismatch
        order = next(order_iter)
        total_fills += 1
        assert (
            order["side"],
            order["quantity"],
            order["reason"],
            order["time"],
            order["orderId"],
        ) == (direction, quantity, reason, now, total_fills)
        assert order["sourceMessage"] == msg_idx and order["sourceLast"] == last_price
        match(order["sourceVWAP"], value, 1e-8)
        assert board == books[now]
        assert order["bookTime"] == board[0] <= now and now - board[0] <= US
        sign = 1 if direction == "buy" else -1
        if reason in ("stop", "trailing"):
            assert (signed * sign) < 0 and quantity <= abs(signed)
        available = board[3 if sign > 0 else 2]
        volume = quantity
        gross = cost = Decimal(0)
        closed_size = 0
        slices = []
        bbo = [board[2][0][0], board[3][0][0]]
        if not matches or matches[:2] != bbo:
            missing_bbo_or_mismatch += 1
        for level in available:
            execution_price, maximum, identity, arrived, exchange = level
            assert max(arrived, exchange) <= now
            size = min(volume, maximum - book_used.get(identity, 0))
            if size <= 0:
                continue
            book_used[identity] = book_used.get(identity, 0) + size
            quote = decimal(execution_price)
            cash_fee = Decimal(size) / quote * FEE
            reduced = min(size, abs(signed)) if signed * sign < 0 else 0
            added = size - reduced
            if reduced:
                ratio = Decimal(reduced) / abs(signed)
                entry_cost = basis * ratio
                investment_fee = entry_fee * ratio
                profit = (1 if signed > 0 else -1) * (entry_cost - reduced / quote)
                gross += profit
                cost += investment_fee + cash_fee * reduced / size
                closed_size += reduced
                wallet += profit
                basis -= entry_cost
                entry_fee -= investment_fee
            if added:
                basis += added / quote
                entry_fee += cash_fee * added / size
            signed += sign * size
            wallet -= cash_fee
            fee_hist.append(cash_fee)
            slices.append(
                [
                    execution_price,
                    size,
                    identity,
                    arrived,
                    exchange,
                    float(cash_fee),
                    reduced,
                ]
            )
            volume -= size
            if not volume:
                break
        assert (
            volume == 0
            and order["held"] == signed
            and len(slices) == len(order["executions"])
        )
        for recorded, verified in zip(order["executions"], slices, strict=True):
            assert [
                recorded[k]
                for k in ("price", "amount", "revision", "arrived", "exchange")
            ] == verified[:5]
            match(recorded["fee"], verified[5], 1e-16)
            assert recorded["closing"] == verified[6]
        match(order["closedGross"], gross, 1e-16)
        match(order["closedFees"], cost, 1e-16)
        if closed_size:
            full.append((order["orderId"], closed_size, gross, cost, gross - cost))
        maximum_signed = max(maximum_signed, abs(signed))
        mark(mark_price)

    def indicator(history):
        bars = list(history.values())
        if len(bars) > 1440:
            bars = bars[1:]
        volume = sum(candle[5] for candle in bars)
        assert volume > 0
        return (
            math.fsum((bar[2] + bar[3] + bar[4]) * bar[5] / 3 for bar in bars) / volume
        )

    all_messages = []
    max_qualified = 0
    for poll in polls:
        assert poll[0] == now < end
        row = rows[(now - start) // cadence]
        n, bar, prev, trade, mark_tape, quote, board = row
        assert n == now
        for b in (prev, bar):
            if b and b[0] >= min(hist):
                hist[b[0]] = b
        value = indicator(hist)
        match(poll[1], value, 1e-8)
        if trade:
            assert max(trade[1:]) <= now
            last = trade[0]
        else:
            last = list(hist.values())[-1][4]
        assert poll[2] == last
        mark_price = decimal(mark_tape[0]) if mark_tape else None
        if mark_tape:
            assert max(mark_tape[1:]) <= now
        mark(mark_price)
        seen_pos = signed
        seen_entry = float(abs(signed) / basis) if signed else 0
        while read_cursor < len(native) and (
            native[read_cursor][0],
            native[read_cursor][1],
        ) <= (now, 0):
            pending.append(read_cursor)
            read_cursor += 1
        max_queue = max(max_queue, len(pending))
        assert max_queue <= 4096
        first = None
        if pending:
            idx = pending.popleft()
            packet = json.loads(native[idx][2])
            data = packet["data"]
            assert packet["table"] == "liquidation"
            first = data[0] if data else {}
            reads.append(
                [
                    now,
                    idx,
                    packet["action"],
                    len(data),
                    first.get("symbol"),
                    first.get("side"),
                    first.get("leavesQty"),
                ]
            )
            assert poll[-1] == idx
            if (
                packet["action"] == "insert"
                and first.get("symbol") == "XBTUSD"
                and first["leavesQty"] > 250_000
                and abs(seen_pos) < 500_000
            ):
                max_qualified += 1
                side = first["side"]
                direction = None
                if side == "Buy" and last > value * 1.025:
                    direction = "sell"
                if side == "Sell" and last < value * 0.975:
                    direction = "buy"
                all_messages.append(
                    [idx, first["side"], first["leavesQty"], last, value, direction]
                )
                if direction:
                    check_fill(
                        direction,
                        1,
                        "entry",
                        board,
                        quote,
                        mark_price,
                        value,
                        last,
                        idx,
                    )
        else:
            assert poll[-1] is None
        stop = (seen_pos > 0 and last < seen_entry - last * 0.09) or (
            seen_pos < 0 and last > seen_entry + last * 0.09
        )
        if stop:
            check_fill(
                "sell" if seen_pos > 0 else "buy",
                abs(seen_pos),
                "stop",
                board,
                quote,
                mark_price,
                value,
                last,
                None,
            )
        elif seen_pos > 0 and last > seen_entry + 45:
            if not high or last > high:
                high = last
            elif last < high - 1:
                check_fill(
                    "sell",
                    abs(seen_pos),
                    "trailing",
                    board,
                    quote,
                    mark_price,
                    value,
                    last,
                    None,
                )
                high = 0
        elif seen_pos < 0 and last < seen_entry - 45:
            if not low or last < low:
                low = last
            elif last > low + 1:
                check_fill(
                    "buy",
                    abs(seen_pos),
                    "trailing",
                    board,
                    quote,
                    mark_price,
                    value,
                    last,
                    None,
                )
                low = 0
        assert poll[3] == signed
        match(poll[4], mark(mark_price))
        now = min(end, now + (3600 * US if stop else cadence))
    assert now == end and next(order_iter, None) is None
    assert (
        reads == receipt["reads"]
        and max_queue == seen["maxQueue"]
        and seen["messagesRead"] == len(reads)
        and seen["dropped"] == 0
    )
    final_mark = decimal(rows[-1][4][0]) if rows[-1][4] else None
    end_equity = mark(final_mark)
    assert (
        len(full) == seen["closed"] == len(receipt["closed"])
        and seen["fills"] == total_fills
    )
    assert signed == seen["endingPosition"] and seen["maximumSize"] == maximum_signed
    assert seen["netWins"] == sum(outcome[4] > 0 for outcome in full)
    running = peak_closed = dd = Decimal(0)
    for record, checked in zip(receipt["closed"], full, strict=True):
        assert [record["orderId"], record["size"]] == list(checked[:2])
        for k, v in zip(("gross", "fees", "net"), checked[2:], strict=True):
            match(record[k], v, 1e-16)
        running += checked[4]
        peak_closed = max(peak_closed, running)
        dd = max(dd, peak_closed - running)
    gross = sum((outcome[2] for outcome in full), start=Decimal(0))
    fees = sum((outcome[3] for outcome in full), start=Decimal(0))
    for label, value in (
        ("gross", gross),
        ("fees", fees),
        ("net", gross - fees),
        ("endWallet", wallet),
        ("endMarkedEquity", end_equity),
        ("closedDrawdown", dd),
        ("markedDrawdown", mark_dd),
        ("endingEntryValue", basis),
        ("endingEntryFee", entry_fee),
    ):
        match(seen[label], value)
    return {
        "receipt_sha256": sha(path),
        "input_sha256": sha(input_path),
        "summary": seen,
        "independent_1m_vwap_checks": len(polls),
        "raw_l2_verified_order_times": len(books),
        "bbo_with_absent_or_unequal_quote": missing_bbo_or_mismatch,
        "raw_fifo_first_element_size_candidates": all_messages,
        "funding_timestamps": funding_times,
        "closed_ledger_exact_decimal": [[str(x) for x in r] for r in full],
        "all_fill_fees_exact_btc": str(sum(fee_hist, start=Decimal(0))),
    }


def main():
    scratch = pathlib.Path(sys.argv[1])
    box = scratch / "sandbox"
    tag = sys.argv[2]
    jobs = [
        ("2021-03-01", "1000"),
        ("2021-07-01", "1000"),
        ("2021-03-01", "200"),
        ("2021-07-01", "200"),
    ]
    if tag == "extended":
        jobs = [("2021-03-01", "1000"), ("2021-03-01", "200")]
    records = []
    for day, preload in jobs:
        source_name = (
            f"{day}-replay-input-{tag}.json.gz"
            if tag == "extended"
            else f"{day}-replay-input.json.gz"
        )
        records.append(audit(box / f"{day}-{preload}-{tag}.json.gz", box / source_name))
        print(
            day,
            preload,
            records[-1]["summary"]["fills"],
            records[-1]["summary"]["closed"],
            flush=True,
        )
    dest = scratch / f"independent-{tag}-audit.json"
    dest.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(dest, sha(dest), flush=True)


if __name__ == "__main__":
    main()
