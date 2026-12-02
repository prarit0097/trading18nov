from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json,sys
from pathlib import Path
from urllib.request import urlopen

root=Path(sys.argv[1])
def fetch(asset):
    name=f'{asset}USDT-aggTrades-2020-06-01.zip'
    url=f'https://data.binance.vision/data/futures/um/daily/aggTrades/{asset}USDT/{name}'
    with urlopen(url+'.CHECKSUM',timeout=20) as r:
        expected=r.read(512).decode().split()[0]
    path=root/name
    if not path.is_file():
        with urlopen(url,timeout=35) as r:
            content=r.read(30_000_001)
        assert len(content)<=30_000_000 and sha256(content).hexdigest()==expected
        path.write_bytes(content)
    result={'asset':asset,'url':url,'file':name,'sha256':sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size}
    assert result['sha256']==expected
    print(result,flush=True)
    return result
with ThreadPoolExecutor(max_workers=2) as pool:
    receipts=list(pool.map(fetch,('BTC','ETH')))
(root/'official-print-receipts.json').write_text(json.dumps(receipts,indent=2)+'\n',encoding='utf-8')
