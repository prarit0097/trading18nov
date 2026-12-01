from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import json
import requests

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
A.mkdir(exist_ok=True)
SOURCE_BRANCH = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
NAME = "%E5%9F%BA%E4%BA%8ERSI%E5%92%8CSuperTrend%E7%9A%84%E5%8F%8C%E5%90%91%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5RSI-and-SuperTrend-Based-Dual-Direction-Trading-Strategy.md"
FMZ = "https://www.fmz.com"
STRATEGY = FMZ + "/strategy/430974"
IMAGE = FMZ + "/upload/asset/18285e488624cd6f8d5.png"
MARKET = "https://data.binance.vision/data/futures/um/monthly/"
SOURCES = {
    "source2823.md": "https://raw.githubusercontent.com/fmzquant/strategies/" + SOURCE_BRANCH + "/" + NAME,
    "publisher430974.html": STRATEGY,
    "publisher-cover.png": IMAGE,
    "publisher-resized.png": IMAGE + "?width=1300",
    "pine-doc-en.html": FMZ + "/doc/9293",
    "pine-doc-zh.html": FMZ + "/doc/9315",
    "pine-local-engine.html": FMZ + "/user-guide/backtesting-system/local-backtesting-engine",
    "configuration.html": FMZ + "/user-guide/backtesting-system/backtest-configuration-and-saving",
    "results-doc.html": FMZ + "/user-guide/backtesting-system/reading-backtest-results",
    "entrypoint.html": FMZ + "/m/copy-strategy/430974",
}
for symbol in ("BTCUSDT", "ETHUSDT"):
    for month in ("2022-12", *(f"2023-{m:02d}" for m in range(1, 12))):
        for part, interval in (("klines", "1d"), ("klines", "1h")):
            name = "-".join((symbol, interval or part, month)) + ".zip"
            url = MARKET + part + "/" + symbol + "/" + (interval + "/" if interval else "") + name
            SOURCES[name] = url
            SOURCES[name + ".CHECKSUM"] = url + ".CHECKSUM"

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
    (ROOT / "downloads2823.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
