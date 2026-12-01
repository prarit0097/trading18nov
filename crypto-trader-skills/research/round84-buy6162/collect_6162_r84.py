from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, urljoin, quote
from html import unescape
import json
import re
import requests
import sys

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
A.mkdir(exist_ok=True)
GUIDE = "help-center/article/How-to-Get-Started-With-Dual-Asset"
FAQ = "help-center/article/FAQ-Dual-Asset"
OFFERS = "earn/dual-asset-mining/"
BASE = "https://www.bybit.com/"
SOURCES = {}
for lang in ("en", "zh-TW", "ja-JP", "ko-KR", "ru-RU", "vi-VN", "id-ID", "es-ES", "pt-PT", "ar-AE",
             "fr-FR", "uk-UA", "tr-TR", "de-DE", "it-IT"):
    SOURCES["guide-" + lang + ".html"] = BASE + lang + "/" + GUIDE
for lang in ("en", "zh-TW", "ja-JP", "ru-RU", "vi-VN", "es-ES"):
    SOURCES["faq-" + lang + ".html"] = BASE + lang + "/" + FAQ
SOURCES |= {
    "guide-kz.html": "https://www.bybit.kz/en-KAZ/" + GUIDE,
    "guide-eu.html": "https://www.bybit.eu/en-EU/" + GUIDE,
    "guide-ge.html": "https://www.bybitgeorgia.ge/en-GE/" + GUIDE,
    "issuer-tax-shape.html": "https://bybit-exchange.github.io/docs/tax/explain",
    "issuer-position-shape.html": "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position",
    "issuer-order-shape.html": "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order",
    "issuer-product-shape.html": "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-info",
    "issuer-quote-shape.html": "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-quote",
    "issuer-product-2026-10.html": BASE + "en-GB/" + OFFERS,
    "issuer-current-terms.pdf": "https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf",
}
for i, path in enumerate((BASE + "en/" + OFFERS, BASE + "en-GB/" + OFFERS,
                          BASE + "zh-TW/" + OFFERS,
                          BASE + "en/" + GUIDE,
                          BASE + "zh-TW/" + GUIDE,
                          BASE + "en/" + FAQ,
                          "https://testnet.bybit.com/en/" + GUIDE)):
    SOURCES[f"archive-{i}-wayback-cdx.json"] = "https://web.archive.org/cdx/search/cdx?" + urlencode({
        "url": path, "from": "2022", "to": "20261126", "filter": "statuscode:200", "output": "json",
    })
for i, day in enumerate(("20261031", "20261126", "20261029")):
    SOURCES[f"archive-offer-{day}.json"] = "https://archive.org/wayback/available?" + urlencode({
        "url": BASE + "en/" + OFFERS, "timestamp": day,
    })
MARKET_DATES = ("2026-10-29", "2026-10-31", "2026-11-26")
for date in MARKET_DATES:
    for host in ("api.bybit.com", "api.bybitglobal.com"):
        start = int(datetime.fromisoformat(date+"T07:28:00+00:00").timestamp()) * 1000
        end = int(datetime.fromisoformat(date+"T08:02:00+00:00").timestamp()) * 1000 - 1
        name = f"btc-{date}-{host}.json"
        SOURCES[name] = f"https://{host}/v5/market/kline?" + urlencode(
            {"category": "spot", "symbol": "BTCUSDT", "interval": "1", "start": start, "end": end, "limit": 50}
        )

def take(item):
    name, url = item
    try:
        with requests.get(url, timeout=(8, 18), stream=True) as response:
            data = response.raw.read(6_000_000, decode_content=True)
            assert len(data) < 6_000_000
            (A / name).write_bytes(data)
            item = {"url": url, "final": response.url, "status": response.status_code,
                    "size": len(data), "sha256": sha256(data).hexdigest(), "type": response.headers.get("content-type")}
            if name.startswith("archive-") and response.ok:
                try:
                    parsed = json.loads(data or b"[]")
                    if isinstance(parsed, list):
                        item["captures"] = parsed[1:]
                    else:
                        item["captures"] = parsed.get("archived_snapshots") or {}
                except ValueError:
                    item["unparsed"] = True
            if name.startswith(("guide-", "faq-")) and (response.ok):
                body = unescape(data.decode("utf-8", errors="replace").replace("\\u002F", "/").replace("\\u0026", "&"))
                picks = re.findall(r'https?://[^\s"\'<>\\]+/(?:rtaImage\?|[^\s"\'<>\\]+\.(?:png|webp|jpe?g))[^\s"\'<>\\]*', body, flags=re.I)
                item["image_candidates"] = list(dict.fromkeys(
                    value for value in picks if any(t in value for t in (
                        "/help-center-svc/article/", "/cshelp/", "/helpcenter/", "/help-center/",
                        "/article/", "/rtaImage?", "/image/2026/", "/cbb/", "/file/",
                    ))
                ))
            if name.startswith("btc-") and response.ok:
                j = json.loads(data)
                item["data_rows"] = len(j.get("result", {}).get("list", []))
            return name, item
    except (OSError, ValueError, requests.RequestException) as error:
        return name, {"url": url, "error": type(error).__name__, "message": str(error)}

if __name__ == "__main__":
    use = {name: url for name, url in SOURCES.items() if not sys.argv[1:] or name.startswith(tuple(sys.argv[1:]))}
    with ThreadPoolExecutor(max_workers=8) as pool:
        report = dict(pool.map(take, use.items()))
    (ROOT / "probe-manifest.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
    for name, row in report.items():
        stat = row.get("captures", row.get("image_candidates", []))
        print(name, row.get("status", row.get("error")), row.get("size"), row.get("data_rows", len(stat)))
