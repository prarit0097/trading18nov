from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from urllib.error import URLError
from xml.etree import ElementTree as ET
import json
paths={}
for sym in ('XBTUSDM','XBTMH25'):
 url=f'https://datasets.tardis.dev/v1/kucoin-futures/quotes/2025/03/01/{sym}.csv.gz'
 paths[f'20250301-{sym}-quotes.csv.gz']=url
key='https://historical-data.kucoin.com/data/futures/daily'
for sym in ('BTCUSDM','XBTMH25'):
 name=f'{sym}-trades-2025-03-01.zip'
 for suffix in ('','.CHECKSUM'):
  paths[name+suffix]=f'{key}/trades/{sym}/{name}{suffix}'
 name=f'{sym}-fundingRates-2025-03-01.zip'
 for suffix in ('','.CHECKSUM'):
  if sym=='BTCUSDM': paths[name+suffix]=f'{key}/fundingRates/{sym}/{name}{suffix}'
paths['contract-XBTMH25.json']='https://api-futures.kucoin.com/api/v1/contracts/XBTMH25'
def query(x):
 k,u=x
 try:
  with urlopen(Request(u,headers={'User-Agent':'Historical-research'}),timeout=35) as r: b=r.read()
  Path(k).write_bytes(b)
  print(k,len(b))
 except (URLError,TimeoutError) as e:
  print(k,str(e))
with ThreadPoolExecutor(max_workers=6) as ex: list(ex.map(query,paths.items()))
