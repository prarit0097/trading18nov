from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
from io import BytesIO
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request,urlopen

ROOT=Path(sys.argv[1])
discovery=json.loads((ROOT/"filter-discovery.json").read_bytes())
captures=[r["capture"] for r in discovery if r.get("capture")]

def capture(c):
    stamp=c["timestamp"]
    route=c["url"].split(f"/web/{stamp}/",1)[1]
    url=f"https://web.archive.org/web/{stamp}id_/{route}"
    try:
        with urlopen(Request(url,headers={"User-Agent":"Historical-archive-verification/1.0"}),timeout=30) as r:
            reply=r.read(50_000_001)
            assert len(reply)<=50_000_000
            if reply.startswith(b"\x1f\x8b"):
                with gzip.GzipFile(fileobj=BytesIO(reply)) as contents:
                    decoded=contents.read(50_000_001)
                assert len(decoded)<=50_000_000
            else:
                decoded=reply
            body=json.loads(decoded)
            markets={s["symbol"]:{"status":s["status"],"filters":s["filters"]} for s in body["symbols"] if s["symbol"] in {"BTCUSDT","ETHUSDT"}}
            assert markets
            name=f"exchange-info-{stamp}.json"
            (ROOT/name).write_bytes(reply)
            return {"url":url,"http_status":r.status,"timestamp_utc":stamp,"sha256":sha256(reply).hexdigest(),"file":name,"body_bytes":len(reply),"markets":markets}
    except (HTTPError,URLError,TimeoutError,UnicodeDecodeError,json.JSONDecodeError,KeyError,AssertionError,OSError) as e:
        return {"url":url,"error_type":type(e).__name__,"error_status":getattr(e,"code",None)}

with ThreadPoolExecutor(max_workers=3) as pool:
    outputs=list(pool.map(capture,captures))
(ROOT/"historical-filter-witnesses.json").write_text(json.dumps(outputs,indent=2)+"\n",encoding="utf-8",newline="\n")
print([(x.get("timestamp_utc"),x.get("file"),x.get("body_bytes"),x.get("error_type")) for x in outputs])
for out in outputs:
    for market, market_record in out.get("markets",{}).items():
        print(out["timestamp_utc"],market,{f["filterType"]:f for f in market_record["filters"] if f["filterType"] in ("PERCENT_PRICE","PERCENT_PRICE_BY_SIDE","MIN_NOTIONAL","PRICE_FILTER","LOT_SIZE")})
