from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime
from decimal import Decimal as D
from hashlib import file_digest
import json
from pathlib import Path
import sys
from urllib.request import Request,urlopen
from zipfile import ZipFile

root=Path(sys.argv[1])
dates=[('BTCFDUSD','2023-08-04','08:00'),('ETHFDUSD','2023-08-04','08:00'),
       ('BTCUSDC','2018-12-15','03:00'),('ETHUSDC','2018-12-15','03:00')]
def probe(row):
    symbol,day,hour=row
    name=f'{symbol}-aggTrades-{day}.zip'
    base=f'https://data.binance.vision/data/spot/daily/aggTrades/{symbol}/{name}'
    with urlopen(base+'.CHECKSUM',timeout=16) as r:
        sha=r.read(512).decode().split()[0]
    with urlopen(Request(base,headers={'Range':'bytes=0-0'}),timeout=16) as r:
        description=r.headers.get('Content-Range')
        length=int(description.rsplit('/',1)[1] if description else r.headers['Content-Length'])
    print(symbol,day,length,flush=True)
    return {'symbol':symbol,'date':day,'scheduled_utc':f'{day}T{hour}:00+00:00','file':name,
            'bytes':length,'sha256':sha,'archive':base}
def safe(row):
    try:return probe(row)
    except (OSError,KeyError,TypeError) as ex:return {'symbol':row[0],'date':row[1],'error':str(ex)}
with ThreadPoolExecutor(max_workers=4) as pool:
    report=list(pool.map(safe,dates))
(root/'launch-archive-plan.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
