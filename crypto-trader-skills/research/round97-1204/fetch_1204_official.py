from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT=Path(__file__).resolve().parent
ARCHIVE=ROOT/'archive'
DAY='2022-07-01'
SYM=('ETHDAI','ETHBTC','BTCDAI','BNBUSDT','DAIUSDT')
BASE='https://data.binance.vision/data/spot/daily/trades'
EXTENSIONS=('.zip.CHECKSUM','.zip')

def dl(job):
    symbol, ext = job
    filename=f'{symbol}-trades-{DAY}{ext}'
    url=f'{BASE}/{symbol}/{filename}'
    try:
        r=requests.get(url,timeout=(10,33))
        if r.status_code != 200:
            return filename,{'url':url,'http':r.status_code}
        block=r.content
        assert len(block)<25_000_000
        (ARCHIVE/filename).write_bytes(block)
        digest=sha256(block).hexdigest()
        return filename,{'url':url,'http':200,'bytes':len(block),'sha256':digest}
    except (requests.RequestException, AssertionError, OSError) as e:
        return filename,{'url':url,'error':str(e)}

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=5) as workers:
        proof=dict(workers.map(dl,((symbol,ext) for symbol in SYM for ext in EXTENSIONS)))
    for symbol in SYM:
        fn=f'{symbol}-trades-{DAY}'
        if proof[fn+'.zip'].get('http')==200:
            expected=(ARCHIVE/(fn+'.zip.CHECKSUM')).read_text().split()[0]
            assert proof[fn+'.zip']['sha256']==expected,fn
            proof[fn+'.zip']['official_checksum_verified']=True
    (ROOT/'official-trades1204.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({k:(v.get('http'),v.get('bytes'),v.get('official_checksum_verified')) for k,v in proof.items()},indent=2))

