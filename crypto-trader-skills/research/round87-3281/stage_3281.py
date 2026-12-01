from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import requests

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
FMZ = "https://www.fmz.com"
BINANCE = "https://data.binance.vision/data/futures/um/monthly"
TRADINGVIEW = "https://www.tradingview.com"
NAME = "%E5%9F%BA%E4%BA%8E%E5%A4%9A%E6%97%B6%E9%97%B4%E6%A1%86%E6%9E%B6%E8%B6%8B%E5%8A%BF%E8%B7%9F%E8%B8%AA%E7%AD%96%E7%95%A5Multi-Timeframe-Strategy.md"
SOURCES = {
    "source3281.md": "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/" + NAME,
    "publisher442089.html": FMZ + "/strategy/442089",
    "chart-3281.png": FMZ + "/upload/asset/1c8a90d884d702376f7.png",
    "tradingview-richg.html": TRADINGVIEW + "/script/qNWtyF7T-RichG-Easy-MTF-Strategy-v1-1/",
    "tradingview-old-richg.html": TRADINGVIEW + "/script/zeMUHHOD-RichG-Easy-MTF-Strategy/",
    "native-pine-doc.html": FMZ + "/doc/9293",
    "pine-open-merge-doc.html": TRADINGVIEW + "/pine-script-docs/v3/appendix/pine-version-3-migration-guide/",
}
MONTHS = (*(f"2023-{m:02d}" for m in range(2, 13)), *(f"2024-{m:02d}" for m in range(1, 4)))


def archive(market, family, interval, month):
    name = f"{market}-{interval or family}-{month}.zip"
    url = f"{BINANCE}/{family}/{market}/" + (interval + "/" if interval else "") + name
    prefix = "mark-" if family == "markPriceKlines" else ""
    SOURCES[prefix + name] = url
    SOURCES[prefix + name + ".CHECKSUM"] = url + ".CHECKSUM"


for market in ("BTCUSDT", "ETHUSDT"):
    for month in MONTHS:
        archive(market, "klines", "1d", month)
    for month in ("2024-01", "2024-02"):
        archive(market, "klines", "1h", month)
        archive(market, "klines", "15m", month)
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
    (ROOT / "downloads3281.json").write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
    print(f"Received {len(output)} public artifacts.")


if __name__ == "__main__":
    main()
