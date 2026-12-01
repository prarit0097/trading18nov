from concurrent.futures import ThreadPoolExecutor
from gzip import open as gzip_open
from hashlib import sha256
from pathlib import Path
import csv
import json
import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "archive"
DATA.mkdir(exist_ok=True)
TARGETS = ("BTC-USD-191101", "ETH-USD-191101", "BTC-USD-191108", "ETH-USD-191108")
BOUND = 1572595200000000

def download(symbol):
    url = "https://datasets.tardis.dev/v1/okex-futures/trades/2019/11/01/" + symbol + ".csv.gz"
    path = DATA / (symbol + "-normalized-trades.csv.gz")
    count = 0
    with requests.get(url, timeout=(12, 30), stream=True) as response, path.open("wb") as target:
        response.raise_for_status()
        for chunk in response.iter_content(524288):
            count += len(chunk)
            assert count < 15_000_000
            target.write(chunk)
    return url, path, count

def profile(symbol):
    url, path, length = download(symbol)
    rows = 0
    old = symbol.endswith("191101")
    boundary = []
    last = None
    with gzip_open(path, mode="rt", encoding="utf-8", newline="") as f:
        for line in csv.DictReader(f):
            row_time = int(line["timestamp"])
            receive_time = int(line["local_timestamp"])
            assert line["symbol"] == symbol
            if abs(row_time - BOUND) <= 2_000_000:
                boundary.append(line)
            if not last or row_time > int(last["timestamp"]):
                last = line
            rows += 1
    if old:
        assert int(last["timestamp"]) < BOUND + 1_000_000
    return symbol, {
        "url": url, "file": path.name, "bytes": length, "sha256": sha256(path.read_bytes()).hexdigest(),
        "rows": rows, "trades_near_boundary_2sec": boundary, "last_event_by_exchange_time": last,
    }

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = dict(pool.map(profile, TARGETS))
    (ROOT / "normalized642.json").write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf8")
    for market, row in receipts.items():
        print(market, row["rows"], row["last_event_by_exchange_time"], "boundary", len(row["trades_near_boundary_2sec"]))
