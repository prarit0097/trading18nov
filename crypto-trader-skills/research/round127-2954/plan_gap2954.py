from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

root=Path(sys.argv[1])
base='https://data.binance.vision/data/futures/um/daily'
families=('aggTrades','bookTicker')
candidates=json.loads((root/'gap-candidates.json').read_bytes())
def locate(arg):
    day,family=arg
    name=f'BTCUSDT-{family}-{day}.zip'
    url=f'{base}/{family}/BTCUSDT/{name}'
    base_receipt={'date':day,'url':url,'kind':family,'name':name}
    try:
        with urlopen(url+'.CHECKSUM',timeout=15) as data:
            value=data.read(512).decode('ascii').split()[0]
        assert len(value)==64 and int(value,16)>=0
        with urlopen(Request(url,headers={'Range':'bytes=0-0'}),timeout=20) as data:
            span=data.headers.get('Content-Range')
            length=int(span.rsplit('/',1)[1] if span else data.headers['Content-Length'])
        return {**base_receipt,'sha256':value,'bytes':length}
    except HTTPError as exc:
        return {**base_receipt,'http':exc.code}
    except (URLError,TimeoutError,KeyError,TypeError) as exc:
        return {**base_receipt,'error':type(exc).__name__}

with ThreadPoolExecutor(max_workers=6) as pool:
    files=list(pool.map(locate,[(date,kind) for x in candidates['cohorts']
                               for date in [x['entry'],x['exit']] for kind in families]))
budget=900_000_000
planned=[]
for candidate in candidates['cohorts']:
    files_for_window=[f for f in files if f['date'] in (candidate['entry'],candidate['exit'])]
    assert len(files_for_window)==4
    bytes_=sum(f.get('bytes',0) for f in files_for_window)
    if not all('sha256' in f and 'bytes' in f for f in files_for_window):
        continue
    if bytes_<=budget and len(planned)<3:
        budget-=bytes_
        planned.append({**candidate,'bytes':bytes_,'files':files_for_window})
report={'budget_bytes':900_000_000,'remaining_bytes':budget,'planned':planned,'inventory':files}
(root/'gap-archive-plan.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('plan',[(x['entry'],x['exit'],x['bytes']) for x in planned],flush=True)
print('inventory',[(r['date'],r['kind'],r.get('bytes',r.get('http',r.get('error')))) for r in files],flush=True)
