"""Rebuild causal BBO snapshots from Bybit's archived spot book messages."""

import gzip
import sys
from datetime import UTC, datetime
from hashlib import file_digest
from heapq import heappop, heappush
from pathlib import Path
from zipfile import ZipFile

import orjson


def utc_ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)


START = utc_ms("2025-04-29T04:00:00")
END = utc_ms("2025-05-02T23:58:00")
STEP = 500
DAYS = ("2025-04-29", "2025-04-30", "2025-05-01", "2025-05-02")


class Side:
    def __init__(self, multiplier):
        self.multiplier = multiplier
        self.active = {}
        self.heap = []

    def reset(self):
        self.active.clear()
        self.heap.clear()

    def apply(self, values):
        for p, q in values:
            price = float(p)
            amount = float(q)
            assert price > 0 and amount >= 0
            if amount:
                if price not in self.active:
                    heappush(self.heap, price * self.multiplier)
                self.active[price] = amount
            else:
                self.active.pop(price, None)
        if len(self.heap) > 4 * len(self.active) + 128:
            self.heap = sorted(p * self.multiplier for p in self.active)

    def best(self):
        while self.heap:
            price = self.heap[0] * self.multiplier
            if price in self.active:
                return price, self.active[price]
            heappop(self.heap)
        raise AssertionError("Archived book side became empty")


def stage(root, symbol):
    bids, asks = Side(-1), Side(1)
    rows, receipts = [], []
    last = None
    scheduled = START
    for day in DAYS:
        name = f"{day}_{symbol}_ob200.data.zip"
        file = root / name
        with file.open("rb") as data:
            digest = file_digest(data, "sha256").hexdigest()
        begin = None
        update = None
        messages = snapshots = duplicate_boundary = 0
        day_start = utc_ms(day)
        with ZipFile(file) as archive:
            assert archive.namelist() == [name.removesuffix(".zip")]
            with archive.open(archive.namelist()[0]) as stream:
                for line in stream:
                    info = orjson.loads(line)
                    data = info["data"]
                    timestamp = info["ts"]
                    assert data["s"] == symbol and info["cts"] <= timestamp
                    # Each file carries the next day's opening snapshot and its prelude.
                    assert day_start <= timestamp < day_start + 86405000
                    assert last is None or timestamp >= last
                    if begin is None:
                        assert info["type"] == "snapshot"
                        begin = timestamp
                        if last == begin:
                            expected = (
                                {
                                    float(price): float(size)
                                    for price, size in data["b"]
                                },
                                {
                                    float(price): float(size)
                                    for price, size in data["a"]
                                },
                            )
                            assert (bids.active, asks.active) == expected
                            duplicate_boundary = 1
                    while scheduled < min(timestamp, END):
                        assert last is not None and last <= scheduled
                        bid, bid_size = bids.best()
                        ask, ask_size = asks.best()
                        assert bid < ask
                        rows.append([scheduled, last, bid, bid_size, ask, ask_size])
                        scheduled += STEP
                    if info["type"] == "snapshot":
                        bids.reset()
                        asks.reset()
                        snapshots += 1
                    else:
                        assert info["type"] == "delta" and data["u"] > update
                    bids.apply(data["b"])
                    asks.apply(data["a"])
                    update = data["u"]
                    last = timestamp
                    messages += 1
        receipts.append(
            {
                "file": name,
                "sha256": digest,
                "messages": messages,
                "snapshots": snapshots,
                "duplicate_boundary_snapshot": duplicate_boundary,
                "first_ms": begin,
                "last_ms": last,
            }
        )
    assert scheduled == END
    result = {
        "symbol": symbol,
        "start": START,
        "end_exclusive": END,
        "interval_ms": STEP,
        "archives": receipts,
        "rows": rows,
    }
    mm = sorted(t - observed for t, observed, *_ in rows)
    result["age_ms"] = {
        "median": mm[len(mm) // 2],
        "p99": mm[len(mm) * 99 // 100],
        "max": mm[-1],
        "above_2000": sum(v > 2000 for v in mm),
    }
    compressed = gzip.compress(orjson.dumps(result), compresslevel=5, mtime=0)
    (root / f"bbo-{symbol}.json.gz").write_bytes(compressed)
    print(symbol, len(rows), result["age_ms"], receipts, flush=True)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), sys.argv[2])
