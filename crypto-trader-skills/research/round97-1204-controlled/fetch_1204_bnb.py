from pathlib import Path
from hashlib import sha256
import json
import requests

ROOT=Path(__file__).resolve().parent
TARGET='BNBDAI-trades-2022-07-01.zip'
BASE='https://data.binance.vision/data/spot/daily/trades/BNBDAI/'
result={}
for suffix in ('', '.CHECKSUM'):
    name=TARGET+suffix
    response=requests.get(BASE+name,timeout=(8,20))
    response.raise_for_status()
    payload=response.content
    (ROOT/name).write_bytes(payload)
    result[name]={'url':response.url,'bytes':len(payload),'sha256':sha256(payload).hexdigest()}
assert (ROOT/(TARGET+'.CHECKSUM')).read_text().split()[0]==result[TARGET]['sha256']
(ROOT/'bnb-fee-input1204.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
print('BNBDAI venue ZIP hash verified',result[TARGET])

