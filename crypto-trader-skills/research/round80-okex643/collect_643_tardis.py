import concurrent.futures,csv,gzip,json,requests
from pathlib import Path
from hashlib import sha256
import sys

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
root.mkdir(parents=True,exist_ok=True)
source_url='https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/OKEx%E8%B7%A8%E6%9C%9F%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5.md'
source=requests.get(source_url,timeout=(12,28))
source.raise_for_status()
assert sha256(source.content).hexdigest()=='125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47'
(root/'643.md').write_bytes(source.content)
base='https://datasets.tardis.dev/v1/okex-futures'
assets=('BSV','BTC','ETH')
expiry={'this_week':'190802','next_week':'190809','quarter':'190927'}
start=1564617600000000
end={'trades':start+24*3600*1000000,'quotes':start+15*60*1000000}

def pull(pair):
 asset,role,kind=pair
 symbol=f'{asset}-USD-{expiry[role]}'
 url=f'{base}/{kind}/2019/08/01/{symbol}.csv.gz'
 name=f'{asset}-{role}-{kind}.csv'
 dest=root/name
 with requests.get(url,stream=True,timeout=(12,28)) as r:
  r.raise_for_status()
  with gzip.GzipFile(fileobj=r.raw) as file, dest.open('wb') as out:
   out.write(file.readline()); count=0; last=None
   for data in file:
    received=int(data.split(b',',4)[3])
    if received>=end[kind]:break
    out.write(data);count+=1;last=received
 assert count>0
 return {'asset':asset,'role':role,'kind':kind,'instrument':symbol,'url':url,'file':name,'records':count,'sha256':sha256(dest.read_bytes()).hexdigest(),'last_received_us':last}

plan=[(a,r,k) for a in assets for r in expiry for k in end]
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex: fetched=list(ex.map(pull,plan))
(root/'download643.json').write_text(json.dumps(fetched,indent=2)+'\n',encoding='utf8')
for row in fetched: print(row['file'],row['records'])
