import concurrent.futures,hashlib,urllib.request
from pathlib import Path
jobs=[(s,d) for s in ('BTCUSDT','ETHUSDT') for d in ('2023-08-13','2023-08-30','2023-09-05')]
def fetch(x):
    symbol,day=x
    name=f'{symbol}-bookTicker-{day}.zip'
    p=Path(name)
    url=f'https://data.binance.vision/data/futures/um/daily/bookTicker/{symbol}/{name}'
    with urllib.request.urlopen(url+'.CHECKSUM',timeout=30) as r:
        side=r.read(1024)
    expected=side.decode().split()[0]
    if not p.exists():
        tmp=p.with_suffix('.partial')
        with urllib.request.urlopen(url,timeout=30) as r,tmp.open('wb') as target:
            size=int(r.headers['Content-Length'])
            assert size<=170000000
            remaining=size
            while data:=r.read(1024*1024):
                target.write(data)
                remaining-=len(data)
                assert remaining>=0
            assert remaining==0
        with tmp.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==expected
        tmp.rename(p)
    with p.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==expected
    Path(name+'.CHECKSUM').write_bytes(side)
    print(symbol,day,p.stat().st_size,expected,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(fetch,jobs))

