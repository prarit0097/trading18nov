"""Independently verify Hedge #5994 against compressed public quote and funding files."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_DOWN
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np
import pandas as pd

STEP = D(".001")
TICK = D(".10")
NOTIONAL = D("50")
RATE = D(".0005")
S = 1_000_000
PAIRS = {"binance": "BTCUSDT", "binance-futures": "BTCUSDT", "kucoin": "BTC-USDT"}


def verify_hash(path, expected):
    with path.open("rb") as raw:
        assert file_digest(raw, "sha256").hexdigest() == expected


def parse_ordered_quotes(path, venue, targets):
    out = {}
    previous = None
    columns = ["exchange", "symbol", "timestamp", "local_timestamp", "bid_price", "ask_price", "bid_amount", "ask_amount"]
    decimal_dtypes = {col: "str" for col in columns if col not in {"timestamp", "local_timestamp"}}
    for chunk in pd.read_csv(path, usecols=columns, dtype=decimal_dtypes, chunksize=140_000):
        receipt = chunk["local_timestamp"].to_numpy()
        event = chunk["timestamp"].to_numpy()
        assert np.all(receipt[:-1] <= receipt[1:]) and np.all(event <= receipt)
        assert set(chunk["exchange"]) == {venue} and set(chunk["symbol"]) == {PAIRS[venue]}
        if previous is not None:
            assert previous.local_timestamp <= receipt[0]
        applicable = targets[(receipt[0] <= targets) & (targets <= receipt[-1])]
        before = targets[receipt[0] > targets]
        if previous is not None:
            for clock in before:
                if previous.local_timestamp <= clock:
                    out[int(clock)] = unpack(previous)
        indices = receipt.searchsorted(applicable, side="right") - 1
        for clock, (_, row) in zip(applicable, chunk.iloc[indices].iterrows(), strict=True):
            out[int(clock)] = unpack(row)
        previous = chunk.iloc[-1]
    assert previous is not None
    for clock in targets[targets >= previous.local_timestamp]:
        out[int(clock)] = unpack(previous)
    return out


def unpack(row):
    quote = (int(row.timestamp), int(row.local_timestamp), D(row.bid_price), D(row.ask_price), D(row.bid_amount), D(row.ask_amount))
    assert D(0) < quote[2] <= quote[3] and min(quote[4:]) > 0
    return quote


def validate_session(root, record):
    day = int(datetime.fromisoformat(record["date"]).replace(tzinfo=UTC).timestamp())
    ticks = np.arange((day + 60) * S, (day + 86400) * S, 60 * S)
    query_times = np.sort(np.concatenate((ticks, ticks + 100_000)))
    books = {}
    for venue, source in record["inputs"].items():
        path = root / source["name"]
        verify_hash(path, source["sha256"])
        books[venue] = parse_ordered_quotes(path, venue, query_times)

    source = record["funding_input"]
    path = root / source["filename"]
    verify_hash(path, source["sha256"])
    funding_rows = json.loads(path.read_bytes())
    funding = {
        row["fundingTime"] * 1000: (D(row["fundingRate"]), D(row["markPrice"]))
        for row in funding_rows if day <= row["fundingTime"] // 1000 < day + 86400
    }

    position, anchor = D(-1), None
    model_fills, cycles = [], []
    movements, adjustments, funding_cash = [], [], []
    maximum_buy_gap = D(0)
    censored = None
    usable, rejected_notional = 0, 0
    minimum_target, maximum_target = D("Infinity"), D("-Infinity")

    for clock in map(int, ticks):
        states = {venue: book.get(clock) for venue, book in books.items()}
        if any(q is None or clock - q[1] > 5 * S for q in states.values()):
            continue
        usable += 1
        mids = {venue: (q[2] + q[3]) * D(".5") for venue, q in states.items()}
        perp = mids["binance-futures"]
        target = -(mids["kucoin"] + mids["binance"] / 2) / perp
        minimum_target, maximum_target = min(minimum_target, target), max(maximum_target, target)
        maximum_buy_gap = max(maximum_buy_gap, target - position)
        direction = 1 if target > position else -1
        units = (abs(target - position) / STEP).to_integral_value(rounding=ROUND_DOWN)
        if units == 0:
            continue
        size = units * STEP
        limit = ((perp * (D(1) + D(".02") * direction)) / TICK).to_integral_value(rounding=ROUND_DOWN) * TICK
        if limit * size < NOTIONAL:
            rejected_notional += 1
            continue
        arrival = clock + 100_000
        quote = books["binance-futures"].get(arrival)
        if not quote or arrival - quote[1] > 5 * S:
            censored = (clock, "stale arrival BBO")
            break
        price, capacity = (quote[3], quote[5]) if direction == 1 else (quote[2], quote[4])
        if size > capacity or (limit - price) * direction < 0:
            censored = (clock, "full arrival liquidity unverified")
            break
        if any(abs(ts-arrival) <= 15 * S for ts in funding):
            censored = (clock, "position-change order near funding settlement")
            break
        post = position + direction * size
        fee = size * price * RATE
        fill = (clock, arrival, quote[1], quote[0], "BUY" if direction == 1 else "SELL",
                size, limit, price, capacity, fee, position, post, mids)
        model_fills.append(fill)
        movements.append((arrival, post))
        if anchor is None:
            anchor = post
        else:
            adjustments.append(len(model_fills) - 1)
            if post == anchor:
                cycles.append(adjustments)
                adjustments = []
        position = post

    keys = ("decision_us", "arrival_us", "quote_receipt_us", "quote_origin_us", "side",
            "quantity", "limit", "price", "visible_capacity", "fee_usdt", "pre_position", "post_position", "decision_mids")
    assert len(model_fills) == len(record["modeled_fills"])
    for modeled, reported in zip(model_fills, record["modeled_fills"], strict=True):
        expected = tuple(reported[key] for key in keys)
        normalized = [D(value) if isinstance(value, str) and key != "side" else value for key, value in zip(keys, expected)]
        normalized[-1] = {key: D(value) for key, value in normalized[-1].items()}
        assert tuple(normalized) == modeled, (expected, modeled)
    report_censor = record["censored"]
    assert censored == ((report_censor["decision_us"], report_censor["reason"]) if report_censor else None)
    assert usable == record["usable_tick_count"] and position == D(record["terminal_position"])
    assert adjustments == record["terminal_open_adjustment_fill_indexes"]

    stop = censored[0] + 100_000 if censored else int(ticks[-1])
    for ts, (rate, mark) in funding.items():
        if ts > stop:
            continue
        prior = [post for at, post in movements if at < ts]
        total_position = prior[-1] if prior else D(-1)
        overlay = total_position - anchor if prior else D(0)
        funding_cash.append((ts, mark, rate, total_position, -total_position * rate * mark, -overlay * rate * mark))
    reported_funding = [
        (row["time_ms"] * 1000, D(row["mark"]), D(row["rate"]), D(row["position"]),
         D(row["full_cash_usdt"]), D(row["overlay_cash_usdt"])) for row in record["funding"]
    ]
    assert reported_funding == funding_cash

    assert len(cycles) == len(record["closed_adjustments"])
    for indices, reported in zip(cycles, record["closed_adjustments"], strict=True):
        assert indices == reported["fills"]
        fills = [model_fills[i] for i in indices]
        opened, closed = fills[0][1], fills[-1][1]
        interval_funding = [row for row in funding_cash if opened < row[0] < closed]
        credit = sum((row[-1] for row in interval_funding), D(0))
        fees = sum((row[9] for row in fills), D(0))
        gross = sum(((D(1) if row[4] == "SELL" else D(-1)) * row[5] * row[7] for row in fills), D(0))
        limit_times = {fill[1]: fill for fill in fills}
        mark_times = [int(t) for t in ticks if opened < t < closed and
                      all(books[v].get(int(t)) and int(t) - books[v][int(t)][1] <= 5 * S for v in PAIRS)]
        cash = peak = drawdown = delta = D(0)
        for ts in sorted(set(mark_times) | limit_times.keys()):
            cash += sum((payment[-1] for payment in interval_funding if payment[0] <= ts), D(0))
            interval_funding = [payment for payment in interval_funding if payment[0] > ts]
            fill = limit_times.get(ts)
            if fill:
                cash += (D(1) if fill[4] == "SELL" else D(-1)) * fill[5] * fill[7] - fill[9]
                delta = fill[11] - anchor
            quote = books["binance-futures"][ts]
            mark = quote[2] if delta > 0 else quote[3]
            marked = cash + delta * mark
            peak = max(peak, marked)
            drawdown = max(drawdown, peak - marked)
        assert (gross, fees, credit, gross-fees+credit, drawdown) == tuple(
            D(reported[k]) for k in ("gross_usdt", "fee_usdt", "funding_usdt", "net_usdt", "max_bbo_drawdown_usdt")
        )
    return {
        "date": record["date"], "usable_ticks": usable, "minimum_target_btc": str(minimum_target),
        "maximum_target_btc": str(maximum_target), "maximum_buy_gap_btc": str(maximum_buy_gap),
        "rejected_notional": rejected_notional, "verified_fills": len(model_fills),
        "verified_funding_events": len(funding_cash), "verified_closed_adjustments": len(cycles),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    report = json.loads((args.data / "source-replay.json").read_bytes())
    verified = []
    for replay in report["replays"]:
        evidence = validate_session(args.data, replay)
        verified.append(evidence)
        print(evidence, flush=True)
    (args.data / "independent-replay.json").write_text(json.dumps(verified, indent=2)+"\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

