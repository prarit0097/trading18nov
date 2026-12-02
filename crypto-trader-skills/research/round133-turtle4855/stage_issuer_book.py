from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
import hashlib,json,requests,sys
root=Path(sys.argv[1]); stamp=1785542400000
api='https://tr.okx.com/api/v5/public/market-data-history'; args=dict(module='6',instType='FUTURES',instFamilyList='BTC-USD',dateAggrType='daily',begin=stamp,end=stamp)
r=requests.get(api,params=args,timeout=(7,10)); r.raise_for_status(); j=r.json(); record,=(row for batch in j['data'] for section in batch['details'] for row in section['groupDetails'] if row['filename']=='BTC-USD-260925.OK.csv.gz')
u=urlsplit(record['url']); assert u.hostname=='qp-pri-hk.oss-cn-hongkong.aliyuncs.com'; url=urlunsplit(('https',u.netloc,u.path,u.query,u.fragment)); target=root/record['filename']; h=hashlib.sha256(); n=0
try:
 with requests.get(url,timeout=(8,15),stream=True) as book:
  if not book.ok: raise RuntimeError(f'issuer archive response HTTP {book.status_code}')
  with target.open('wb') as f:
   for block in book.iter_content(1024*128):
    n+=len(block); assert n<43_000_000; h.update(block); f.write(block)
except (RuntimeError,requests.RequestException,AssertionError) as e:
 print('issuer archive stopped',type(e).__name__); sys.exit(1)
metadata={'public_index_url':r.url,'archive_object_path':u.path,'filename':record['filename'],'provider_reported_mb':record['sizeMB'],'bytes':n,'sha256':h.hexdigest()}; (root/'issuer-book-receipt.json').write_text(json.dumps(metadata,indent=2)+'\n'); print(metadata)
