from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen,Request
from urllib.error import URLError
from xml.etree import ElementTree as ET
import json
paths={
  'tardis-coverage-2026.json':'https://api.tardis.dev/v1/exchanges/kucoin-futures'
}
for symbol in ['XBTMH24','XBTMH25','XBTMU25','XBTMH26','XBTMZ25','XBTMM26','BTCUSDM']:
 prefix=f'data/futures/daily/depth/orderbooklv50/{symbol}/'
 paths[f'book50-{symbol}-alternate.xml']=f'https://historical-data.kucoin.com/?prefix={prefix}&delimiter=/'
def query(x):
 k,u=x
 try:
  with urlopen(Request(u,headers={'User-Agent':'Historical-research'}),timeout=15) as r: b=r.read()
  Path(k).write_bytes(b)
  if k.endswith('.xml'):
   d=ET.fromstring(b)
   print(k, [(x.find('./{*}Key').text,x.find('./{*}Size').text) for x in d.findall('./{*}Contents')][:3])
  else:
   d=json.loads(b)
   print([(m['id'],m['availableSince'],m.get('availableTo')) for m in d['datasets']['symbols'] if m['id'] in {'XBTMH24','XBTMH25','XBTMH26','XBTMZ25','XBTUSDM'}])
 except (URLError,TimeoutError) as e:
  print(k,str(e))
with ThreadPoolExecutor(max_workers=5) as ex: list(ex.map(query,paths.items()))
