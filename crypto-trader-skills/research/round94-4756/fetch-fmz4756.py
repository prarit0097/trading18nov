from urllib.request import urlopen
from urllib.parse import urlencode
from hashlib import sha256
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json

def fetch(symbol):
 par={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":300000,"from":1622505600,"to":1622506200,"feeder":"local","depth":5,"trades":0,"custom":0,"symbol":symbol}
 url="https://q.fmz.com/data/history?"+urlencode(par)
 with urlopen(url,timeout=25) as response:
  raw=response.read(100001)
 assert 0<len(raw)<100001
 body=json.loads(raw)
 assert body["detail"]["symbol"]==symbol
 Path(f"fmz-{symbol}.json").write_bytes(raw)
 return symbol,{"url":url,"sha256":sha256(raw).hexdigest(),"detail":body["detail"]}
with ThreadPoolExecutor(4) as pool:
 result=dict(pool.map(fetch,("BTC_USD.swap","ETH_USD.swap","BTC_USDT.swap","ETH_USDT.swap")))
Path("fmz-product-ids.json").write_text(json.dumps(result,indent=2)+"\n","utf-8")
for k,v in result.items():
 print(k,v["detail"]["alias"],v["detail"]["marginCurrency"],v["detail"].get("volumeMultiple"))
