from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
import requests,gzip,json,sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
scan=json.loads((root/'screen39-r81.json').read_text())
route,witness=max(((r,side['max_gap']) for r in scan['routes'] for side in r['market_change_clock']['both']),key=lambda x:x[1]['gap_btc_per_eth'])
assert route['day']=='2019-08-01' and route['route']==[['coinbase','ETH-BTC'],['okex','ETH-USDT'],['okex','BTC-USDT']]
center=round(datetime.fromisoformat(witness['asof_utc']).timestamp()*1_000_000)
start,end=center-6_000_000,center+6_000_000

def collect(pair):
 venue,symbol,kind=pair
 url=f'https://datasets.tardis.dev/v1/{venue}/{kind}/{route["day"].replace("-","/")}/{symbol}.csv.gz'
 name=f'witness-{venue}-{symbol}-{kind}.csv'
 with requests.get(url,stream=True,timeout=(12,28)) as r:
  r.raise_for_status()
  with gzip.GzipFile(fileobj=r.raw) as f:
   rows=[f.readline()]
   before=None
   for row in f:
    body=row.split(b',',4)
    if len(body)<5:continue
    received=int(body[3])
    if received>end:break
    if received<start:
     before=row
    else:
     if before:
      rows.append(before);before=None
     rows.append(row)
   if before:
    rows.append(before)
 content=b''.join(rows)
 (root/name).write_bytes(content)
 return {'file':name,'venue':venue,'symbol':symbol,'kind':kind,'source':url,'rows':len(rows)-1,'sha256':sha256(content).hexdigest()}
with ThreadPoolExecutor(max_workers=6) as th: clips=list(th.map(collect,[(a,b,t) for a,b in route['route'] for t in ('book_snapshot_5','trades')]))
out={'witness':witness,'route':route['route'],'date':route['day'],'clip_bound_us':[start,end],'clips':clips}
(root/'witness39-depth-manifest.json').write_text(json.dumps(out,indent=2)+'\n');print('witness',witness);print([(x['file'],x['rows']) for x in clips]);
