from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sys import argv
import hashlib,json,requests
root=Path(argv[1]); queries=[('axl-issuer-cdx','api.binance.com/api/v3/exchangeInfo','20240229','20240304'),('wlfi-issuer-cdx','api.binance.com/api/v3/exchangeInfo','20250830','20250904'),('wlfi-symbol-cdx','data-api.binance.vision/api/v3/exchangeInfo?symbol=WLFIUSDT','20250830','20250904')]
def fetch(job):
 n,path,start,end=job
 try:
  res=requests.get('https://web.archive.org/cdx/search/cdx',params={'url':path,'from':start,'to':end,'output':'json','filter':'statuscode:200','limit':20},timeout=(8,13)); content=res.content; (root/(n+'.body')).write_bytes(content); return {'key':n,'url':res.url,'status':res.status_code,'sha256':hashlib.sha256(content).hexdigest(),'bytes':len(content),'records':max(len(res.json())-1,0) if res.ok else None}
 except (requests.RequestException,ValueError) as exc:return {'key':n,'status':None,'error':type(exc).__name__}
with ThreadPoolExecutor(max_workers=3) as pool: out=list(pool.map(fetch,queries))
(root/'historical-exchange-info-receipts.json').write_text(json.dumps(out,indent=2)+'\n'); print(json.dumps(out,indent=2))
