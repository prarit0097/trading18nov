"""Fetch and checksum the public BTC perpetual inputs for the published sample."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
ARCHIVE = 'https://data.binance.vision/data/futures/um/monthly'
MONTHS = [f'{year}-{month:02d}' for year,last in ((2020,12),(2021,12),(2022,4))
          for month in range(1,last+1)]
MARK_GAP_DAYS = [f'2021-07-{d:02d}' for d in (1,24,25,26,27)]


def get(url):
    with urlopen(url, timeout=20) as response:
        return response.read()


def archive(job):
    symbol,month,kind = job
    directory, name = {
        'trade': (f'klines/{symbol}/1h',f'{symbol}-1h-{month}.zip'),
        'funding': (f'fundingRate/{symbol}',f'{symbol}-fundingRate-{month}.zip'),
        'mark': (f'markPriceKlines/{symbol}/1h',f'{symbol}-1h-{month}.zip'),
    }[kind]
    base = ARCHIVE if len(month)==7 else ARCHIVE.removesuffix('/monthly')+'/daily'
    resource=f'{base}/{directory}/{name}'
    dest=ROOT/f'{kind}-{name}'
    sidecar=dest.with_suffix('.zip.CHECKSUM')
    if not sidecar.exists():
        sidecar.write_bytes(get(resource+'.CHECKSUM'))
    expected, basename = sidecar.read_text().split()
    assert name==basename
    if not dest.exists() or sha256(dest.read_bytes()).hexdigest()!=expected:
        contents=get(resource)
        assert sha256(contents).hexdigest()==expected
        dest.write_bytes(contents)
    return {'month':month,'kind':kind,'url':resource,'file':dest.name,'sha256':expected}


def main():
    tasks=[('BTCUSDT',month,kind) for month in MONTHS for kind in ('trade','funding','mark')]
    tasks.extend(('BTCUSDT',day,'mark') for day in MARK_GAP_DAYS)
    alt=[('ETHUSDT',month,kind) for month in ('2022-03','2022-04') for kind in ('trade','funding','mark')]
    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts=list(pool.map(archive,tasks))
        eth=list(pool.map(archive,alt))
    (ROOT/'verified-archive4957.json').write_text(json.dumps(receipts,indent=2)+'\n',encoding='utf8',newline='\n')
    (ROOT/'verified-eth-archive4957.json').write_text(json.dumps(eth,indent=2)+'\n',encoding='utf8',newline='\n')
    print(f'Verified {len(receipts)+len(eth)} exchange archives')


if __name__=='__main__':
    main()
