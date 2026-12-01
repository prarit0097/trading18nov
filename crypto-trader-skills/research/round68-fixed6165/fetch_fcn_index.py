from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
import json,requests,time
base='https://tr.okx.com/api/v5/market/history-index-candles'
root=Path('archive')
root.mkdir(exist_ok=True)
start=date(2026,5,19)
end=date(2026,6,16)
dates=[start+timedelta(days=i) for i in range((end-start).days+1)]
def stamp(day,clock):
 return int(datetime.fromisoformat(f'{day}T{clock}+00:00').timestamp()*1000)
def fetch(day):
 p=root/f'btc-usdt-{day}.json'
 params=dict(instId='BTC-USDT',bar='1m',after=stamp(day,'08:01:00'),before=stamp(day,'07:29:00'),limit=40)
 for attempt in range(3):
  try:
   r=requests.get(base,params=params,timeout=9)
   r.raise_for_status()
   j=r.json()
   if j.get('code')!='0' or len(j.get('data',[]))!=31: raise ValueError(str(j)[:100])
   p.write_bytes(r.content)
   print(day,len(r.content),flush=True)
   return
  except (requests.RequestException, ValueError):
   if attempt==2: raise
   time.sleep(1)
with ThreadPoolExecutor(max_workers=5) as pool:
 for lo in range(0,len(dates),5):
  list(pool.map(fetch,dates[lo:lo+5]))
  time.sleep(1.25)
