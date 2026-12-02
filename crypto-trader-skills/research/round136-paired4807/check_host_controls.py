from hashlib import sha256
from pathlib import Path
import json
import requests

root=Path(__file__).resolve().parent
url="https://q.fmz.com/data/history"
common={"detail":"true","round":"true","feeder":"local","event":"feed","depth":3,"custom":0,"symbol":"BTC_USDT","from":1796083200,"to":1796083260}
checks=[("htx-candles","HTX",60000,0),("huobi-alias-real","Huobi",1000,1),("htx-books-only","HTX",1000,0)]
results={}
for key,eid,period,trades in checks:
    with requests.get(url,params={**common,"eid":eid,"period":period,"trades":trades},timeout=(8,15),stream=True) as r:
        raw=r.raw.read(512*1024+1,decode_content=True)
        assert len(raw)<=512*1024
        details={"url":r.url,"status":r.status_code,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                 "retry_after":r.headers.get("Retry-After")}
    try:
        j=json.loads(raw)
        details.update(detail=j.get("detail"),schema=j.get("schema"),rows=len(j.get("data",[])),first=j.get("data",[])[:1])
    except (ValueError,AttributeError):
        details["response_preview"]=raw[:500].decode("utf8",errors="replace")
    (root/(key+".body")).write_bytes(raw)
    results[key]=details
    if details["status"]==429:
        break
(root/"host-alias-controls.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(results,indent=2))
