from pathlib import Path
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
from urllib.error import URLError
from xml.etree import ElementTree as ET
base="https://historical-data.kucoin.com/"
paths={}
for kind in ('trades','klines','fundingRates','depth'):
 for coin in ('BTCUSDM','BTCUSDTM','XBTUSDM','XBTUSDTM'):
  paths[f"{kind}-{coin}"]=f"data/futures/daily/{kind}/{coin}/"
paths["futures-root"]="data/futures/daily/"
def get(pair):
 label,prefix=pair
 try:
  req=Request(base+"?prefix="+prefix+"&delimiter=/&max-keys=3",headers={"User-Agent":"Historical-research"})
  with urlopen(req,timeout=17) as r:
   raw=r.read()
   Path(f"data-list-{label}.xml").write_bytes(raw)
  root=ET.fromstring(raw)
  keys=[x.text for x in root.findall('./{*}Contents/{*}Key')]
  folders=[x.text for x in root.findall('./{*}CommonPrefixes/{*}Prefix')]
  print(label, len(keys),keys[:2],len(folders),folders[:20],root.find('./{*}IsTruncated').text)
 except URLError as e:
  print(label,str(e))
with ThreadPoolExecutor(max_workers=6) as ex:
 list(ex.map(get, paths.items()))
