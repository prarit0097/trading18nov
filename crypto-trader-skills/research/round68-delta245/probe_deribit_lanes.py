from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
import requests,json
base='https://test.deribit.com/api/v2/public/'
labs=('2021-03-28T02:22:54','2021-03-28T04:23:46','2021-03-28T04:50:38','2021-03-29T10:09:46')
windows=[]
def stamp(decimal):return int(decimal.timestamp()*1000)
def dt(s):return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
for i,s in enumerate(labs,1):
 for offset in (0,8):
  mid=dt(s)-timedelta(hours=offset)
  windows.append((f'test-submission-window-{i}-{offset}','get_last_trades_by_instrument_and_time',dict(instrument_name='BTC-PERPETUAL',start_timestamp=stamp(mid-timedelta(minutes=1)),end_timestamp=stamp(mid+timedelta(minutes=1)),include_old='true',count=1000)))
windows.extend([
   ('test-perpetual-expanded-chart','get_tradingview_chart_data',dict(instrument_name='BTC-PERPETUAL',start_timestamp=stamp(dt('2021-03-27T12:00:00')),end_timestamp=stamp(dt('2021-03-30T00:00:00')),resolution='1')),
   ('test-perpetual-expanded-funding','get_funding_rate_history',dict(instrument_name='BTC-PERPETUAL',start_timestamp=stamp(dt('2021-03-27T12:00:00')),end_timestamp=stamp(dt('2021-03-30T00:00:00')))),
   ('test-retired-option-mark','get_mark_price_history',dict(instrument_name='BTC-25JUN21-12000-C',start_timestamp=stamp(dt('2021-03-27T12:00:00')),end_timestamp=stamp(dt('2021-03-30T00:00:00')))),
   ('test-btc-expanded-index-chart','get_index_chart_data',dict(index_name='btc_usd',range=1)),
])
def get(z):
 name,m,params=z
 try:
  r=requests.get(base+m,params=params,timeout=9);j=r.json();Path(name+'.json').write_bytes(r.content);
  a=j.get('result',{}); print(name,r.status_code,len(a) if isinstance(a,list) else [(key,len(val) if isinstance(val,list) else val) for key,val in a.items() if key in ('ticks','trades','has_more','status','data')],str(j.get('error',''))[:150],flush=True)
 except (requests.RequestException,json.JSONDecodeError) as e:print(name,type(e).__name__,flush=True)
with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(get,windows))
