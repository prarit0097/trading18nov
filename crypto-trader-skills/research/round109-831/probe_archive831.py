from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
MAY = 1683618972
APRIL = 1682899199
plans = {
    "notice-screenshot": ("https://i.redd.it/s50nhuiwdmya1.png", {}),
    "notice-zh": ("https://announcement.coinex.com/hc/zh-tw/articles/15377235225748", {}),
    "notice-official-api": ("https://coinex-announcement.zendesk.com/api/v2/help_center/zh-tw/articles/15377235225748.json", {}),
    "notice-official-new": ("https://www.coinex.com/en/announcements/detail/15377235225748", {}),
    "tv-target": ("https://www.tradingview.com/symbols/COINEX-ETHBCH/", {}),
    "tv-control": ("https://www.tradingview.com/symbols/COINEX-ETHBTC/", {}),
}
for symbol in ("ETH", "BTC", "CET", "DASH", "EOS", "LTC", "XRP"):
    plans[f"kaiko-{symbol.lower()}-bch-catalog"] = (
        "https://instruments.kaiko.com/api/v1/instruments",
        {"limit": 200, "offset": 0, "include_total": "false", "base_asset": symbol.lower(), "quote_asset": "bch", "class": "spot"},
    )
for label, base, quote, cutoff in (
    ("ethbch-warmup", "ETH", "BCH", APRIL),
    ("ethbch-overlap", "ETH", "BCH", MAY),
    ("btcbch-overlap", "BTC", "BCH", MAY),
    ("btccontrol-april", "BTC", "USDT", APRIL),
    ("ethbtccontrol-april", "ETH", "BTC", APRIL),
):
    plans[f"cc-{label}"] = (
        "https://min-api.cryptocompare.com/data/v2/histohour",
        {"fsym": base, "tsym": quote, "e": "CoinEx", "tryConversion": "false", "toTs": cutoff, "limit": 256},
    )

def fetch(item):
    key, (url, params) = item
    try:
        response = requests.get(url, params=params, timeout=(5, 8))
    except requests.RequestException as error:
        return key, {"url": url, "params": params, "error": type(error).__name__}
    filename = key + (".png" if key == "notice-screenshot" else ".body")
    (ROOT / filename).write_bytes(response.content)
    record = {"url": response.request.url, "resolved_url": response.url, "http": response.status_code,
              "bytes": len(response.content), "sha256": sha256(response.content).hexdigest(), "file": filename}
    try:
        body = response.json()
    except ValueError:
        return key, record
    if key.startswith("cc-"):
        values = (body.get("Data") or {}).get("Data", [])
        positive = [row for row in values if row["volumefrom"] > 0 and row["volumeto"] > 0 and row["close"] > 0]
        record.update(response=body.get("Response"), message=body.get("Message"), rows=len(values), positive=len(positive),
                      first_trade_bar=(positive[0] if positive else None), last_trade_bar=(positive[-1] if positive else None))
    if key.startswith("kaiko-"):
        record["coinex"] = [line for line in body.get("data", []) if line["exchange_code"] == "cnex"]
    return key, record

with ThreadPoolExecutor(max_workers=12) as pool:
    receipts = dict(pool.map(fetch, plans.items()))
encoded = (json.dumps(receipts, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
(ROOT / "archive-probe-results.json").write_bytes(encoded)
print("archive-probe-results.json", sha256(encoded).hexdigest())
for key, row in receipts.items():
    print(key, row.get("http"), row.get("rows"), row.get("positive"), row.get("message"), row.get("coinex"), row.get("error"))
