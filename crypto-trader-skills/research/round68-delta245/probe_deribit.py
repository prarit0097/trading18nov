from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import requests, json
base='https://{}.deribit.com/api/v2/public/'
option='BTC-25JUN21-12000-C'
q=[]
def utc(x): return int(datetime.fromisoformat(x+'+00:00').timestamp()*1000)
for h in ('history','test'):
 q.extend([
  (h,'old-option-instrument','get_instrument',dict(instrument_name=option)),
  (h,'perpetual-instrument','get_instrument',dict(instrument_name='BTC-PERPETUAL')),
  (h,'old-option-trades','get_last_trades_by_instrument_and_time',dict(instrument_name=option,start_timestamp=utc('2021-03-27T00:00:00'),end_timestamp=utc('2021-03-31T00:00:00'),include_old='true',count=1000)),
  (h,'entire-option-trades','get_last_trades_by_instrument',dict(instrument_name=option,include_old='true',count=1000)),
  (h,'option-delivery','get_delivery_prices',dict(index_name='btc_usd',offset=0,count=1000)),
  (h,'option-settlement-history','get_last_settlements_by_instrument',dict(instrument_name=option,type='delivery',count=10)),
  (h,'perpetual-short-trades','get_last_trades_by_instrument_and_time',dict(instrument_name='BTC-PERPETUAL',start_timestamp=utc('2021-03-28T02:22:40'),end_timestamp=utc('2021-03-28T02:23:10'),include_old='true',count=1000)),
  (h,'perpetual-funding','get_funding_rate_history',dict(instrument_name='BTC-PERPETUAL',start_timestamp=utc('2021-03-28T00:00:00'),end_timestamp=utc('2021-03-30T00:00:00'))),
 ])
def get(item):
 h, f, method,params=item
 try:
  r=requests.get(base.format(h)+method,params=params,timeout=13)
  p=Path(f'{h}-{f}.json')
  data=r.json(); p.write_bytes(r.content)
  result=data.get('result')
  if isinstance(result,dict): rtype=','.join(f'{k}({len(v) if isinstance(v,list) else v})' for k,v in result.items() if isinstance(v,list) or k in ('has_more','instrument_name'))
  elif isinstance(result,list): rtype=f'list({len(result)})'
  else: rtype=str(data.get('error'))[:180]
  print(h,f,r.status_code,rtype,flush=True)
 except (requests.RequestException,json.JSONDecodeError) as e:print(h,f,type(e).__name__,flush=True)
with ThreadPoolExecutor(7) as p:list(p.map(get,q))
