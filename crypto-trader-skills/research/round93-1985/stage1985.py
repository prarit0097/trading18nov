import argparse
import json
from pathlib import Path
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path.cwd()
AUTHOR = "https://www.tradingview.com/script/Yal3QxFW-Super-Trend-2-MACD/"
KRAKEN = "https://api.kraken.com/0/public/Trades"
BINANCE = "https://data.binance.vision/data/futures/um/daily/aggTrades/"


def get(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 Research replay"})
    with urlopen(req, timeout=70) as response:
        return response.read()


def fetch(overwrite):
    def stage(file, url):
        file = ROOT / file
        if overwrite or not file.exists():
            file.write_bytes(get(url))

    stage("author1985.html", AUTHOR)
    for market, day in (("ETHUSDT", "2024-02-01"), ("BTCUSDT", "2024-02-03")):
        name = f"{market}-aggTrades-{day}.zip"
        for suffix in ("", ".CHECKSUM"):
            stage(name + suffix, f"{BINANCE}{market}/{name}{suffix}")

    for hour in (1483372800, 1483635600, 1528858800, 1529852400):
        url = f"{KRAKEN}?" + urlencode({"pair": "ETHUSD", "since": hour * 10**9 - 1, "count": 1000})
        stage(f"kraken-{hour}.json", url)
        sleep(1.2)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--refresh", action="store_true")
    fetch(args.parse_args().refresh)
