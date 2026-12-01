"""Probe only Binance's public archive and official announcements."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html.parser import HTMLParser
import csv
from io import BytesIO, TextIOWrapper
import json
from zipfile import ZipFile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

OUT = Path(__file__).with_name("official-receipts.json")
STORAGE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
ARCHIVE = "https://data.binance.vision/"
CMS = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query?articleCode="
DOCS = {
    "vip_notice": "88ee9834fef947de96e01b77e888414e",
    "btc_tick": "81e6795b0bae49828cbd52479094a987",
    "notional_rules": "1d762daf60dd417f9d8a05d44b06a25c",
    "prior_min_notional": "e4384cba297a4bd2a154be644d5d76f9",
    "busd_notice": "f04be598f6c649c9add60b7d24e3f391",
}

def get(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": "historical-research/1.0"}), timeout=12) as response:
            return {"url": url, "status": response.status}, response.read()
    except HTTPError as error:
        return {"url": url, "status": error.code}, b""
    except (OSError, URLError) as error:
        return {"url": url, "status": type(error).__name__}, b""

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())

def binance_text(body):
    if body.startswith("{"):
        def texts(node):
            if node.get("node") == "text" and node["text"].strip():
                yield node["text"].strip()
            for child in node.get("child", []):
                yield from texts(child)
        return list(texts(json.loads(body)))
    parser = VisibleText()
    parser.feed(body)
    return parser.parts

def describe(item):
    label, url = item
    result, raw = get(url)
    if raw:
        result["sha256"] = sha256(raw).hexdigest()
        if label in DOCS:
            doc = json.loads(raw)["data"]
            if doc is None:
                return label, result
            parts = binance_text(doc["body"])
            if label in ("vip_notice", "busd_notice"):
                keys = {"regular user", "regular users", "vip 0", "0.040%", "0.0400%", "usdⓢ-m futures"}
                excerpt = {n for i, p in enumerate(parts) if p.lower() in keys for n in range(max(0, i-3), min(i+9, len(parts)))}
            else:
                excerpt = {n for i, p in enumerate(parts) if "minimum notional" in p.lower() or "BTCUSDT" in p or "ETHUSDT" in p for n in range(max(0, i-2), min(i+6, len(parts)))}
            result.update(title=doc["title"], publish_ms=doc["publishDate"], excerpt_parts=[parts[i] for i in sorted(excerpt)])
        elif label.startswith("list:"):
            listing = ElementTree.fromstring(raw)
            result["returned_keys"] = [node.text for node in listing.findall(".//{*}Contents/{*}Key")][:3]
        elif "fundingRate" in url:
            result["checksum_line"] = raw.decode().strip()
            archive, zipped = get(url.removesuffix(".CHECKSUM"))
            assert sha256(zipped).hexdigest() == result["checksum_line"].split()[0]
            with ZipFile(BytesIO(zipped)) as file:
                with file.open(file.namelist()[0]) as reader:
                    records = list(csv.DictReader(TextIOWrapper(reader, encoding="ascii")))
            result["archive"] = archive
            result["records_near_replay"] = [row for row in records if 1655136000000 <= int(row["calc_time"]) <= 1655193601000]
    return label, result

def main():
    jobs = {key: CMS + value for key, value in DOCS.items()}
    for market in ("BTCUSDT", "ETHUSDT"):
        for interval, date in (("daily", "2022-06-14"), ("monthly", "2022-06")):
            for kind in ("bookTicker", "bookDepth"):
                stem = f"data/futures/um/{interval}/{kind}/{market}/"
                jobs[f"exact:{interval}:{kind}:{market}"] = ARCHIVE + stem + f"{market}-{kind}-{date}.zip.CHECKSUM"
                jobs[f"list:{interval}:{kind}:{market}"] = STORAGE + "?" + urlencode({"prefix":stem, "max-keys":"3"})
        stem = f"data/futures/um/monthly/fundingRate/{market}/{market}-fundingRate-2022-06.zip"
        jobs[f"funding:{market}"] = ARCHIVE + stem + ".CHECKSUM"
    with ThreadPoolExecutor(max_workers=8) as pool:
        output = dict(pool.map(describe, jobs.items()))
    OUT.write_text(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    for key, receipt in sorted(output.items()):
        print(key, receipt["status"], receipt.get("returned_keys", receipt.get("checksum_line", "-")))

if __name__ == "__main__":
    main()
