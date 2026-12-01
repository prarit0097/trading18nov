from urllib.request import urlopen
from urllib.error import HTTPError,URLError
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

public=[
 "https://developer.fmex.com/zh.html",
 "https://api.fmex.com/v2/market/ticker/BTCUSD_P",
 "https://api.fmextest.net/v2/market/ticker/BTCUSD_P",
 "https://api.testnet.fmex.com/v2/market/ticker/BTCUSD_P",
 "https://api.fmex.com/v2/market/trades/BTCUSD_P",
]
checks=public+[ "https://archive.org/wayback/available?"+urlencode({"url":u,"timestamp":"20200930"})
               for u in public if "api.fmextest.net" not in u]
checks+=["https://q.fmz.com/data/history?"+urlencode({
    "detail":"true","round":"true","event":"feed","eid":"Futures_FMex","period":3600000,
    "from":1601164800,"to":1601510400,"feeder":"local","depth":5,"trades":0,"custom":0,"symbol":"BTC_USD.swap"})]
def test(url):
 try:
  with urlopen(url,timeout=9) as r:
   body=r.read(600)
   status=r.status
   final=r.url
 except HTTPError as e:
  body=e.read(600)
  status=e.code
  final=e.url
 except (URLError,TimeoutError,OSError) as e:
  return {"url":url,"transport_error":str(e)}
 out={"url":url,"http":status,"resolved_url":final,"body_prefix_sha256":sha256(body).hexdigest()}
 if "wayback/available" in url:
  try:out["archive_availability"]=json.loads(body)
  except (json.JSONDecodeError,UnicodeDecodeError):out["archive_availability"]=None
 if "q.fmz" in url and status!=200:
  out["platform_response"]=body.decode("ascii",errors="replace").strip()
 return out

with ThreadPoolExecutor(9) as p:
 out=list(p.map(test,checks))
Path("fmex-public-history-probes.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8",newline="\n")
print([(d["url"],d.get("http",d.get("transport_error")),d.get("archive_availability",d.get("platform_response"))) for d in out])
