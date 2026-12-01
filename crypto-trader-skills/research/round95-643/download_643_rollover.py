from pathlib import Path
from urllib.request import urlopen,Request
from concurrent.futures import ThreadPoolExecutor
from urllib.error import URLError
instrument_list={}
for asset in ('BSV','BTC','ETH'):
 for key in ('191101','191115'):
  sym=f'{asset}-USD-{key}'
  for kind in ('trades','quotes') if asset=='BSV' else ('trades',):
   instrument_list[f'{sym}-{kind}.csv.gz']=f'https://datasets.tardis.dev/v1/okex-futures/{kind}/2019/11/01/{sym}.csv.gz'
for key in ('191108','191227'):
 sym=f'BSV-USD-{key}'
 instrument_list[f'{sym}-quotes.csv.gz']=f'https://datasets.tardis.dev/v1/okex-futures/quotes/2019/11/01/{sym}.csv.gz'
def download(x):
 name,url=x
 try:
  with urlopen(Request(url,headers={'User-Agent':'Historical-research'}),timeout=120) as response:
   body=response.read()
  Path(name).write_bytes(body)
  print(name,len(body),flush=True)
 except (URLError,TimeoutError) as e:
  print(name,str(e),flush=True)
with ThreadPoolExecutor(max_workers=5) as ex: list(ex.map(download,instrument_list.items()))
