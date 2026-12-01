from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,urlunsplit
from datetime import datetime,timezone
from hashlib import sha256
import json,requests
root=Path('.')
dates={'2020-01':1577836800,'2023-04':1680307200,'2023-05':1682899200,'2024-01':1704067200}
plans=[]
for host in ('www.coinex.com','www.coinex.zone','www.coinex.network'):
 for asset in ('ETHBCH','BTCUSDT'):
  for month,kind in [('2023-05','TRADE_HISTORY'),('2023-05','KLINE'),('2023-04','KLINE'),('2020-01','KLINE')]:plans.append((host,asset,month,kind))

def check(row):
 host,market,month,kind=row
 endpoint=f'https://{host}/res/system/historical-data'; params={'market_type':'SPOT','type':kind,'market':market,'start_time':dates[month]}
 if kind=='KLINE': params.update(kline_type='DEAL_PRICE',kline_interval='MINUTE')
 name=f'{host}-{market}-{month}-{kind}'
 meta=dict(name=name,endpoint=endpoint,request=params)
 try:
  r=requests.get(endpoint,params=params,headers={'Referer':f'https://{host}/en/markets/history','Accept':'application/json'},timeout=(9,14)); data=r.json();
  (root/(name+'.body')).write_bytes(r.content)
  val=data.get('data') or {}; direct=val.get('file_url') if isinstance(val,dict) else None
  meta.update(http=r.status_code,code=data.get('code'),message=data.get('message'),decoded_bytes=len(r.content),sha256=sha256(r.content).hexdigest(),file_url=bool(direct))
  if direct:
   safe=urlsplit(direct);meta['asset_path']=urlunsplit((safe.scheme,safe.netloc,safe.path,'','')); print('positive export metadata',name)
  return meta
 except (requests.RequestException,ValueError) as exc:return {**meta,'error':type(exc).__name__}
with ThreadPoolExecutor(max_workers=5) as threads: data=list(threads.map(check,plans))
(root/'coinex-corrected-history-probes.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
for p in data:print(p['name'],p.get('http',p.get('error')),p.get('code'),p.get('message'), p.get('file_url',''))
