from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json,sys,struct
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from gzip import GzipFile

root=Path(sys.argv[1])
urls={}
for coin in ('BTC','ETH'):
    urls[coin+'-book']='https://datasets.tardis.dev/v1/binance-futures/book_ticker/2020/06/01/'+coin+'USDT.csv.gz'
    urls[coin+'-quotes']='https://datasets.tardis.dev/v1/binance-futures/quotes/2020/06/01/'+coin+'USDT.csv.gz'
    for kind,v in (('rate','fundingRate'),('mark','markPriceKlines')):
        name=(f'{coin}USDT-fundingRate-2020-06.zip' if kind=='rate' else f'{coin}USDT-1m-2020-06.zip')
        sub=v+'/'+coin+'USDT'+('/1m' if kind=='mark' else '')
        urls[coin+'-'+kind]='https://data.binance.vision/data/futures/um/monthly/'+sub+'/'+name
def read(item):
    key,url=item
    try:
        if key.endswith(('book','quotes')):
            with urlopen(url,timeout=22) as response:
                with GzipFile(fileobj=response) as rz:
                    h=rz.readline(4096).decode().strip()
                    row=rz.readline(4096).decode().strip()
                result={'etag':response.headers.get('ETag'),'header':h,'first_time_fields':row.split(',')[:4]}
        else:
            with urlopen(url+'.CHECKSUM',timeout=20) as resp:
                digest=resp.read(512).decode().split()[0]
            with urlopen(url,timeout=22) as resp:
                raw=resp.read(4_000_000)
            assert sha256(raw).hexdigest()==digest
            name=url.rsplit('/',1)[1]
            (root/key).with_suffix('.zip').write_bytes(raw)
            result={'sha256':digest,'bytes':len(raw),'local_file':key+'.zip','archive_name':name}
        return key,{'url':url,'status':200,**result}
    except HTTPError as e:
        return key,{'url':url,'status':e.code}
    except (URLError,TimeoutError) as e:
        return key,{'url':url,'error':type(e).__name__}
with ThreadPoolExecutor(max_workers=6) as pool:
    results=dict(pool.map(read,urls.items()))
(root/'stage-receipts.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
print(results,flush=True)
