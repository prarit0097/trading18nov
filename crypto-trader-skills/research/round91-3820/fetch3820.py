import urllib.request, pathlib, urllib.parse
from concurrent.futures import ThreadPoolExecutor
def f(items):
 u,n=items
 p=pathlib.Path(n)
 if p.exists(): return n,p.stat().st_size
 with urllib.request.urlopen(u,timeout=25) as w: b=w.read(4_000_001)
 assert len(b)<4_000_000,n
 p.write_bytes(b)
 return n,len(b)
j=[]
for s in ('BTCUSDT','ETHUSDT'):
 for m in ('2023-09','2023-10'):
  for category,interval in (('klines','1m'),('markPriceKlines','1m'),('fundingRate','fundingRate')):
   n=f'{s}-{interval}-{m}.zip'
   u=f'https://data.binance.vision/data/futures/um/monthly/{category}/{s}/'+('1m/' if interval=='1m' else '')+n
   p=('mark-' if category=='markPriceKlines' else '')+n
   j.extend((u+x,p+x) for x in ('','.CHECKSUM'))
 for k,t in (('10m',600000),('funding',28800000),('index',3600000)):
  kind='swap' if k=='10m' else k
  q={'detail':'true','round':'true','event':'feed','eid':'Futures_Binance','period':t,'symbol':s[:-4]+'_USDT.'+kind,'from':1694476800,'to':1697414400,'feeder':'local','depth':5,'trades':0,'custom':0}
  j.append(('https://q.fmz.com/data/history?'+urllib.parse.urlencode(q),f'{s}-q-{k}.json'))
pub = 'https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/'
path = urllib.parse.unquote('%E5%A4%9A%E5%9B%A0%E5%AD%90%E5%8A%A8%E6%80%81%E8%B5%84%E9%87%91%E7%AE%A1%E7%90%86%E7%AD%96%E7%95%A5Multifactor-Dynamic-Money-Management-Strategy.md')
j.append((pub + urllib.parse.quote(path), 'source3820.md'))
j.append(('https://www.fmz.com/upload/asset/1efccebef172067cffb.png', 'publisher3820.png'))
with ThreadPoolExecutor(8) as pool:
 for r in pool.map(f,j):print(r,flush=True)
