from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import re
import sys
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
MD = json.loads((ROOT / "probe-manifest.json").read_text(encoding="utf8"))
TARGET_KEYS = (
    "archive-0-wayback-cdx.json", "archive-1-wayback-cdx.json", "archive-2-wayback-cdx.json",
    "archive-3-wayback-cdx.json", "archive-4-wayback-cdx.json",
)
jobs = {}
for key in TARGET_KEYS:
    for record in MD[key].get("captures", []):
        stamp, target = record[1:3]
        jobs["capture-" + key.split("-")[1] + "-" + stamp + ".html"] = (stamp, target, record[5])
NEWSTRIKE = re.compile(r"targetPrice|buyLowPrice|yieldStartAt|settlementPrice|expireAt|annualizedYield|apyE8", re.I)
IMAGES = re.compile(r'https?://[^"\s<>\\]+/(?:[^"\s<>\\]+\.(?:png|webp|jpe?g)|rtaImage\?[^"\s<>\\]+)', re.I)
DATE = re.compile(r"20\d\d-\d\d-\d\d [\d:]{5,8}")

def inspect(job):
    name, (stamp, target, expected_cdx) = job
    address = f"https://web.archive.org/web/{stamp}id_/{target}"
    try:
        with requests.get(address, timeout=(8, 26), stream=True) as response:
            data = response.raw.read(6_000_000, decode_content=True)
            assert len(data) < 6_000_000
            (A / name).write_bytes(data)
            row = {"url": address, "final": response.url, "status": response.status_code, "sha256": sha256(data).hexdigest(),
                   "size": len(data), "cdx_base32_sha1": expected_cdx,
                   "memento_datetime": response.headers.get("memento-datetime"),
                   "archive_response": response.headers.get("x-archive-orig-date"),
                   "warc_original": target}
            if not response.ok:
                return name, row
            txt = data.decode("utf-8", errors="replace")
            found = list(NEWSTRIKE.finditer(txt))
            row["field_matches"] = len(found)
            row["field_samples"] = [txt[m.start():m.start()+165] for m in found[:16]]
            html = BeautifulSoup(txt, "html.parser")
            script = html.find("script", id="__NEXT_DATA__")
            if script and script.string:
                embedded = json.loads(str(script.string))
                row["next_data_keys"] = list(embedded.get("props", {}).get("pageProps", {}))
            all_text = html.get_text(" ", strip=True)
            row["visible_dates"] = DATE.findall(all_text)[:24]
            row["visible_excerpt"] = all_text[:260]
            matches = IMAGES.findall(txt)
            row["asset_matches"] = list(dict.fromkeys(n for n in matches if "/article/" in n or "/cshelp/" in n))
            return name, row
    except (OSError, ValueError, requests.RequestException) as error:
        return name, {"url": address, "error": type(error).__name__, "message": str(error)}

if __name__ == "__main__":
    items = sorted(jobs.items(), key=lambda item: item[0].split("-")[2], reverse=True)
    if sys.argv[1:]:
        items = [item for item in items if any(key in item[0] for key in sys.argv[1:])]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = dict(pool.map(inspect, items))
    (ROOT / "memento6162.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
    for key, row in rows.items():
        print(key, row.get("status", row.get("error")), row.get("size"), row.get("field_matches"),
              row.get("visible_dates", [])[:3], len(row.get("asset_matches", [])))
