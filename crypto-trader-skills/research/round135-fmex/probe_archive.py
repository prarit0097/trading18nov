from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import sys

BASE = Path(__file__).resolve().parent
SOURCE = "https://api.fmex.com/v2/market/"
CONTROL = "https://developer.fmex.com/zh.html"
NATIVE = {
    "trades": SOURCE + "trades/btcusd_p",
    "depth": SOURCE + "depth/L150/btcusd_p",
}
CANDLE = "https://api.contractmarketcap.com/contractkline.html"
CANDLE_PARAMS = {"excode": "fmex", "symbol": "BTCUSD_P", "resolution": "15min"}

def get(url):
    item = {"url": url}
    try:
        try:
            response = urlopen(Request(url, headers={"User-Agent": "historical-market-archive-audit/1.0"}), timeout=9)
        except HTTPError as error:
            response = error
        with response:
            body = response.read(200001)
            item.update(status=response.status, final_url=response.url, sha256=sha256(body).hexdigest(),
                        bytes=len(body), truncated=len(body)>200000, content_type=response.headers.get("Content-Type"))
        if item["truncated"]:
            return item
        lines = []
        for line in body.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                break
            lines.append(obj)
        if lines and all(isinstance(obj,dict) for obj in lines):
            if len(lines) == 1 and any(k in lines[0] for k in ("archived_snapshots", "message", "error")):
                item["summary"] = lines[0]
            else:
                item["json_lines"] = len(lines)
                rows = [x for x in lines if "timestamp" in x and "filename" in x]
                if rows:
                    item["captures"] = [{key: row[key] for key in ("url","timestamp","status","filename","offset","length") if key in row} for row in rows[:10]]
                elif url.startswith(CANDLE):
                    x = lines[0]
                    kline = (x.get("data") or {}).get("kline")
                    item["candle_count"] = len(kline) if isinstance(kline,list) else None
                    item["json_status"] = x.get("status")
        return item
    except (URLError, TimeoutError, OSError) as error:
        item.update(error_type=type(error).__name__, error=str(error))
        return item

def common_crawl():
    out = {}
    for index in ("CC-MAIN-2019-47", "CC-MAIN-2020-10", "CC-MAIN-2020-40"):
        for label, target in {**NATIVE, "control":CONTROL}.items():
            out[f"{index}-{label}"] = get(f"https://index.commoncrawl.org/{index}-index?"+urlencode({"url":target, "output":"json"}))
    return out

def wayback():
    targets = {
        "trades": (NATIVE["trades"], "20200930"),
        "depth": (NATIVE["depth"], "20200930"),
        "control": (CONTROL, "20200930"),
    }
    return {f"wayback-{label}": get("https://archive.org/wayback/available?"+urlencode({"url":url,"timestamp":day}))
            for label,(url,day) in targets.items()}

def chart():
    return {"vendor-15min":get(CANDLE+"?"+urlencode(CANDLE_PARAMS))}

with ThreadPoolExecutor(3) as pool:
    entries = {}
    for group in pool.map(lambda fn: fn(), [common_crawl, wayback, chart]):
        entries.update(group)
result = {
    "strategy_ids": [10, 11, 358, 359],
    "dated_adapter_document": "https://github.com/guotie/GoEx/blob/59b361522394e101ccd7555106c32f93e1c5e263/fmex/fmex_swap.go",
    "scope": "Anonymous exact method-path index requests. The dated adapter emits a lower-case btcusd_p suffix. No orders, account requests, or paid archive calls.",
    "attempts":entries,
    "results":[],
}
output = json.dumps(result, ensure_ascii=False, indent=2)+"\n"
(BASE / "fmex-lowercase-archive-r135.json").write_text(output, encoding="utf8", newline="\n")
print(json.dumps({k:(x.get("status"), x.get("summary"),x.get("captures"),x.get("error"),x.get("candle_count")) for k,x in entries.items()}, ensure_ascii=False, indent=2))
