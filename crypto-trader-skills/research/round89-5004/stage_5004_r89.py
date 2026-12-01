from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote
import json
import requests

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
A.mkdir(exist_ok=True)
SOURCE_BRANCH = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
NAME = quote("移动平均envelop通道趋势跟踪策略Moving-Average-Envelop-Channel-Trend-Following-Strategy.md")
FMZ = "https://www.fmz.com"
STRATEGY = FMZ + "/strategy/433004"
IMAGE = FMZ + "/upload/asset/13ab3fc99751525f15f.png"
MARKET = "https://data.binance.vision/data/futures/um/monthly/"
SOURCES = {
    "source5004.md": "https://raw.githubusercontent.com/fmzquant/strategies/" + SOURCE_BRANCH + "/" + NAME,
    "publisher433004.html": STRATEGY,
    "publisher-cover.png": IMAGE,
    "publisher-resized.png": IMAGE + "?width=1300",
    "pine-doc-en.html": FMZ + "/doc/9293",
    "pine-doc-zh.html": FMZ + "/doc/9315",
    "pine-local-engine.html": FMZ + "/user-guide/backtesting-system/local-backtesting-engine",
    "configuration.html": FMZ + "/user-guide/backtesting-system/backtest-configuration-and-saving",
    "results-doc.html": FMZ + "/user-guide/backtesting-system/reading-backtest-results",
    "entrypoint.html": FMZ + "/m/copy-strategy/433004",
    "author-v1.html": "https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/",
    "author-v3.html": "https://www.tradingview.com/script/KvzIOabT-hatiko-envelopes-v3/",
    "fmz-tick-algorithm.html": FMZ + "/bbs-topic/9127",
    "fmz-funding-mechanism.html": FMZ + "/bbs-topic/10145",
    "fmz-matching.html": FMZ + "/user-guide/backtesting-system/backtest-modes-and-order-matching",
    "tradingview-pine-v4-strategies.html": "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
    "binance-fees.html": "https://www.binance.com/en-AU/support/faq/detail/360033544231",
}
for revision in range(1, 7):
    SOURCES[f"author-v1-rev-{revision}.json"] = (
        "https://pine-facade.tradingview.com/pine-facade/get/PUB%3BAeasNCettsee6r8mU3I7cLul8jpdbUxc/"
        + str(revision)
    )
for symbol in ("BTCUSDT", "ETHUSDT"):
    SOURCES[f"{symbol}-funding-rest.json"] = (
        "https://fapi.binance.com/fapi/v1/fundingRate?symbol=" + symbol
        + "&startTime=1697990400000&endTime=1700582399999&limit=1000"
    )
    for month in ("2023-10", "2023-11"):
        for part, interval in (("klines", "1m"), ("klines", "15m"), ("klines", "1h"), ("fundingRate", None), ("markPriceKlines", "1h")):
            name = "-".join((symbol, interval or part, month)) + ".zip"
            url = MARKET + part + "/" + symbol + "/" + (interval + "/" if interval else "") + name
            if part == "markPriceKlines":
                name = "mark-" + name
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
    (ROOT / "downloads5004.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
