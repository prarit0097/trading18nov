from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sys import argv
import hashlib,json,requests
root=Path(argv[1]); base='https://api.cryptohftdata.com/download'
jobs=[(h,k) for h,k in ((13,'orderbook'),(13,'trades'))]
def fetch(pair):
 h,kind=pair; fname=f'binance_spot/2025-09-01/{h}/WLFIUSDT_{kind}.parquet'; p=root/f'cryptohft-{h}-{kind}.parquet'; row={'dataset_path':fname,'public_url':base+'?file='+fname,'file':p.name}; size=0
 try:
  with requests.get(base,params={'file':fname},stream=True,timeout=(9,22)) as res:
   row['status']=res.status_code
   if res.status_code != 200:
    row['response_summary']=res.text[:140]; return row
   with p.open('wb') as f:
    for b in res.iter_content(524288):
     if size+len(b)>23_000_000: raise OSError('bounded Parquet file cap')
     f.write(b); size+=len(b)
  raw=p.read_bytes(); assert (raw.startswith(b'PAR1') and raw.endswith(b'PAR1')) or raw.startswith(bytes.fromhex('28b52ffd'))
  row.update(bytes=size,sha256=hashlib.sha256(raw).hexdigest())
 except (requests.RequestException,OSError,AssertionError) as exc:
  if p.exists(): p.unlink()
  row.update(detail=type(exc).__name__,reason=str(exc) if isinstance(exc,OSError) else None)
 return row
with ThreadPoolExecutor(max_workers=3) as pool: rows=list(pool.map(fetch,jobs))
print(json.dumps(rows,indent=2)); (root/'cryptohft-receipts.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf8')
