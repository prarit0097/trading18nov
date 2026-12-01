from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timezone
from hashlib import sha256
from pathlib import Path
from subprocess import run
import json

def fetch(day):
    ts=int(datetime(2020,4,day,tzinfo=timezone.utc).timestamp())
    url=f'https://api.kucoin.com/api/v1/market/candles?symbol=BTC-USDT&type=1min&startAt={ts}&endAt={ts+86400}'
    file=f'kucoin-spot-btcusdt-1m-2020-04-{day:02d}.json'
    if not Path(file).exists():
        result=run(['curl.exe','-fLsS','--max-time','20',url,'-o',file],check=True)
    content=Path(file).read_bytes()
    doc=json.loads(content)
    assert doc['code']=='200000'
    assert ts<=min(map(lambda x:int(x[0]),doc['data']))<ts+86400
    assert len(doc['data'])>1250
    return {'date':date(2020,4,day).isoformat(),'url':url,'file':file,'sha256':sha256(content).hexdigest(),'rows':len(doc['data'])}
with ThreadPoolExecutor(max_workers=3) as pool:
    records=list(pool.map(fetch,range(7,17)))
Path('kucoin-spot-manifest.json').write_bytes((json.dumps(records,indent=2)+'\n').encode())
print([(x['date'],x['rows']) for x in records])
