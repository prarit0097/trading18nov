from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import urlopen, Request


ROOT = Path(__file__).resolve().parent
BTC = quote("比特币")
CDX = "https://web.archive.org/cdx/search/cdx?"
URLS = {
    "quantinfo_exact": f"https://www.quantinfo.com/API/Argus/history?symbol={BTC}",
    "quantinfo_search": f"https://www.quantinfo.com/API/Argus/search?keyword={BTC}&page=1&number=10",
    "quantla_history": f"https://quant.la/API/Argus/history?symbol={BTC}",
    "quantla_predict": "https://quant.la/API/Argus/predict",
    "quantla_legacy_history": f"http://quant.la/API/Argus/history?symbol={BTC}",
    "quantla_history_cdx": CDX + urlencode({"url":"quant.la/API/Argus/history*", "output":"json", "filter":"statuscode:200"}),
    "quantinfo_prefix_cdx": CDX + urlencode({"url":"quantinfo.com/API/Argus/*", "output":"json", "filter":"statuscode:200"}),
    "fmz_mylang_data_example": "https://www.fmz.com/upload/asset/32bf73a69fc12d36e76.json",
}
for index in ("2019-51", "2020-10", "2020-16", "2020-24", "2021-04"):
    for host in ("quantinfo.com", "quant.la"):
        URLS[f"cc_{index}_{host}"] = (
            f"https://index.commoncrawl.org/CC-MAIN-{index}-index?"
            + urlencode({"url": host + "/API/Argus/*", "output": "json", "filter": "status:200"})
        )


def fetch(pair):
    label, url = pair
    data = {"requested_url": url}
    try:
        response = urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; Public-research)"}),
                           timeout=12)
    except HTTPError as exc:
        response = exc
    except Exception as exc:
        data["transport"] = {"type": type(exc).__name__, "detail": str(exc.reason) if hasattr(exc, "reason") else str(exc)}
        return label, data
    try:
        body = response.read(2_000_001)
    except Exception as exc:
        data["transport"] = {"type": type(exc).__name__, "detail": str(exc)}
        return label, data
    data.update(final_url=response.geturl(), http_status=response.status, bytes=len(body), sha256=sha256(body).hexdigest())
    if len(body) <= 2_000_000:
        (ROOT / f"probe-{label}.body").write_bytes(body)
    try:
        decoded = json.loads(body)
        if isinstance(decoded, list):
            data["json_type"] = "list"
            data["json_items"] = len(decoded)
        elif isinstance(decoded, dict):
            data["json_type"] = "object"
            data["json_keys"] = list(decoded)
            if "message" in decoded and isinstance(decoded["message"], str):
                data["message"] = decoded["message"][:200]
            if isinstance(decoded.get("data"), list):
                data["data_rows"] = len(decoded["data"])
    except Exception:
        data["content_type"] = response.headers.get("Content-Type", "")
    return label, data


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=9) as pool:
        result = dict(pool.map(fetch, URLS.items()))
    (ROOT / "archive-probes.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                             encoding="utf8", newline="\n")
    for label, data in result.items():
        print(label, data.get("http_status", data.get("transport")), data.get("json_items", data.get("message", "")))
