from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv, gzip, hashlib, io, json
from datetime import datetime, timezone
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parent
day = datetime(2020, 7, 1, tzinfo=timezone.utc)
lower = int(day.timestamp()) * 1_000_000
hour = 3_600_000_000
upper = lower + 24 * hour
roles = {'this_week':'200703', 'next_week':'200710', 'quarter':'200925'}
symbols = {f'{asset}-USD-{expiry}':role for asset in ('BTC','ETH','BSV') for role, expiry in roles.items()}
base = 'https://datasets.tardis.dev/v1/okex-futures'
catalog = 'https://api.tardis.dev/v1/exchanges/okex-futures'
tasks = [('catalog', 'catalog', catalog)] + [
    (kind, symbol, f'{base}/{kind}/2020/07/01/{symbol}.csv.gz')
    for kind in ('trades','quotes') for symbol in symbols
]
def collect(task):
    kind, symbol, url = task
    row = {'kind': kind, 'symbol':symbol, 'url':url}
    try:
        req = Request(url, headers={'User-Agent':'Public archive research'})
        with urlopen(req,timeout=16) as receipt:
            row.update(status=receipt.status, etag=receipt.headers.get('ETag'))
            if kind in ('trades','catalog'):
                raw=receipt.read()
                (root / f'{symbol}-{kind}.bin').write_bytes(raw)
            else:
                read_upto = lower + 5*60*1_000_000
                lines=[]
                with gzip.GzipFile(fileobj=receipt) as stream:
                    lines.append(stream.readline())
                    for line in stream:
                        receive=int(line.split(b',',4)[3])
                        if receive >= read_upto:
                            row['first_excluded_receive_us']=receive
                            break
                        if receive >= lower:
                            lines.append(line)
                raw=b''.join(lines)
                (root / f'{symbol}-{kind}.csv').write_bytes(raw)
            row.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    except Exception as err:
        row.update(error=repr(err))
    return row
with ThreadPoolExecutor(max_workers=9) as pool:
    data=list(pool.map(collect,tasks))
(root/'receipts-643-july.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
for row in data:
    print(row['kind'],row['symbol'],row.get('status'),row.get('bytes'),row.get('error'))
