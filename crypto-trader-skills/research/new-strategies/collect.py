"""Fetch the registered public Delta testnet bars; refuse silently changing a saved input."""
import argparse
import gzip
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = "https://cdn-ind.testnet.deltaex.org/v2/history/candles"
SYMBOLS = ("BTCUSD", "ETHUSD")
BLOCKS = (("august_a", "2026-08-01", "2026-08-16"),
          ("august_b", "2026-08-16", "2026-09-01"),
          ("november", "2026-11-04", "2026-11-19"))


def utc(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def page(args):
    symbol, start, end, resolution = args
    query = urlencode(dict(symbol=symbol, resolution=resolution, start=start, end=end-1))
    for retry in range(3):
        try:
            with urlopen(f"{BASE}?{query}", timeout=15) as response:
                payload = json.load(response)
            if payload["success"] is not True:
                raise ValueError("Delta rejected candle request")
            return symbol, [r for r in payload["result"] if start <= r["time"] < end]
        except OSError:
            if retry == 2:
                raise
            time.sleep(2 ** retry)


def collect(output, blocks=BLOCKS, symbols=SYMBOLS, resolution="5m"):
    step = {"1m": 60, "5m": 300}[resolution]
    span = min(2 * 86400, step * 1440)
    result = {}
    for label, first, last in blocks:
        start, end = utc(first) - 288 * 300, utc(last)
        jobs = [(s, t, min(t + span, end), resolution) for s in symbols
                for t in range(start, end, span)]
        index = {s: {} for s in symbols}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for symbol, rows in pool.map(page, jobs):
                for row in rows:
                    t = row["time"]
                    if t in index[symbol] or t % step:
                        raise ValueError("Duplicate or off-grid time")
                    index[symbol][t] = row
        result[label] = {s: [rows[t] for t in sorted(rows)] for s, rows in index.items()}
    encoded = json.dumps(result, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    packed = gzip.compress(encoded, mtime=0)
    if output.exists() and gzip.decompress(output.read_bytes()) != encoded:
        raise ValueError("Existing capture differs; choose a new versioned output")
    if not output.exists():
        with output.open("xb") as dst:
            dst.write(packed)
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    collect(parser.parse_args().output)
