import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen

ROOT = Path.cwd()
PUBLIC = ROOT / "public"
BASE = "https://data.binance.vision/data/futures/um/"
MARKETS = ("BTCUSDT", "ETHUSDT")
DATES = tuple(f"{y}-{m:02d}" for y in (2022, 2023) for m in range(1, 13) if (y, m) >= (2022, 5))


def url_for(market, kind, interval, date, series):
    name = f"{market}-{interval}-{date}.zip"
    tail = f"{kind}/{market}/" + (f"{interval}/" if kind != "fundingRate" else "") + name
    return f"{kind}-{name}", f"{BASE}{series}/{tail}"


def get(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=50) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            sleep(1 + attempt)


def stage(task):
    name, url = task
    path = PUBLIC / name
    checksum = PUBLIC / (name + ".CHECKSUM")
    if not checksum.exists():
        checksum.write_bytes(get(url + ".CHECKSUM"))
    expected = checksum.read_text(encoding="utf-8").split()[0]
    if not path.exists():
        data = get(url)
        assert hashlib.sha256(data).hexdigest() == expected
        path.write_bytes(data)
    else:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    return name, {"url": url, "sha256": expected}


def tasks(args):
    for market in MARKETS:
        for month in DATES:
            if args.minute_only:
                if month >= "2022-12":
                    yield url_for(market, "klines", "1m", month, "monthly")
                continue
            for interval in ("1h", "5m", "1d"):
                yield url_for(market, "klines", interval, month, "monthly")
            if month >= "2022-12":
                for kind, interval in (("markPriceKlines", "1h"), ("fundingRate", "fundingRate")):
                    yield url_for(market, kind, interval, month, "monthly")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--minute-only", action="store_true")
    args = p.parse_args()
    PUBLIC.mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        receipts = dict(pool.map(stage, tasks(args)))
    filename = "minute5211.json" if args.minute_only else "archives5211.json"
    (ROOT / filename).write_text(json.dumps(receipts, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(len(receipts), "archived monthly inputs verified")
