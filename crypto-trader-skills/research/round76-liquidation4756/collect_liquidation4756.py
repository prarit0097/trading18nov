"""Collect the exact published FMZ source and same-day separate Binance futures tapes."""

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
NAME = "\u6709\u4eba\u7206\u4ed3\u65f6\u5f00\u53cd\u5411\u5355.md"
SOURCE = f"https://raw.githubusercontent.com/fmzquant/strategies/{REV}/{quote(NAME)}"
SOURCE_SHA = "d6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8"
PUBLISHER = "https://www.fmz.com/strategy/323894"
SAMPLE_US = int(datetime(2021, 6, 1, tzinfo=UTC).timestamp()) * 1_000_000
PREFIX_END_US = SAMPLE_US + 240_000_000
MARKETS = {
    "coin": ("binance-delivery", "BTCUSD_PERP", "f534d92e8b89d3ec2a1ee20a4555f233daf74ed5ce32c7a1efdb835c49d3195d"),
    "linear": ("binance-futures", "BTCUSDT", "7b1b6640e163f7b7cf2ebae4a7624bd246147a4b6cd4cf90c993f8cb439224cf"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(url):
    request = Request(url, headers={"User-Agent": "historical-research/1.0"})
    return urlopen(request, timeout=25)


def archive(product, kind):
    venue, symbol, expected_liq = MARKETS[product]
    url = f"https://datasets.tardis.dev/v1/{venue}/{kind}/2021/06/01/{symbol}.csv.gz"
    with fetch(url) as response:
        if kind == "liquidations":
            blob = response.read()
            assert sha(blob) == expected_liq
            return f"{product}-{kind}.csv.gz", blob, {"url": url, "sha256": expected_liq, "full_day": True}
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        with gzip.GzipFile(fileobj=response) as compressed:
            reader = csv.reader(io.TextIOWrapper(compressed, encoding="utf-8", newline=""))
            header = next(reader)
            assert header[:4] == ["exchange", "symbol", "timestamp", "local_timestamp"]
            writer.writerow(header)
            count = 0
            previous = SAMPLE_US
            for row in reader:
                assert row[:2] == [venue, symbol]
                arrival = int(row[3])
                assert arrival >= previous
                if arrival > PREFIX_END_US:
                    break
                writer.writerow(row)
                previous = arrival
                count += 1
            else:
                raise AssertionError("input stream ended before prefix boundary")
        assert count > 0
        blob = output.getvalue().encode()
        return f"{product}-{kind}.csv", blob, {"url": url, "sha256": sha(blob), "rows": count, "end_us": PREFIX_END_US}


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with fetch(SOURCE) as response:
        source = response.read()
    assert sha(source) == SOURCE_SHA
    (folder / "4756.md").write_bytes(source)
    with fetch(PUBLISHER) as response:
        (folder / "fmz-323894.html").write_bytes(response.read())
    manifest = {}
    jobs = [(market, kind) for market in MARKETS for kind in ("liquidations", "quotes", "trades")]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, data, receipt in pool.map(lambda job: archive(*job), jobs):
            (folder / name).write_bytes(data)
            manifest[name] = receipt
            print(name, len(data), receipt["sha256"], flush=True)
    manifest_data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (folder / "archive-manifest.json").write_bytes(manifest_data)
    print("archive-manifest", sha(manifest_data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    main(parser.parse_args().folder)
