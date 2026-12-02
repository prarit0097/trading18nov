from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json

def ms(y,m,d,h=0):
    return int(datetime(y,m,d,h,tzinfo=UTC).timestamp()*1000)
p=Path(__file__).resolve().parent
base="https://openapi.okx.com/api/v5/public"
def settlement(**query):
    return base+"/settlement-history?"+urlencode(dict(instFamily="BTC-USD",**query))
def delivery(**query):
    return base+"/delivery-exercise-history?"+urlencode(dict(instType="FUTURES",instFamily="BTC-USD",**query))
jobs={
 "july_daily":settlement(after=ms(2026,7,2,8),before=ms(2026,6,30,8),limit=3),
 "current_daily_control":settlement(limit=2),
 "july_delivery":delivery(after=ms(2026,7,11),before=ms(2026,7,2),limit=3),
 "september_delivery":delivery(after=ms(2026,9,26),before=ms(2026,9,25),limit=3),
 "current_delivery_control":delivery(limit=2),
}
def check(entry):
    key,url=entry
    try:
        with urlopen(Request(url,headers={"User-Agent":"Public historical market research"}),timeout=9.0) as r:
            raw=r.read(200_001)
            status=r.status
    except HTTPError as e:
        raw=e.read(200_001); status=e.status
    except OSError as e:
        return key,{"url":url,"error":str(e)}
    assert len(raw)<200001
    p.joinpath(key+".body").write_bytes(raw)
    j=json.loads(raw)
    return key,{"url":url,"status":status,"sha256":sha256(raw).hexdigest(),"body":j}
with ThreadPoolExecutor(max_workers=5) as pool:
    report=dict(pool.map(check,jobs.items()))
p.joinpath("okx-settlement-receipts.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
for k,r in report.items():
    print(k,r.get("status"),r.get("body",{}).get("code"),len(r.get("body",{}).get("data",[])),r.get("sha256"),r.get("error"))
    if k.startswith(("july","september")):print(r.get("body",{}))

