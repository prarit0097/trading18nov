from pathlib import Path
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from urllib.error import URLError
base="https://historical-data.kucoin.com/data/futures/daily/"
d="2023-01-01"
paths={}
for kind in ('trades','fundingRates'):
 for coin in ('BTCUSDM','BTCUSDTM'):
  for suffix in ('.zip','.zip.CHECKSUM'):
   name=f"{coin}-{kind}-{d}{suffix}"
   paths[name]=f"{base}{kind}/{coin}/{name}"
for coin in ('XBTUSDM','XBTUSDTM','BTCUSDM','BTCUSDTM'):
 paths[f"contract-{coin}.json"]=f"https://api-futures.kucoin.com/api/v1/contracts/{coin}"
for coin in ('XBTUSDM','XBTUSDTM'):
 paths[f"classic-bar-{coin}.json"]=f"https://api-futures.kucoin.com/api/v1/kline/query?symbol={coin}&granularity=1440&from=1672531200000&to=1672617600000"
def get(pair):
 name,url=pair
 try:
  with urlopen(Request(url,headers={"User-Agent":"Historical-research"}),timeout=35) as r:
   raw=r.read()
  Path(name).write_bytes(raw)
  print(name,len(raw))
 except URLError as e:
  print(name,repr(e))
with ThreadPoolExecutor(max_workers=6) as ex:
 list(ex.map(get,paths.items()))
