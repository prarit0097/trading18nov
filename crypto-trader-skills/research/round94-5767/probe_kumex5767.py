from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from urllib.error import URLError
from xml.etree import ElementTree as ET
import json
base="https://historical-data.kucoin.com"
host="https://api-futures.kucoin.com"
classic="/api/v1/kline/query?symbol="
start=1589241600000
end=1589500800000
routes={}
for sym in ('XBTMM20','XBTMU20','XBTMH23','XBTUSDM'):
 routes[f'contract-{sym}']=f"{host}/api/v1/contracts/{sym}"
 for gr in (1,480,1440):
  routes[f'may-{sym}-{gr}']=f"{host}{classic}{sym}&granularity={gr}&from={start}&to={end}"
for asset in ('XBTMM20','XBTMU20','XBTMH23','BTCUSDM'):
 for kind in ('trades','klines','depth'):
  routes[f'archive-{kind}-{asset}']=f"{base}/?prefix=data/futures/daily/{kind}/{asset}/&delimiter=/"
for kind in ('depth','mark','index'):
 routes[f'archive-root-{kind}']=f"{base}/?prefix=data/futures/daily/{kind}/&delimiter=/"
def run(x):
 name,url=x
 try:
  with urlopen(Request(url,headers={"User-Agent":"Historical-research"}),timeout=18) as r:
   raw=r.read()
  suffix='xml' if name.startswith('archive') else 'json'
  Path(f"{name}.{suffix}").write_bytes(raw)
  if suffix=='xml':
   nodes=ET.fromstring(raw)
   objects=[i.text for i in nodes.findall('./{*}Contents/{*}Key')][:3]
   dirs=[i.text for i in nodes.findall('./{*}CommonPrefixes/{*}Prefix')]
   print(name,'first',objects,'dirs',len(dirs),dirs[:6])
  else:
   d=json.loads(raw)
   data=d.get('data')
   if isinstance(data,list):
    print(name,d['code'],len(data),data[:1])
   else:
    keys=('symbol','firstOpenDate','expireDate','settleDate','isInverse','multiplier','tickSize','settleCurrency')
    print(name,d['code'], {k:data.get(k) for k in keys} if data else d.get("msg"))
 except URLError as e: print(name,str(e))
with ThreadPoolExecutor(max_workers=7) as workers:
 list(workers.map(run,routes.items()))
