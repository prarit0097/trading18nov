from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import json
import re
import requests

root = Path(__file__).resolve().parent
web = "https://www.coinex.com/res/system/historical-data"
cdn = "https://file.coinexstatic.com/"
month = "2021-04"
stamp = int(datetime(2021, 4, 1, tzinfo=timezone.utc).timestamp())
pairs = ("EOSBCH", "DASHBCH", "BTCBCH")
kinds = {"KLINE": "Kline-MINUTE", "TRADE_HISTORY": "Trades"}

def get(url, kind):
    result = {"url": url}
    if kind == "object":
        headers = {"Range": "bytes=0-4095"}
    else:
        headers = {}
    try:
        with requests.get(url, headers=headers, timeout=(6, 9), stream=True) as response:
            raw = response.raw.read(4096, decode_content=True)
            result.update(status=response.status_code, final_url=response.url, bytes=len(raw),
                          prefix_sha256=sha256(raw).hexdigest(), content_range=response.headers.get("Content-Range"),
                          content_type=response.headers.get("Content-Type"), zip=raw.startswith(b"PK\x03\x04"))
            if kind == "endpoint":
                doc = json.loads(raw)
                result.update(code=doc.get("code"), message=doc.get("message"), object_url=doc.get("data"))
            elif m := re.search(rb"<Code>([A-Za-z]+)</Code>",raw):
                result["object_code"] = m[1].decode("ascii")
    except (ValueError, requests.RequestException) as error:
        result.update(error_type=type(error).__name__, error=str(error))
    return result

def endpoint_and_inferred():
    for pair in pairs:
        for kind, member in kinds.items():
            params = {"market_type":"SPOT", "type":kind, "market":pair, "start_time":stamp}
            if kind == "KLINE":
                params.update(kline_type="DEAL_PRICE", kline_interval="MINUTE")
            yield f"{pair}-{kind}-api", web + "?" + urlencode(params), "endpoint"
            yield f"{pair}-{kind}-object", cdn + f"{pair}-{member}-Spot-{month}.zip", "object"

def run(row):
    key, url, kind = row
    return key, get(url, kind)

with ThreadPoolExecutor(4) as pool:
    results = dict(pool.map(run, endpoint_and_inferred()))
report = {"strategy_id":831,"scope":"CoinEx April 2021 remaining authored BCH-quoted symbols absent from Round 124 direct-file checks", "month_utc":month, "receipts":results,"results":[]}
(root/"coinex831-april-archive-receipts.json").write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8", newline="\n")
for key, val in results.items():
    print(key, val.get("status"), val.get("code"), val.get("object_code"), val.get("zip"), val.get("object_url"), val.get("error"))
