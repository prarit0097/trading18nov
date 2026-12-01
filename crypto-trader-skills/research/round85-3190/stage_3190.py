from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import json
import requests

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
A.mkdir(exist_ok=True)
SOURCE_BRANCH = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
NAME = "%E5%9F%BA%E4%BA%8E%E5%8F%98%E5%8C%96%E7%8E%87%E7%9A%84%E9%87%8F%E5%8C%96%E7%AD%96%E7%95%A5Rate-of-Change-Quantitative-Strategy.md"
FMZ = "https://www.fmz.com"
STRATEGY = FMZ + "/strategy/435134"
IMAGE = FMZ + "/upload/asset/123ee9b038b01666b0d.png"
MARKET = "https://data.binance.vision/data/futures/um/monthly/"
SOURCES = {
    "source3190.md": "https://raw.githubusercontent.com/fmzquant/strategies/" + SOURCE_BRANCH + "/" + NAME,
    "publisher435134.html": STRATEGY,
    "publisher-cover.png": IMAGE,
    "publisher-resized.png": IMAGE + "?width=1300",
    "pine-doc-en.html": FMZ + "/doc/9293",
    "pine-doc-zh.html": FMZ + "/doc/9315",
    "pine-local-engine.html": FMZ + "/user-guide/backtesting-system/local-backtesting-engine",
    "configuration.html": FMZ + "/user-guide/backtesting-system/backtest-configuration-and-saving",
    "results-doc.html": FMZ + "/user-guide/backtesting-system/reading-backtest-results",
    "entrypoint.html": FMZ + "/m/copy-strategy/435134",
    "funding-rest3190.json": "https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=1686787200000&endTime=1702224060000&limit=1000",
}
def add_archive(symbol, part, interval, month):
    name = "-".join((symbol, interval or part, month)) + ".zip"
    url = MARKET + part + "/" + symbol + "/" + (interval + "/" if interval else "") + name
    prefix = "" if part == "klines" or not interval else part + "-"
    SOURCES[prefix + name] = url
    SOURCES[prefix + name + ".CHECKSUM"] = url + ".CHECKSUM"


for symbol in ("BTCUSDT", "ETHUSDT"):
    for month in ("2021-12", *(f"{y}-{m:02d}" for y in (2022, 2023) for m in range(1, 13))):
        add_archive(symbol, "klines", "1d", month)
    for month in (f"2023-{m:02d}" for m in range(6, 13)):
        add_archive(symbol, "klines", "1h", month)
        if symbol == "BTCUSDT":
            add_archive(symbol, "markPriceKlines", "1h", month)
            add_archive(symbol, "fundingRate", None, month)



def download(pair):
    name, url = pair
    with requests.get(url, timeout=(12, 24), stream=True) as response:
        data = response.raw.read(7_000_000, decode_content=True)
        assert len(data) < 7_000_000
        if name != "entrypoint.html":
            response.raise_for_status()
        (A / name).write_bytes(data)
        return name, {
            "url": url, "final_url": response.url, "status": response.status_code,
            "length": len(data), "sha256": sha256(data).hexdigest(),
        }

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=8) as pool:
        manifest = dict(pool.map(download, SOURCES.items()))
    for name, receipt in manifest.items():
        print(name, receipt["status"], receipt["length"])
        if name.endswith(".zip"):
            assert (A / (name + ".CHECKSUM")).read_text().split()[0] == receipt["sha256"]
    (ROOT / "downloads3190.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
