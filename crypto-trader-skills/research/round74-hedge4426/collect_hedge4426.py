"""Stage pinned FMZ source, research notebooks and bounded Binance USD-M quotes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


REV = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
NAME = "\u5e01\u5b89\u6c38\u7eed\u591a\u5e01\u79cd\u5bf9\u51b2\u7b56\u7565\u505a\u591a\u8d85\u8dcc\u505a\u7a7a\u8d85\u6da8-\u5f20\u603bpython\u7248.md"
PIN = f"https://raw.githubusercontent.com/fmzquant/strategies/{REV}/{quote(NAME)}"
FILE_SHA = "b866c8cd6788faba74d00f4e5b0e22415abb507259befb248ee4a535b4f5ac75"
GIT_BLOB = "4630750442b43022cea2dcffbbaa5bf6d121fcdb"
FMZ_PAGE = "https://www.fmz.com/strategy/201963"
NOTEBOOKS = {
    "fmz-5294.ipynb": ("https://www.fmz.com/upload/asset/13427101e9d296c8f03.ipynb", "eed08c7dfa720bb29fccbfb49a57e3db09b480e41a0700a621c917f674178ee9"),
    "fmz-5364.ipynb": ("https://www.fmz.com/upload/asset/1510f281f3138cc1e38.ipynb", "d72cfd3cbb9071afa576d8d03769c7dbf7484931e7359823509b09b279d26afb"),
}
ARCHIVE_PREFIX = "https://datasets.tardis.dev/v1/binance-futures/quotes/2020/06/01/"
START_US = int(datetime(2020, 6, 1, tzinfo=UTC).timestamp()) * 1_000_000
END_US = START_US + 16 * 60 * 1_000_000
SYMBOLS = tuple("IOST,TRX,XLM,QTUM,DASH,ADA,BNB,XMR,ZEC,ATOM,IOTA,NEO,ONT,XRP,BAT,VET,EOS,ETC,LTC,BTC".split(","))


def fetch(url):
    return urlopen(Request(url, headers={"User-Agent": "historical-research/1.0"}), timeout=25)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def stage_sources(folder):
    for name, (url, digest) in {"4426.md": (PIN, FILE_SHA), "fmz-201963.html": (FMZ_PAGE, None), **NOTEBOOKS}.items():
        with fetch(url) as response:
            blob = response.read()
        assert digest is None or sha(blob) == digest, name
        (folder / name).write_bytes(blob)


def stage_quotes(symbol):
    market = symbol + "USDT"
    url = ARCHIVE_PREFIX + market + ".csv.gz"
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    with fetch(url) as response, gzip.GzipFile(fileobj=response) as stream:
        rows = csv.reader(io.TextIOWrapper(stream, encoding="utf-8", newline=""))
        header = next(rows)
        assert header == ["exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]
        writer.writerow(header)
        count = 0
        previous = START_US
        for row in rows:
            assert row[:2] == ["binance-futures", market]
            arrival = int(row[3])
            assert arrival >= previous
            if arrival > END_US:
                break
            writer.writerow(row)
            previous = arrival
            count += 1
        else:
            raise AssertionError(f"source ended before scope boundary: {symbol}")
        info = {"rows": count, "url": url, "etag": response.headers.get("Etag")}
    assert count > 0, symbol
    blob = output.getvalue().encode()
    return symbol, blob, {**info, "bounded_slice_sha256": sha(blob)}


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    stage_sources(folder)
    manifest = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for symbol, data, info in pool.map(stage_quotes, SYMBOLS):
            (folder / f"{symbol}.csv").write_bytes(data)
            manifest[symbol] = info
            print(symbol, info["rows"], info["bounded_slice_sha256"], flush=True)
    (folder / "archive-quotes-manifest.json").write_bytes((json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    main(parser.parse_args().folder)
