from csv import reader
from datetime import datetime, timezone
from gzip import open as gzopen
from hashlib import file_digest
from math import gcd
from pathlib import Path
import json
import sys

DATE = sys.argv[1] if len(sys.argv) > 1 else "2022-10-01"
START = int(datetime.strptime(DATE, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
SECONDS = 86400
FEED_URL = "https://datasets.tardis.dev/v1/binance-futures"
REST_URL = "https://fapi.binance.com/fapi/v1/fundingRate"
meta = {"start_utc_second": START, "second_count": SECONDS, "markets": {}}

def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()

def prepare(symbol, name):
    source = Path(f"{symbol}-{name}.csv.gz")
    snapshots = [None] * SECONDS
    headers = None
    live = None
    actual_rows = 0
    cursor = 0
    quantity_gcd = 0
    last_arrival = None
    with gzopen(source, "rt", encoding="utf-8", newline="") as stream:
        rows = reader(stream)
        headers = next(rows)
        for row in rows:
            if not row:
                continue
            arrival = int(row[3])
            exchange_timestamp = int(row[2])
            assert row[0] == "binance-futures" and row[1] == symbol
            assert last_arrival is None or arrival >= last_arrival
            assert exchange_timestamp <= arrival
            last_arrival = arrival
            actual_rows += 1
            if name == "trades":
                assert row[5] in ("buy", "sell")
                micro = round(float(row[7]) * 10**9)
                assert micro > 0
                quantity_gcd = gcd(quantity_gcd, micro)
            while cursor < SECONDS and arrival > (START + cursor) * 10**6:
                snapshots[cursor] = live
                cursor += 1
            if name == "derivative_ticker" and not row[10]:
                continue
            live = row
        while cursor < SECONDS:
            snapshots[cursor] = live
            cursor += 1
    item = {"path": source.name, "size": source.stat().st_size, "sha256": digest(source),
            "url": f"{FEED_URL}/{name}/{DATE.replace('-', '/')}/{symbol}.csv.gz",
            "rows": actual_rows, "header": headers}
    if name == "trades":
        item["tape_quantity_gcd"] = quantity_gcd / 10**9
        assert item["tape_quantity_gcd"] == 0.001
    return snapshots, item

for symbol in ("BTCUSDT", "ETHUSDT"):
    feeds = {}
    raw = {}
    for name in ("quotes", "trades", "derivative_ticker", "book_snapshot_5"):
        feeds[name], raw[name] = prepare(symbol, name)
        print(symbol, name, raw[name]["rows"], flush=True)
    funding_path = Path(f"{symbol}-funding.json")
    history = json.loads(funding_path.read_text(encoding="utf8"))
    assert len(history) == 4 and all(row["symbol"] == symbol for row in history)
    meta["markets"][symbol] = {"archives": raw,
        "funding_history": {"sha256": digest(funding_path), "rows": history,
            "url": f"{REST_URL}?symbol={symbol}&startTime={START*1000}&endTime={(START+SECONDS)*1000}&limit=10"}}
    tape = Path(f"{symbol}-tape.jsonl")
    with tape.open("w", encoding="utf8", newline="\n") as output:
        for quote, trade, mark, book in zip(*feeds.values(), strict=True):
            if not all((quote, trade, mark, book)) or not all(book[4:8]):
                output.write("null\n")
                continue
            out = [int(trade[3]), float(trade[6]), trade[4], int(quote[3]), float(quote[5]),
                   float(quote[6]), int(mark[3]), float(mark[10]), int(book[3]),
                   *[float(x) if x else None for x in book[4:24]]]
            output.write(json.dumps(out, separators=(",", ":")) + "\n")
    meta["markets"][symbol]["compact_tape_sha256"] = digest(tape)
Path("market-manifest.json").write_text(json.dumps(meta, indent=2)+"\n", encoding="utf8")
