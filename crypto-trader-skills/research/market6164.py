from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import json,requests
p=Path(__file__).parent
base='https://api.bybit.com'
jobs={}
dates=['2023-09-30','2023-10-05','2023-12-04','2024-09-18','2026-04-03','2026-07-10']
for date in dates:
    settle=int(datetime.fromisoformat(date+'T08:00:00+00:00').timestamp()*1000)
    for cat,sym in [('linear','BTCUSDT'),('inverse','BTCUSD')]:
        jobs[f'index-{date}-{cat}']=('/v5/market/index-price-kline',{'category':cat,'symbol':sym,'interval':'1','start':settle-1800000,'end':settle-1,'limit':'30'})
for settle_coin in ('USDT','USDC'):
    jobs['options-summary-'+settle_coin]=('/v5/market/new-delivery-price',{'category':'option','baseCoin':'BTC','settleCoin':settle_coin})
    token='-USDT' if settle_coin=='USDT' else ''
    for k in (62000,63000,64000):
        jobs['options-july10-'+settle_coin+'-'+str(k)]=('/v5/market/delivery-price',{'category':'option','symbol':f'BTC-10JUL26-{k}-C{token}'})
for coin in ('BTC','ETH'):
    jobs['products-'+coin]=('/v5/earn/advance/product',{'category':'DoubleWin','coin':coin})
def get(row):
    name,(route,params)=row
    r=requests.get(base+route,params=params,timeout=18)
    result={'url':r.url,'http_status':r.status_code}
    if r.ok:
      result['response']=r.json()
      data=result['response']
      vals=data.get('result',{}).get('list',[])
      print(name,data.get('retCode'),len(vals),flush=True)
    else:
      print(name,r.status_code,flush=True)
    return name,result
with ThreadPoolExecutor(6) as ex:
    output=dict(ex.map(get,jobs.items()))
(p/'public-index-and-option-data.json').write_text(json.dumps(output,indent=2)+'\n')
