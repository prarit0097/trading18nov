from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

folder = Path(__file__).resolve().parent
prefix = "https://web.archive.org/web/"
targets = {
    "order-apr": prefix + "20150406004320id_/https://796.com/weeklyFutures/buy",
    "documentation-apr": prefix + "20150316234750id_/https://796.com/other/apiV3.html",
    "order-topic": "https://bitcointalk.org/index.php?topic=584078.0",
    "order-apr-replay": prefix + "20150406004320if_/https://796.com/weeklyFutures/buy",
    "weekly-diagram": prefix + "20150316221337id_/https://796.com/images/theme/zh-cn/images/help/dpl_weeklyfutures.png",
    "mdc-policy": prefix + "20150316221337if_/https://796.com/help/mdc.html",
    "mdc-exact-raw": prefix + "20150317040630id_/https://796.com/help/mdc.html",
    "mdc-exact-replayed": prefix + "20150317040630/https://796.com/help/mdc.html",
    "bnc-policy": prefix + "20150316221337if_/https://796.com/help/bncindex.html",
    "venue-bnc-records": prefix + "20150316224448id_/https://796.com/help/BraveNewCoin_BTC_Index_Historical_Records",
    "venue-bnc-records-replayed": prefix + "20150316224448if_/https://796.com/help/BraveNewCoin_BTC_Index_Historical_Records",
    "venue-bnc-records-apr": prefix + "20150405175703id_/https://796.com/help/BraveNewCoin_BTC_Index_Historical_Records",
    "venue-bnc-records-apr-replayed": prefix + "20150405175703if_/https://796.com/help/BraveNewCoin_BTC_Index_Historical_Records",
}
for name, path in (
    ("bnc-history", "api.bravenewcoin.com/ticker/bnc_ticker_btc_data.json"),
    ("bnc-current", "api.bravenewcoin.com/ticker/bnc_ticker_btc.json"),
):
    targets[name + "-index"] = "https://web.archive.org/cdx/search/cdx?" + urlencode(
        {"url": path, "output": "json", "from": 2014, "to": 2015, "filter": "statuscode:200"}
    )
for date in ("20140917060313", "20150112021851", "20150217164747",
             "20150511222252", "20150526182752"):
    port = ":80" if date in ("20150112021851", "20150217164747", "20150511222252") else ""
    origin = "http://api.bravenewcoin.com" + port + "/ticker/bnc_ticker_btc_data.json"
    for modifier in ("id_", "if_"):
        name = "bnc-history-" + date + "-" + modifier
        targets[name] = prefix + date + modifier + "/" + origin
for name, path in (
    ("price-band", "help/help_bitcoins_futures_dynamic_price_limit.html"),
    ("execution", "help/help_bitcoins_order_Type_Delayed_Reconciliation"),
    ("order-entry", "weeklyFutures/buy"),
    ("weekly-diagram", "images/theme/zh-cn/images/help/dpl_weeklyfutures.png"),
    ("mdc-policy", "help/mdc.html"),
    ("bnc-policy", "help/bncindex.html"),
    ("venue-bnc-records", "help/BraveNewCoin_BTC_Index_Historical_Records"),
):
    origin = "https://796.com/" + path
    targets[name + "-index"] = "https://web.archive.org/cdx/search/cdx?" + urlencode(
        {"url": origin, "output": "json", "from": 2013, "to": 2016, "filter": "statuscode:200"}
    )
    for date in ("20140829", "20150316", "20150406"):
        targets[name + "-available-" + date] = "https://archive.org/wayback/available?" + urlencode(
            {"url": origin, "timestamp": date}
        )
    if name == "price-band":
        for date in ("20140829", "20150316", "20150406"):
            targets[name + "-replay-" + date] = prefix + date + "id_/" + origin

def fetch(item):
    name, url = item
    receipt = {"url": url}
    existing = previous.get(name)
    if existing and existing.get("status") == 200 and existing.get("url") == url:
        return name, existing
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        try:
            response = urlopen(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            content = response.read(1_000_000)
            (folder / (name + ".body")).write_bytes(content)
            receipt.update(status=response.code, final_url=response.url, bytes=len(content),
                           sha256=sha256(content).hexdigest())
            if name.endswith("-index") or "-available-" in name:
                try:
                    receipt["archive_index_payload"] = json.loads(content)
                except ValueError:
                    pass
    except OSError as error:
        receipt["error"] = str(error)
    return name, receipt

receipt_file = folder / "796-round126-source-receipts.json"
previous = json.loads(receipt_file.read_text(encoding="utf-8")) if receipt_file.exists() else {}
with ThreadPoolExecutor(max_workers=5) as pool:
    receipts = dict(pool.map(fetch, targets.items()))
receipt_file.write_text(
    json.dumps(receipts, indent=2) + "\n", encoding="utf-8"
)
for key, receipt in receipts.items():
    print(key, receipt.get("status"), receipt.get("bytes"), receipt.get("final_url"), receipt.get("error", ""))

