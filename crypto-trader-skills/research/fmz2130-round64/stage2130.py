"""Prepare common-clock top-of-book, depth and signed-print rows for FMZ #2130."""

import argparse
import csv
import gzip
import json
from decimal import Decimal
from hashlib import file_digest
from pathlib import Path

START_US = 1669853700000000
END_US = 1669857300000000
WARM_US = START_US - 120_000_000
VENUES = ("binance", "huobi")
CHANNELS = {"depth": "book_snapshot_25", "quotes": "quotes", "trades": "trades"}


def scale(value, factor, allow_rounding=False):
    if not value:
        return 0
    fixed = Decimal(value) * factor
    assert allow_rounding or fixed == int(fixed), (value, factor)
    return int(fixed)


def source_rows(path, venue, channel, symbol):
    rows = []
    invalid = 0
    last = 0
    with gzip.open(path, "rt", newline="") as stream:
        reader = csv.reader(stream)
        fields = next(reader)
        assert fields[:4] == ["exchange", "symbol", "timestamp", "local_timestamp"]
        for ex, name, event, received, *raw in reader:
            assert (ex, name) == (venue, symbol)
            event, received = int(event), int(received)
            assert received >= last
            last = received
            if received >= END_US:
                break
            available = max(event, received)
            if not WARM_US <= available < END_US:
                continue
            if channel == "trades":
                identity, side, price, qty = raw
                assert side in ("sell", "buy")
                p, q = scale(price, 100), scale(qty, 100_000_000, allow_rounding=True)
                assert p > 0 and q > 0
                values = [identity, int(side == "buy"), p, q]
            else:
                if channel == "quotes":
                    aq, ap, bp, bq = raw
                    raw = [ap, aq, bp, bq]
                values = [
                    scale(
                        raw_value,
                        100 if i % 2 == 0 else 100_000_000,
                        allow_rounding=i % 2 == 1,
                    )
                    for i, raw_value in enumerate(raw)
                ]
                if min(values[:4]) <= 0 or values[0] <= values[2]:
                    invalid += 1
                    continue
                assert all(a < b for a, b in zip(values[0::4], values[4::4]))
                assert all(a > b for a, b in zip(values[2::4], values[6::4]))
            rows.append([available, event, received, *values])
    rows.sort(key=lambda row: (row[0], int(row[3]) if channel == "trades" else row[2]))
    assert rows[0][0] < START_US and rows[-1][0] > END_US - 30_000_000
    if channel == "trades":
        assert len({r[3] for r in rows}) == len(rows)
    with path.open("rb") as handle:
        sha = file_digest(handle, "sha256").hexdigest()
    label = symbol.lower() if symbol == "BTCUSDT" and venue == "huobi" else symbol
    url = f"https://datasets.tardis.dev/v1/{venue}/{CHANNELS[channel]}/2022/12/01/{label}.csv.gz"
    return rows, {
        "url": url,
        "sha256": sha,
        "scoped_rows": len(rows),
        "excluded_invalid": invalid,
        "first_avail_us": rows[0][0],
        "last_avail_us": rows[-1][0],
    }


def build(path, symbol):
    combined = {"begin": START_US, "end": END_US, "venues": [], "provenance": {}}
    for venue in VENUES:
        combined["provenance"][venue] = {}
        combined["venues"].append({})
        for logical, archive in CHANNELS.items():
            file = path / f"{venue}-{archive}.csv.gz"
            tape, meta = source_rows(file, venue, logical, symbol)
            combined["venues"][-1][logical] = tape
            combined["provenance"][venue][logical] = meta
    return combined


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("market", choices=("BTCUSDT", "ETHUSDT"))
    cli.add_argument("archive_directory", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    result = build(args.archive_directory, args.market)
    args.output.write_bytes(
        gzip.compress(json.dumps(result, separators=(",", ":")).encode(), mtime=0)
    )
    print(
        {
            venue: {channel: x["scoped_rows"] for channel, x in meta.items()}
            for venue, meta in result["provenance"].items()
        }
    )
