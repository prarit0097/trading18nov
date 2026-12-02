from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from pathlib import Path
import gzip,hashlib,json,sys

root=Path(sys.argv[1])
channels=[{'channel':c,'symbols':['btcusdt']} for c in ('depth','depthSnapshot','bookTicker')]
def obtain(day):
    query=urlencode({'from':day,'offset':0,'filters':json.dumps(channels,separators=(',',':'))})
    url=f'https://api.tardis.dev/v1/data-feeds/binance-futures?{query}'
    with urlopen(Request(url,headers={'Accept-Encoding':'gzip'}),timeout=20) as r:
        assert r.status==200
        data=r.read(8_000_001)
    assert len(data)<=8_000_000
    expanded=gzip.decompress(data)
    file=f'{day}-opening-depth.gz'
    (root/file).write_bytes(data)
    rows={}
    for line in expanded.splitlines():
        item=json.loads(line.split(b' ',1)[1]) if line else {'stream':'disconnect'}
        key=item.get('stream','other')
        rows[key]=rows.get(key,0)+1
    return {'day':day,'url':url,'file':file,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
            'decoded_sha256':hashlib.sha256(expanded).hexdigest(),'streams':rows}
with ThreadPoolExecutor(max_workers=2) as pool:
    evidence=list(pool.map(obtain,('2023-07-01','2023-11-01')))
(root/'opening-depth-receipts.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
print(evidence,flush=True)
