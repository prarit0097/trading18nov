"""Collect bounded public Binance USD-M quotes for the FMZ #4629 basket."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime, timedelta
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


REV = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
NAME = "\u6307\u6570\u5bf9\u51b2\u4fee\u7f57\u573a-001.md"
SOURCE_URL = f"https://raw.githubusercontent.com/fmzquant/strategies/{REV}/{quote(NAME)}"
FILE_SHA = "68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6"
GIT_BLOB = "475ab9768e929f8b02b0b029ed92b732439ac11c"
FMZ_URL = "https://www.fmz.com/strategy/322094"
ROOT = "https://datasets.tardis.dev/v1/binance-futures/quotes/2021/11/01/"
START = datetime(2021, 11, 1, tzinfo=UTC)
START_US = int(START.timestamp()) * 1_000_000
END_US = int((START + timedelta(minutes=16)).timestamp()) * 1_000_000
SYMBOLS = (
    "BTC", "ETH", "BCH", "XRP", "EOS", "LTC", "TRX", "ETC", "LINK", "XLM", "ADA", "XMR",
    "DASH", "ZEC", "XTZ", "BNB", "ATOM", "ONT", "IOTA", "BAT", "VET", "NEO", "QTUM", "IOST",
)
FIELDS = ("exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount")


def fetch(url):
    return urlopen(Request(url, headers={"User-Agent": "historical-research/1.0"}), timeout=25)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def stage_source(folder):
    with fetch(SOURCE_URL) as response:
        source = response.read()
    assert sha(source) == FILE_SHA
    assert hashlib.sha1(f"blob {len(source)}\x00".encode() + source).hexdigest() == GIT_BLOB
    (folder / "4629.md").write_bytes(source)
    with fetch(FMZ_URL) as response:
        (folder / "fmz-322094.html").write_bytes(response.read())


def quotes(symbol):
    market = symbol + "USDT"
    url = ROOT + market + ".csv.gz"
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    with fetch(url) as response, gzip.GzipFile(fileobj=response) as compressed:
        rows = csv.reader(io.TextIOWrapper(compressed, encoding="utf-8", newline=""))
        assert tuple(next(rows)) == FIELDS
        previous = START_US
        count = 0
        for row in rows:
            assert row[:2] == ["binance-futures", market]
            received = int(row[3])
            assert received >= previous
            if received > END_US:
                break
            writer.writerow(row)
            previous = received
            count += 1
        else:
            raise AssertionError(f"source ends before replay window: {symbol}")
        provenance = {"rows": count, "url": url, "full_file_content_length": response.headers.get("Content-Length"),
                      "etag": response.headers.get("Etag")}
    assert count > 0, symbol
    selected = out.getvalue().encode()
    return symbol, selected, {**provenance, "bounded_slice_sha256": sha(selected)}


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    stage_source(folder)
    manifest = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for symbol, blob, receipt in pool.map(quotes, SYMBOLS):
            (folder / f"{symbol}.csv").write_bytes(blob)
            manifest[symbol] = receipt
            print(symbol, receipt["rows"], receipt["bounded_slice_sha256"], flush=True)
    (folder / "archive-quotes-manifest.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    main(parser.parse_args().folder)
