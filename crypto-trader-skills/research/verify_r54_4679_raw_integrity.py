import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import tarfile
import zipfile
from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

DAY = 86400000
MIN = 60000
MARKET = "BTC-USD-260925"
FEE = Decimal("0.0003")


def listed_rows(path):
    with (
        zipfile.ZipFile(path) as archive,
        archive.open(archive.namelist()[0]) as source,
    ):
        yield from (
            row
            for row in csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig"))
            if row["instrument_name"] == MARKET
        )


def tenths(value):
    ticks = Decimal(value) * 10
    assert ticks == int(ticks), value
    return int(ticks)


def raw_books(path, calls):
    checks = {}
    bids = {}
    asks = {}
    index = 0
    latest = None
    with tarfile.open(path, mode="r|gz") as archive:
        for member in archive:
            if not member.name.startswith(MARKET + "-"):
                continue
            with archive.extractfile(member) as stream:
                for raw in stream:
                    row = json.loads(raw)
                    now = int(row["ts"])
                    while index < len(calls) and calls[index] < now:
                        checks[calls[index]] = (
                            latest,
                            sorted(bids.items(), reverse=True),
                            sorted(asks.items()),
                        )
                        index += 1
                    if index == len(calls):
                        break
                    if row["action"] == "snapshot":
                        bids.clear()
                        asks.clear()
                    else:
                        assert row["action"] == "update"
                        assert latest is not None
                    for which, book in (("bids", bids), ("asks", asks)):
                        for price, qty, _ in row[which]:
                            price, qty = tenths(price), tenths(qty)
                            if qty:
                                book[price] = qty
                            else:
                                book.pop(price, None)
                    latest = now
            break
    assert set(checks) == set(calls), (len(checks), len(calls))
    return checks


def raw_candles(paths, tape, staged_days):
    data = {}
    for path in paths:
        for row in listed_rows(path):
            minute = int(row["open_time"])
            price = [
                tenths(row[key]) for key in ("open", "high", "low", "close", "vol")
            ]
            assert minute not in data
            assert row["confirm"] == "1"
            data[minute] = price
    day_first = staged_days[0][0]
    day_last = staged_days[-1][0] + DAY
    missing = set(range(day_first, day_last, MIN)) - data.keys()
    idx = defaultdict(list)
    for row in tape:
        idx[row[0] // MIN * MIN].append(row)
    for t in missing:
        events = idx[t]
        if events:
            p = [r[2] for r in events]
            row = [p[0], max(p), min(p), p[-1], sum(r[3] for r in events)]
        else:
            previous = data[t - MIN][3]
            assert previous == data[t + MIN][0]
            row = [previous] * 4 + [0]
        data[t] = row
    days = []
    for now in range(day_first, day_last, DAY):
        rows = [data[t] for t in range(now, now + DAY, MIN)]
        days.append(
            [
                now,
                rows[0][0],
                max(r[1] for r in rows),
                min(r[2] for r in rows),
                rows[-1][3],
                sum(r[4] for r in rows),
            ]
        )
    assert days == staged_days
    return days, sorted(missing)


def ema(series, length):
    result = [None] * len(series)
    first = next(i for i, v in enumerate(series) if v is not None)
    t = first + length - 1
    avg = sum(series[first : t + 1]) / length
    result[t] = avg
    alpha = 2.0 / (length + 1)
    for i in range(t + 1, len(series)):
        avg = avg + alpha * (series[i] - avg)
        result[i] = avg
    return result


def signals(daily, observed):
    iap = [(r[2] + r[3] + r[4]) / 30.0 for r in daily]
    average = ema(iap, 10)
    spread = ema(
        [abs(x - a) if a is not None else None for x, a in zip(iap, average)], 10
    )
    tci = ema(
        [(x - a) / (0.015 * d) if d else None for x, a, d in zip(iap, average, spread)],
        21,
    )
    center = []
    for v in tci:
        previous = center[-1] if center else None
        center.append((v + 3 * previous) / 4 if previous and v else v)
    locate = {row[0]: i for i, row in enumerate(daily)}
    expected = []
    for ts, points, state, pre in observed:
        i = locate[ts]
        assert ts == pre
        assert [p[0] for p in points] == ["wt1", "wt2"]
        assert points[0][1] == points[1][1] == daily[i - 1][0]
        for p, value in zip(points, (tci[i - 1], center[i - 1]), strict=True):
            assert math.isclose(p[2], value, abs_tol=1e-8), (p, value)
        a = tci[i - 3] - center[i - 3]
        b = tci[i - 2] - center[i - 2]
        if a * b < 0:
            expected.append((ts, "short" if b < 0 else "long", a, b))
    return expected


def fmt(t):
    return datetime.fromtimestamp(t / 1000, UTC).isoformat()


def market_drawdown(opening, last_order, trades, prints):
    last = Decimal(prints[0][2]) / 10
    position = None
    direction = None
    wallet = Decimal(3)
    high = wallet
    high_time = opening
    drawdown = Decimal(0)
    peak_time, low_time = opening, opening
    events = [(r[0], 0, r) for r in prints if opening <= r[0] <= last_order]
    events.extend((r["time"], 1, r) for r in trades)
    events.sort(key=lambda row: row[:2])
    for clock, kind, row in events:
        if kind == 0:
            last = Decimal(row[2]) / 10
        else:
            price = Decimal(str(row["price"]))
            fee = FEE * 100 / price
            wallet -= fee
            if row["side"].startswith("close"):
                assert position is not None
                wallet += direction * (1 / position - 1 / price)
                position = None
            else:
                assert position is None
                direction = 100 if row["side"] == "buy" else -100
                position = price
        equity = (
            wallet
            if position is None
            else wallet + direction * (1 / position - 1 / last)
        )
        if equity > high:
            high = equity
            high_time = clock
        if high - equity > drawdown:
            drawdown = high - equity
            peak_time, low_time = high_time, clock
    return drawdown, peak_time, low_time


def verify(root, tape_path, output):
    box = root / "sandbox"
    receipt = json.loads(gzip.decompress((box / "first.json.gz").read_bytes()))
    task = json.loads(gzip.decompress((box / "4679-input.json.gz").read_bytes()))
    run = receipt["result"]
    days = task["days"]
    actual = sorted(
        (
            int(r["created_time"]),
            int(r["trade_id"]),
            tenths(r["price"]),
            tenths(r["size"]),
            r["side"],
        )
        for r in listed_rows(tape_path)
    )

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    proof = receipt["proof"]
    assert proof["input_sha256"] == sha(box / "4679-input.json.gz")
    assert proof["worker_sha256"] == sha(box / "replay.cjs")
    assert proof["engine_sha256"] == sha(box / "fmz-wasm-engine.cjs")
    doc = (root / "4679.md").read_text(encoding="utf-8")
    fence = chr(96) * 3
    source = doc.split(fence + " javascript" + "\n", 1)[1].split("\n" + fence, 1)[0]
    assert source == task["source"]
    assert proof["source_sha256"] == hashlib.sha256(source.encode("utf-8")).hexdigest()
    date_book = sorted(root.glob("*400lv*.tar.gz"))
    book = {}
    for archive in date_book:
        date = archive.name[-17:-7]
        order_times = [
            o["posted"] for o in run["orders"] if fmt(o["posted"]).startswith(date)
        ]
        assert order_times, (str(archive), date)
        book.update(raw_books(archive, order_times))
    assert len(book) == len(run["orders"])
    tape_times = [v[0] for v in actual]
    cancels = {item[1]: item for item in run["cancels"]}
    realized = []
    marked = Decimal(3)
    fills = {t["id"]: t for t in run["trades"]}
    traded = None
    accepted = []
    position = None
    fee_all = Decimal(0)
    used = defaultdict(int)
    passive_count = 0
    for order in run["orders"]:
        item = fills.get(order["id"])
        at = order["posted"]
        (cancel_time, same, removed) = cancels[order["id"]]
        assert same == order["id"] and cancel_time == at + 700
        book_time, bids, asks = book[at]
        top = bids or asks
        assert top and bids[0][0] < asks[0][0]
        assert order["bookTime"] == book_time
        assert 0 <= at - book_time < 20_000
        assert order["qty"] == 1
        before_ms = at - (400 if order["direction"].startswith("close") else 900)
        last = actual[bisect_right(tape_times, before_ms) - 1]
        raw_last = list(actual[bisect_right(tape_times, at) - 1])
        assert raw_last == order["lastTrade"]
        assert order["limit"] == last[2] // 10 + (5 if order["buy"] else -5), (
            order,
            last,
        )
        levels = asks if order["buy"] else bids
        marketable = []
        for p, q in levels:
            if (
                order["buy"]
                and p > order["limit"] * 10
                or not order["buy"]
                and p < order["limit"] * 10
            ):
                break
            consumed = used[(book_time, order["buy"], p)]
            if q - consumed >= 10:
                marketable.append((p, q, consumed))
                break
            else:
                assert q == consumed, (order, p, q, consumed)
        if not item:
            assert removed
            assert not marketable
            sign = "sell" if order["buy"] else "buy"
            events = actual[
                bisect_right(tape_times, at) : bisect_right(tape_times, cancel_time)
            ]
            eligible = [
                r
                for r in events
                if r[4] == sign
                and (
                    r[2] < order["limit"] * 10
                    if order["buy"]
                    else r[2] > order["limit"] * 10
                )
            ]
            assert sum(r[3] for r in eligible) < 10
            passive_count += len(eligible)
            continue
        assert not removed and item["time"] == at and item["kind"] == "taker"
        px, quantity, consumed = marketable[0]
        used[(book_time, order["buy"], px)] += 10
        assert item["witness"] == [book_time, px, quantity, consumed]
        assert item["price"] == px / 10
        price = Decimal(px) / 10
        fee = FEE * 100 / price
        assert math.isclose(item["fee"], fee, abs_tol=1e-16)
        fee_all += fee
        marked -= fee
        if item["side"].startswith("close"):
            assert position is not None and traded is not None
            entry_fee = FEE * 100 / position
            gross = (100 if traded == "buy" else -100) * (1 / position - 1 / price)
            net = gross - fee - entry_fee
            assert math.isclose(item["gross"], gross, abs_tol=1e-15)
            realized.append(
                {"gross": str(gross), "fees": str(fee + entry_fee), "net": str(net)}
            )
            marked += gross
            position = None
            traded = None
        else:
            assert not position
            position, traded = price, item["side"]
        accepted.append(
            (
                item["id"],
                fmt(at),
                item["side"],
                str(price),
                at - book_time,
                quantity,
                order["limit"],
            )
        )
    assert math.isclose(run["cash"], marked, abs_tol=1e-14)
    assert len(realized) == 1
    assert len(accepted) == 3
    assert position is not None and run["held"]["Amount"] == 1
    last_mark = Decimal(run["terminalLast"][2]) / 10
    assert (
        list(actual[bisect_right(tape_times, run["clock"]) - 1]) == run["terminalLast"]
    )
    unrealized = (100 if traded == "buy" else -100) * (1 / position - 1 / last_mark)
    terminal = marked + unrealized
    candles, gaps = raw_candles(sorted(root.glob("*candlesticks*.zip")), actual, days)
    crosses = [
        (fmt(t), side, a, b) for t, side, a, b in signals(candles, run["decisions"])
    ]
    assert [r[1] for r in run["states"]] == ["OPENSHORT", "COVERSHORT", "OPENLONG"]
    assert len(crosses) == 2 and [r[1] for r in crosses] == ["short", "long"]
    first_tick_index = bisect_right(tape_times, task["begin"]) - 1
    worst_mark, worst_peak, worst_low = market_drawdown(
        task["begin"], run["clock"], run["trades"], actual[first_tick_index:]
    )
    report = {
        "receipt_sha256": sha(box / "first.json.gz"),
        "staged_market_sha256": proof["input_sha256"],
        "verified_source_sha256": proof["source_sha256"],
        "maximum_marked_drawdown_btc": str(worst_mark),
        "marked_drawdown_peak_at": fmt(worst_peak),
        "marked_drawdown_low_at": fmt(worst_low),
        "maximum_order_quote_age_ms": max(
            o["posted"] - o["bookTime"] for o in run["orders"]
        ),
        "raw_exchange_archives": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (
                tape_path,
                *date_book,
                *sorted(root.glob("*candlesticks*.zip")),
            )
        },
        "causal_quote_checks": len(book),
        "completed_signal_checks": len(run["decisions"]),
        "daily_bars_rebuilt": len(candles),
        "gap_timestamps": [fmt(t) for t in gaps],
        "eligible_signed_prints_in_canceled_windows": passive_count,
        "fills": accepted,
        "crosses_utc": crosses,
        "closed": realized,
        "open_fee_btc": str(FEE * 100 / position),
        "fee_btc_total": str(fee_all),
        "final_net_equity_btc": str(terminal),
        "final_marked_net_btc": str(terminal - 3),
        "final_unrealized_btc": str(unrealized),
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("tape_path", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(args.root, args.tape_path, args.output)
