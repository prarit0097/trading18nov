from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date
from pathlib import Path
import requests,json
def utc(v): return int(datetime.fromisoformat(v+'+00:00').timestamp()*1000)
q=[]
for h in ('test','www'):
 for offset in (1900,1950,2000,2050):
  q.append((h,f'delivery-offset-{offset}','get_delivery_prices',dict(index_name='btc_usd',offset=offset,count=100)))
 for instr in ('BTC-PERPETUAL','BTC-25JUN21-12000-C','BTC-29MAR21-56000-C'):
  q.append((h,f'tradingview-{instr}','get_tradingview_chart_data',dict(instrument_name=instr,start_timestamp=utc('2021-03-28T00:00:00'),end_timestamp=utc('2021-03-30T00:00:00'),resolution='1')))
  q.append((h,f'settlements-{instr}','get_last_settlements_by_instrument',dict(instrument_name=instr,type='delivery',count=10)))
def get(it):
 h,n,m,params=it
 try:
  r=requests.get(f'https://{h}.deribit.com/api/v2/public/'+m,params=params,timeout=10);b=r.json();p=Path(f'{h}-{n}.json');p.write_bytes(r.content)
  result=b.get('result',{})
  if 'data' in result:
   values=result['data']; match=[v for v in values if v.get('date') in ('2021-06-25','2021-03-29')]
   print(h,n,r.status_code,len(values),values[0]['date'],values[-1]['date'],match,flush=True)
  else: print(h,n,r.status_code,result.get('status'),len(result.get('ticks',[])),len(result.get('settlements',[])),str(b.get('error',''))[:160],flush=True)
 except (requests.RequestException,json.JSONDecodeError,IndexError) as e:print(h,n,type(e).__name__,flush=True)
with ThreadPoolExecutor(max_workers=8) as p:list(p.map(get,q))
