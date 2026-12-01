import json
from hashlib import sha256
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests

ROOT=Path(__file__).resolve().parent
URL='https://api.tardis.dev/v1/data-feeds/binance'
def fetch(channel):
    filters=json.dumps([{'channel':channel,'symbols':['ethdai','ethbtc','btcdai','bnbdai']}],separators=(',',':'))
    response=requests.get(URL,params={'from':'2022-07-01','offset':29,'filters':filters},timeout=(8,22))
    response.raise_for_status()
    payload=response.content
    assert 0<len(payload)<5_000_000
    name=f'{channel}-1204-29.ndjson'
    (ROOT/name).write_bytes(payload)
    return name,{'url':response.url,'bytes':len(payload),'sha256':sha256(payload).hexdigest()}
with ThreadPoolExecutor(max_workers=2) as p:
    output=dict(p.map(fetch,['depth','bookTicker']))
(ROOT/'wire-input1204.json').write_text(json.dumps(output,indent=2)+'\n',encoding='utf8',newline='\n')
print(output)

