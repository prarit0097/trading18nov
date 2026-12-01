from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from urllib.error import URLError
from xml.etree import ElementTree as ET
from datetime import datetime,UTC
import json
def tm(s): return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp()*1000)
base="https://historical-data.kucoin.com"
host="https://api-futures.kucoin.com"
routes={}
for sym in ('XBTMM20','XBTMU20','XBTMH23','BTCUSDM','XBTUSDM'):
 prefix=f"data/futures/daily/depth/orderbooklv50/{sym}/"
 routes[f'book50-{sym}.xml']=f"{base}/?prefix={prefix}&delimiter=/"
for sym,date in [('XBTMM20','2020-06-26'),('XBTMU20','2020-09-25'),('XBTMH23','2023-03-31')]:
 start=tm(date)-86400000
 end=tm(date)+86400000
 for gran in (480,1440):
  routes[f'terminal-{sym}-{gran}.json']=f"{host}/api/v1/kline/query?symbol={sym}&granularity={gran}&from={start}&to={end}"
for sym in ('XBTMH23','BTCUSDM'):
 for d in ('2023-01-01','2023-03-31'):
  n=f"{sym}-trades-{d}.zip"
  routes[n]=f"{base}/data/futures/daily/trades/{sym}/{n}"
  routes[n+'.CHECKSUM']=routes[n]+'.CHECKSUM'
def run(x):
 n,u=x
 try:
  with urlopen(Request(u,headers={"User-Agent":"Historical-research"}),timeout=20) as r:
   raw=r.read()
  Path(n).write_bytes(raw)
  if n.endswith('.xml'):
   root=ET.fromstring(raw)
   print(n,[a.text for a in root.findall('./{*}Contents/{*}Key')][:3], [a.text for a in root.findall('./{*}CommonPrefixes/{*}Prefix')][:4])
  elif n.endswith('.json'):
   r=json.loads(raw)
   print(n, [(datetime.fromtimestamp(a[0]/1000,UTC).isoformat(),a[1],a[4],a[5]) for a in r['data']])
  else: print(n,len(raw))
 except URLError as e: print(n,str(e))
with ThreadPoolExecutor(max_workers=6) as ex:
 list(ex.map(run,routes.items()))
