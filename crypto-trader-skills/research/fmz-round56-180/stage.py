"""Build causal 600ms Bybit book, trade and mark views with the raw BitMEX FIFO."""

import csv
import datetime as dt
import gzip
import hashlib
import heapq
import json
import pathlib
import sys

US = 1_000_000
MIN = 60 * US
STEP = 600_000
WINDOWS = {"2021-03-01": (0, 60), "2021-07-01": (400, 440)}


def each(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as src:
        yield from csv.DictReader(src)


def live(path):
    last = 0
    for row in each(path):
        assert row["exchange"] == "bybit" and row["symbol"] == "BTCUSD"
        clock = max(int(row["timestamp"]), int(row["local_timestamp"]))
        assert clock >= last, (path, clock, last)
        last = clock
        yield clock, row


def update(bars, t, price, volume):
    minute = t // MIN
    if minute in bars:
        bar = bars[minute]
        if t < bar[5]:
            bar[0], bar[5] = price, t
        if t >= bar[6]:
            bar[3], bar[6] = price, t
        bar[1] = max(bar[1], price)
        bar[2] = min(bar[2], price)
        bar[4] += volume
    else:
        bars[minute] = [price, price, price, price, volume, t, t]


def archive_rows(path, name):
    stem = path / name
    expected = json.loads(
        (path / "bybit-raw-provenance.json").read_text(encoding="utf-8")
    )
    record = next(p for p in expected if p["name"] == name)
    with stem.open("rb") as raw:
        assert hashlib.file_digest(raw, "sha256").hexdigest() == record["sha256"]
    return stem


def parse_message(line):
    stamp, raw = line.split(" ", 1)
    assert len(stamp) == 28 and stamp[-1] == "Z" and stamp[-2].isdigit()
    timestamp = dt.datetime.fromisoformat(stamp)
    return int(timestamp.timestamp()) * US + timestamp.microsecond, int(stamp[-2]), raw


def stage(scratch, day, extension=False):
    today = dt.date.fromisoformat(day)
    past = today - dt.timedelta(days=1)
    midnight = int(dt.datetime.combine(today, dt.time(0), dt.UTC).timestamp()) * US
    a, b = (0, 450) if extension else WINDOWS[day]
    start = midnight + a * MIN
    end = midnight + b * MIN

    def bybit(kind):
        return archive_rows(scratch, f"{day}-bybit-{kind}.csv.gz")

    bars = {}
    prev_ids = set()
    for line in each(archive_rows(scratch, f"{past}-bybit-official-trades.csv.gz")):
        x = line["timestamp"].split(".")
        ts = int(x[0]) * US + int(x[1].ljust(6, "0")[:6])
        assert midnight - 1440 * MIN <= ts < midnight
        assert line["trdMatchID"] not in prev_ids and line["symbol"] == "BTCUSD"
        if ts >= midnight - 5 * MIN:
            prev_ids.add(line["trdMatchID"])
        update(bars, ts, float(line["price"]), int(line["size"]))
    streams = {
        kind: iter(live(bybit(kind)))
        for kind in ("trades", "incremental_book_L2", "derivative_ticker", "quotes")
    }
    current = {k: next(v) for k, v in streams.items()}
    steps = []
    history = None
    last = None
    last_mark = None
    quotes = None
    changes = 0
    top_time = None
    levels = {"ask": {}, "bid": {}}
    snapshot = None
    last_snapshot = None
    latest_clock = {}
    raw_orders = 0
    funding_times = set()
    for now in range(start, end + 1, STEP):
        for kind, stream in streams.items():
            while current[kind] is not None and current[kind][0] <= now:
                clock, row = current[kind]
                ex = int(row["timestamp"])
                latest_clock[kind] = clock
                if kind == "trades":
                    if row["id"] not in prev_ids:
                        price = float(row["price"])
                        update(bars, ex, price, int(row["amount"]))
                        last = [price, clock, ex]
                elif kind == "derivative_ticker":
                    if row["mark_price"]:
                        last_mark = [float(row["mark_price"]), clock, ex]
                    if row["funding_timestamp"]:
                        funding_times.add(int(row["funding_timestamp"]))
                elif kind == "quotes":
                    quotes = [
                        float(row["bid_price"]),
                        float(row["ask_price"]),
                        clock,
                        ex,
                    ]
                elif kind == "incremental_book_L2":
                    row_key = (clock, ex)
                    if row["is_snapshot"] == "true" and row_key != snapshot:
                        levels = {"ask": {}, "bid": {}}
                        snapshot = row_key
                        last_snapshot = clock
                    side = row["side"]
                    price = float(row["price"])
                    quantity = int(row["amount"])
                    changes += 1
                    if quantity:
                        levels[side][price] = (quantity, changes, clock, ex)
                    else:
                        levels[side].pop(price, None)
                    top_time = clock
                    raw_orders += 1
                current[kind] = next(stream, None)
        minute = now // MIN
        if history is None:
            history = [[m * MIN, *bars[m][:5]] for m in sorted(bars) if m < minute]
            assert len(history) >= 1000
        current_bar = bars.get(minute)
        prev_bar = bars.get(minute - 1)
        depth = None
        if snapshot and levels["bid"] and levels["ask"]:
            bid = heapq.nlargest(5, levels["bid"])
            ask = heapq.nsmallest(5, levels["ask"])
            assert bid[0] < ask[0], (day, now, bid, ask)
            depth = [
                top_time,
                last_snapshot,
                [[p, *levels["bid"][p]] for p in bid],
                [[p, *levels["ask"][p]] for p in ask],
            ]
        steps.append(
            [
                now,
                [minute * MIN, *current_bar[:5]] if current_bar else None,
                [(minute - 1) * MIN, *prev_bar[:5]] if prev_bar else None,
                last,
                last_mark,
                quotes,
                depth,
            ]
        )
    rows = []
    liq_proof = json.loads(
        (scratch / "bitmex-raw-provenance.json").read_text(encoding="utf-8")
    )
    if extension:
        liq_proof += json.loads(
            (scratch / "bitmex-extended-provenance.json").read_text(encoding="utf-8")
        )
    scoped = [rec for rec in liq_proof if rec["day"] == day]
    assert [r["minute"] for r in scoped] == list(range(a, b))
    for proof in scoped:
        src = (scratch / proof["filename"]).read_bytes()
        assert hashlib.sha256(src).hexdigest() == proof["body_sha256"]
        assert len(src.splitlines()) == proof["rows"]
        for line in src.decode().splitlines():
            if not line.strip():
                raise RuntimeError(f"Unmodeled raw disconnect {proof['filename']}")
            local, nanos, raw = parse_message(line)
            assert (
                midnight + proof["minute"] * MIN
                <= local
                < midnight + (proof["minute"] + 1) * MIN
            )
            assert not rows or (local, nanos) >= (rows[-1][0], rows[-1][1])
            assert json.loads(raw).get("table") == "liquidation"
            rows.append([local, nanos, raw])
    assert not any(start < t < end for t in funding_times)
    packed = {
        "day": day,
        "start": start,
        "end": end,
        "step": STEP,
        "history": history,
        "steps": steps,
        "liquidation_messages": rows,
        "funding_timestamps": sorted(funding_times),
        "book_rows_seen": raw_orders,
    }
    suffix = "-extended" if extension else ""
    target = scratch / f"{day}-replay-input{suffix}.json.gz"
    target.write_bytes(
        gzip.compress(json.dumps(packed, separators=(",", ":")).encode(), mtime=0)
    )
    print(
        day,
        len(rows),
        len(history),
        len(steps),
        raw_orders,
        sorted(funding_times),
        target.stat().st_size,
        flush=True,
    )


if __name__ == "__main__":
    folder = pathlib.Path(sys.argv[1])
    output_extension = "--extended" in sys.argv[2:]
    for arg in sys.argv[2:]:
        if arg != "--extended":
            stage(folder, arg, output_extension)
