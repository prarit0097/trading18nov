from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
API = "https://data-api.coindesk.com/spot/v1/historical/hours"
CUTOFF = 1682899199
plans = {
    "platform-cessation": ("https://www.coinex.com/en/announcements/detail/53539656293908", {}),
    "tv-canonical-ethbch": ("https://www.tradingview.com/symbols/ETHBCH/technicals/", {"exchange": "COINEX"}),
    "tv-canonical-ethbtc": ("https://www.tradingview.com/symbols/ETHBTC/technicals/", {"exchange": "COINEX"}),
    "cd-ethbch": (API, {"market": "coinex", "instrument": "ETH-BCH", "to_ts": CUTOFF, "limit": 256}),
    "cd-ethbtc": (API, {"market": "coinex", "instrument": "ETH-BTC", "to_ts": CUTOFF, "limit": 256}),
    "cd-btcusd-coinbase": (API, {"market": "coinbase", "instrument": "BTC-USD", "to_ts": CUTOFF, "limit": 256}),
    "cd-docs": ("https://developers.coindesk.com/documentation/data-api/spot_v1_historical_hours", {}),
}

def fetch(item):
    name, (url, params) = item
    try:
        response = requests.get(url, params=params, timeout=(5, 8))
    except requests.RequestException as error:
        return name, {"url": url, "params": params, "error": type(error).__name__}
    content = response.content
    filename = name + ".body"
    (ROOT / filename).write_bytes(content)
    result = {"url": response.request.url, "final_url": response.url, "http": response.status_code,
              "bytes": len(content), "sha256": sha256(content).hexdigest(), "file": filename}
    if url == API:
        body = response.json()
        result.update(rows=len(body.get("Data") or []), error_message=(body.get("Err") or {}).get("message"))
        if body.get("Data") and isinstance(body["Data"], list):
            result["positive_native_rows"] = sum(
                row.get("MARKET") == params["market"] and row.get("INSTRUMENT") == params["instrument"]
                and row.get("VOLUME", 0) > 0 and row.get("CLOSE", 0) > 0
                for row in body["Data"]
            )
    return name, result

with ThreadPoolExecutor(max_workers=len(plans)) as pool:
    receipts = dict(pool.map(fetch, plans.items()))
encoded = (json.dumps(receipts, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
(ROOT / "provider-check-results.json").write_bytes(encoded)
print("provider-check-results.json", sha256(encoded).hexdigest())
print(json.dumps(receipts, indent=2))
