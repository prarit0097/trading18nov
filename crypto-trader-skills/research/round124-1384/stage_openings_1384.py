from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from sys import argv
import gzip, hashlib, json, requests
root=Path(argv[1]); cap=80_000_000; used=0; lock=Lock()
candidates={'axl':('2024-03-01',690),'wlfi':('2025-09-01',780)}
jobs=[]
for name,(day,m) in candidates.items():
 symbol=name.upper()+'USDT'; raw='https://api.tardis.dev/v1/data-feeds/binance'; filters=json.dumps([{'channel': ch,'symbols':[symbol.lower()]} for ch in ('depth','trade','ticker','bookTicker')], separators=(',',':'))
 jobs.extend((f'{name}-native-{k}',raw,{'from':day,'offset':k,'filters':filters},True) for k in (m-1,m,m+1,m+2))
 path=f'https://data.binance.vision/data/spot/daily/trades/{symbol}/{symbol}-trades-{day}.zip'
 jobs.extend([(name+'-trades',path,{},False),(name+'-trades-checksum',path+'.CHECKSUM',{},False)])

def fetch(q):
 name,url,params,raw=q; target=root/(name+('.body.gz' if raw else '.body')); row={'name':name,'file':target.name}; cost=0
 global used
 try:
  with requests.get(url,params=params,stream=True,timeout=(8,20)) as response:
   row.update(url=response.url,status=response.status_code)
   fh=response.raw
   fh.decode_content=False
   with target.open('wb') as f:
    for b in fh.stream(262144,decode_content=False):
     with lock:
      if used+len(b)>cap or cost+len(b)>30_000_000: raise OSError('byte cap')
      used+=len(b); cost+=len(b)
     f.write(b)
   captured=target.read_bytes()
   if raw and not captured.startswith(b'\x1f\x8b'):
    captured=gzip.compress(captured,mtime=0); target.write_bytes(captured)
   row.update(bytes=len(captured), sha256=hashlib.sha256(captured).hexdigest(), content_encoding=response.headers.get('Content-Encoding'))
 except (requests.RequestException,OSError) as exc:
  if target.exists(): target.unlink()
  row.update(error=type(exc).__name__, reason=str(exc) if isinstance(exc,OSError) else None)
 print(name,row.get('status'),row.get('bytes'),row.get('error'),flush=True); return row

with ThreadPoolExecutor(max_workers=10) as pool:
 out=list(pool.map(fetch,jobs))
(root/'round124-market-receipts.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
