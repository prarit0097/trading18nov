from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
import json, hashlib
from pathlib import Path

def get(s):
 url="https://dapi.binance.com/dapi/v1/fundingRate?"+urlencode({"symbol":s,"startTime":1622502000000,"endTime":1622538000000,"limit":10})
 try:
  with urlopen(url,timeout=20) as r: body=r.read(6401); status=r.status
 except HTTPError as e:
  body=e.read(6401); status=e.code
 data=json.loads(body)
 return s,{"url":url,"http":status,"body":data,"sha256":hashlib.sha256(body).hexdigest()}
with ThreadPoolExecutor(2) as ex:
 result=dict(ex.map(get,("BTCUSD_PERP","ETHUSD_PERP")))
Path("official-public-funding.json").write_text(json.dumps(result,indent=2)+"\n","utf-8")
print(result)
