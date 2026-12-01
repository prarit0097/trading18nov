from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
FILES = ROOT / "tapes"
DATA = "https://data.binance.vision/data/futures/um/daily/"


def fetch(record):
    market, part, date = record
    filename = f"{market}-{part}-{date}.zip"
    url = DATA + f"{part}/{market}/{filename}"
    check = requests.get(url + ".CHECKSUM", timeout=30)
    check.raise_for_status()
    expected = check.text.strip().split()[0]
    path = FILES / filename
    hasher = sha256()
    if path.exists():
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(2**20), b""):
                hasher.update(chunk)
        assert hasher.hexdigest() == expected
    else:
        partial = path.with_suffix(".part")
        with requests.get(url, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            with partial.open("wb") as handle:
                for chunk in response.iter_content(2**20):
                    handle.write(chunk)
                    hasher.update(chunk)
        assert hasher.hexdigest() == expected
        partial.replace(path)
    receipt = {"market": market, "part": part, "date": date, "bytes": path.stat().st_size,
               "sha256": expected, "url": url, "checksum": url + ".CHECKSUM"}
    print(filename, path.stat().st_size, expected, flush=True)
    return filename, receipt


def main():
    parser = ArgumentParser()
    parser.add_argument("part", choices=["aggTrades", "bookTicker"])
    parser.add_argument("dates", nargs="+")
    parser.add_argument("--market", choices=["BTCUSDT", "ETHUSDT", "both"], default="both")
    args = parser.parse_args()
    FILES.mkdir(exist_ok=True)
    markets = ["BTCUSDT", "ETHUSDT"] if args.market == "both" else [args.market]
    asks = [(market, args.part, date) for market in markets for date in args.dates]
    manifest_file = ROOT / "tape_manifest.json"
    receipts = json.loads(manifest_file.read_bytes()) if manifest_file.exists() else {}
    with ThreadPoolExecutor(max_workers=4) as workers:
        receipts.update(dict(workers.map(fetch, asks)))
    manifest_file.write_bytes((json.dumps(receipts, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
