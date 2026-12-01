from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import sys
import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "archive"
DATA.mkdir(exist_ok=True)
JOBS = {}
FUT = ["BTC-USD-191101", "BTC-USD-191108", "ETH-USD-191101", "ETH-USD-191108"]
INDEX = ["BTC-USD", "ETH-USD"]
DAY = "2019-11-01"
for venue, markets, channels in (
    ("okex-futures", FUT, ["futures/ticker", "futures/trade", "futures/depth", "futures/mark_price"]),
    ("okex-futures", INDEX, ["index/ticker"]),
    ("okex", ["BTC-USDT", "ETH-USDT"], ["spot/ticker", "spot/trade", "spot/depth"]),
):
    name = "index" if markets == INDEX else venue
    for minute in (450, 470, 478, 479, 480, 481, 485):
        JOBS[f"tardis-{name}-{minute}"] = (
            f"https://api.tardis.dev/v1/data-feeds/{venue}",
            {"from": DAY, "offset": minute, "filters": json.dumps(
                [{"channel": ch, "symbols": markets} for ch in channels]
            )},
        )
for family in INDEX:
    for label, after in (("recent", None), ("2019", "1572595260000")):
        params = {"instType": "FUTURES", "instFamily": family, "limit": "5"}
        if after is not None:
            params["after"] = after
        JOBS[f"okx-delivery-{family}-{label}"] = (
            "https://www.okx.com/api/v5/public/delivery-exercise-history", params
        )
for year_index in (
    "2019-09", "2019-13", "2019-18", "2019-22", "2019-26", "2019-30", "2019-35",
    "2019-39", "2019-43", "2019-47", "2019-51", "2020-05",
):
    for label, route in (
        ("direct", "api.coinmarketcap.com/v2/ticker/825*"),
        ("listing", "api.coinmarketcap.com/v2/ticker/"),
    ):
        JOBS[f"cc-{year_index}-{label}"] = (
            f"https://index.commoncrawl.org/CC-MAIN-{year_index}-index",
            {"url": route, "output": "json"},
        )
start, end = (int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
              for day in ("2019-11-01", "2019-11-02"))
for label, range_param, has_dates in (
    ("no-range-explicit", None, True), ("all-explicit", "ALL", True),
    ("custom-explicit", "CUSTOM", True), ("one-day-explicit", "1D", True),
):
    params = {"id": 825, "convertId": 2781}
    if has_dates:
        params |= {"timeStart": start, "timeEnd": end}
    if range_param:
        params["range"] = range_param
    JOBS[f"cmc-chart-{label}"] = (
        "https://api.coinmarketcap.com/data-api/v3/cryptocurrency/detail/chart", params
    )

def download(item):
    name, (url, params) = item
    try:
        with requests.get(url, params=params, timeout=(10, 25), stream=True) as response:
            data = response.raw.read(16_000_000, decode_content=True)
            if len(data) == 16_000_000:
                raise ValueError("archive limit")
            (DATA / (name + ".body")).write_bytes(data)
            return name, {
                "url": response.url, "status": response.status_code, "sha256": sha256(data).hexdigest(),
                "bytes": len(data), "head": data[:120].decode("utf-8", "replace"),
                "date": response.headers.get("date"), "type": response.headers.get("content-type"),
            }
    except (OSError, ValueError, requests.RequestException) as error:
        return name, {"url": url, "error": type(error).__name__, "details": str(error)}

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=6) as pool:
        selected = {name: job for name, job in JOBS.items() if name.startswith("tardis-")} if "--wire-only" in sys.argv else JOBS
        manifest = dict(pool.map(download, selected.items()))
    (ROOT / "archive642.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for name, row in manifest.items():
        print(name, row.get("status"), row.get("bytes"), row.get("head", row.get("details", ""))[:60])
