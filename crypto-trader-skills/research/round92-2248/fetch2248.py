import urllib.request,pathlib,urllib.parse
from concurrent.futures import ThreadPoolExecutor
base='https://data.binance.vision/data/futures/um/monthly'
req=[]
for sym in ['BTCUSDT','ETHUSDT']:
 for category,period in [('klines','1m'),('markPriceKlines','1m'),('fundingRate','fundingRate'),]:
  n=f'{sym}-{period}-2023-11.zip'
  u=f'{base}/{category}/{sym}/'+('' if period=='fundingRate' else period+'/')+n
  prefix='mark-' if category=='markPriceKlines' else ''
  for ext in ('','.CHECKSUM'):req.append((u+ext,prefix+n+ext))
req.append(('https://www.fmz.com/upload/asset/14d89ebcb1837aa119c.png','publisher2248.png'))
repo='https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/'
name='%E5%8F%8C%E8%BD%A8%E7%B3%BB%E7%BB%9F%E5%8A%A8%E9%87%8F%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5Dual-track-System-Momentum-Trading-Strategy.md'
req.append((repo+name,'source2248.md'))
req.append(('https://www.eia.gov/dnav/pet/hist/RCLC1D.htm','eia-wti.html'))
def f(x):
 u,n=x
 p=pathlib.Path(n)
 if not p.exists():
  try:
   with urllib.request.urlopen(u,timeout=25) as r: b=r.read(4500000)
   p.write_bytes(b)
  except Exception as e:return n,str(e)
 return n,p.stat().st_size
with ThreadPoolExecutor(8) as pool:
 for r in pool.map(f,req):print(*r)
