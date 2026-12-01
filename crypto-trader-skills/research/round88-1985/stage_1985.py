from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
FMZ = "https://www.fmz.com"
BINANCE = "https://data.binance.vision/data/futures/um/monthly"
TRADINGVIEW = "https://www.tradingview.com"
NAME = "%E5%8F%8C%E5%9D%87%E7%BA%BFSuperTrend%E9%87%8F%E5%8C%96%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5Dual-Moving-Average-Supertrend-Quantitative-Trading-Strategy.md"
SOURCES = {
    "source1985.md": "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/" + NAME,
    "publisher441065.html": FMZ + "/strategy/441065",
    "chart-1985.png": FMZ + "/upload/asset/df20367480981f1e97.png",
    "origin-kuldeep.html": TRADINGVIEW + "/script/Yal3QxFW-Super-Trend-2-MACD/",
    "origin-kuldeep-facade.json": "https://pine-facade.tradingview.com/pine-facade/get/PUB%3BDIBq8Eecp1NB1i26AwmhSL9NisieDuxi/1",
    "pine-open-merge-doc.html": TRADINGVIEW + "/pine-script-docs/v3/appendix/pine-version-3-migration-guide/",
    "synthetic-tick-algorithm.html": FMZ + "/bbs-topic/9127",
    "pine-doc.html": FMZ + "/doc/9293",
}


def archive(market, family, interval, month):
    name = f"{market}-{interval or family}-{month}.zip"
    url = f"{BINANCE}/{family}/{market}/" + (interval + "/" if interval else "") + name
    prefix = "mark-" if family == "markPriceKlines" else ""
    SOURCES[prefix + name] = url
    SOURCES[prefix + name + ".CHECKSUM"] = url + ".CHECKSUM"


for market in ("BTCUSDT", "ETHUSDT"):
    SOURCES[f"{market}-funding-rest1985.json"] = (
        f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={market}"
        "&startTime=1706371200000&endTime=1706976000000&limit=1000"
    )
    for month in ("2024-01", "2024-02"):
        for interval in ("1m", "5m", "2h"):
            archive(market, "klines", interval, month)
        archive(market, "markPriceKlines", "1h", month)
        archive(market, "fundingRate", None, month)


def retrieve(item):
    name, url = item
    with requests.get(url, timeout=(12, 25)) as response:
        response.raise_for_status()
        payload = response.content
    assert 0 < len(payload) < 12_000_000
    (PUBLIC / name).write_bytes(payload)
    return name, {"url": url, "sha256": sha256(payload).hexdigest()}


def main():
    PUBLIC.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as executor:
        output = dict(executor.map(retrieve, SOURCES.items()))
    for name, record in output.items():
        if name.endswith(".zip"):
            assert (PUBLIC / (name + ".CHECKSUM")).read_text().split()[0] == record["sha256"]
    (ROOT / "downloads1985.json").write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
    print(f"Received {len(output)} public artifacts.")


if __name__ == "__main__":
    main()
