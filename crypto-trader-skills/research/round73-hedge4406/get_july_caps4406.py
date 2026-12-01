from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from hashlib import sha256
import gzip,json
root=Path(__file__).resolve().parent
d='2024-07-01'
day=datetime.fromisoformat(d).replace(tzinfo=timezone.utc)
candidates=json.loads((root/'pair-shortlist4406.json').read_bytes())
selected=[c for c in candidates if c['day']==d and c['source_open_then_close_named']]
assert len(selected)>0
offsets=sorted({int((datetime.fromisoformat(c[k]['time_utc'])-day).total_seconds()//600)*10
         for c in selected for k in ('first','second')})
def get(offset):
 p=root/f'july-btc-price-limit-{offset:04d}.ndjson.gz'
 params={'from':d,'offset':offset,'sliceSize':10,
         'filters':json.dumps([{'channel':'price-limit','symbols':['BTC-USDT-SWAP']}],separators=(',',':'))}
 url='https://api.tardis.dev/v1/data-feeds/okex-swap?'+urlencode(params)
 if not p.exists():
  with urlopen(Request(url,headers={'Accept-Encoding':'gzip','User-Agent':'historical research/1.0'}),timeout=38) as r:
    assert r.headers.get('x-slice-size')=='10',dict(r.headers.items())
    assert r.headers.get('content-encoding')=='gzip'
    p.write_bytes(r.read())
 raw=p.read_bytes()
 result=[]
 for line in gzip.decompress(raw).splitlines():
   stamp,data=line.split(b' ',1)
   msg=json.loads(data)
   if msg['arg']['channel']!='price-limit':continue
   for item in msg['data']:
     assert item['instId']=='BTC-USDT-SWAP'
     if item['enabled']:result.append((stamp.decode(),item['ts'],item['buyLmt'],item['sellLmt']))
 assert len(result)>100
 print(offset,len(result),flush=True)
 return {'name':p.name,'url':url,'offset_minutes':offset,'sha256':sha256(raw).hexdigest(),'band_rows':len(result)}
with ThreadPoolExecutor(max_workers=4) as pool: found=list(pool.map(get,offsets))
(root/'july-btc-price-cap-manifest.json').write_bytes((json.dumps(found,indent=2)+'\n').encode())
print('July candidates',len(selected),'price cap archive segments',len(found),flush=True)
