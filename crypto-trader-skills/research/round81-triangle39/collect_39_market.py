from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import file_digest,sha256
import gzip,json,sys,requests

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
root.mkdir(parents=True,exist_ok=True)
source='https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/60%E8%A1%8C%E4%B8%89%E8%A7%92%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%E6%95%99%E5%AD%A6.md'
ref=requests.get(source,timeout=(12,25));ref.raise_for_status();assert sha256(ref.content).hexdigest()=='256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f';(root/'39.md').write_bytes(ref.content)
dates=('2019-05-01','2019-07-01','2019-08-01','2021-10-01')
markets={'binance':['ETHBTC','ETHUSDT','BTCUSDT'],'huobi':['ETHBTC','ETHUSDT','BTCUSDT'],'okex':['ETH-BTC','ETH-USDT','BTC-USDT'],'coinbase':['ETH-BTC'],'bitstamp':['ETHBTC'],'gemini':['ETHBTC'],'poloniex':['BTC_ETH']}

def fetch(spec):
 day,venue,symbol=spec
 date=day.replace('-','/')
 url=f'https://datasets.tardis.dev/v1/{venue}/quotes/{date}/{symbol}.csv.gz'
 filename=f'{day}-{venue}-{symbol}-quotes.csv.gz'; p=root/filename
 row={'day':day,'venue':venue,'symbol':symbol,'url':url}
 try:
  with requests.get(url,stream=True,timeout=(12,30)) as response:
   if response.status_code!=200:return {**row,'http':response.status_code}
   with p.open('wb') as file:
    for block in response.iter_content(262144):file.write(block)
  with gzip.open(p,'rb') as f:
   header=f.readline(); one=f.readline()
  with p.open('rb') as f:hash=file_digest(f,'sha256').hexdigest()
  return {**row,'http':200,'file':filename,'bytes':p.stat().st_size,'sha256':hash,'has_quote_rows':header.startswith(b'exchange,symbol,') and bool(one)}
 except (requests.RequestException,OSError) as e:return {**row,'error':type(e).__name__}
with ThreadPoolExecutor(max_workers=7) as t: out=list(t.map(fetch,[(d,v,s) for d in dates for v,syms in markets.items() for s in syms]))
(root/'triangle39-market-manifest.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
for row in out: print(row['day'],row['venue'],row['symbol'],row.get('http',row.get('error')),row.get('has_quote_rows',''))
