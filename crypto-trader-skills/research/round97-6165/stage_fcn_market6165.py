from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

p=Path(__file__).resolve().parent
HOSTS=('openapi.okx.com','tr.okx.com','us.okx.com')
from_time=int(datetime.fromisoformat('2026-11-21T08:00:00+00:00').timestamp()*1000)
until=int(datetime.fromisoformat('2026-11-25T00:00:00+00:00').timestamp()*1000)
want={}
for host in HOSTS:
    base=f'https://{host}'
    want[f'receipt-window-spot-{host}.json']=(base+'/api/v5/market/history-candles',{'instId':'BTC-USDT','bar':'1H','before':from_time-1,'after':until,'limit':100})
    want[f'receipt-window-index-{host}.json']=(base+'/api/v5/market/history-index-candles',{'instId':'BTC-USD','bar':'1H','before':from_time-1,'after':until,'limit':100})
    want[f'public-block-{host}.json']=(base+'/api/v5/rfq/public-trades',{})


def get(vec):
    name,(ask,params)=vec
    try:
        r=requests.get(ask,params=params,timeout=20)
        data=r.content
        (p/name).write_bytes(data)
        j=r.json()
        return name,{'url':r.url,'sha256':sha256(data).hexdigest(),'bytes':len(data),'status':r.status_code,
                     'code':j.get('code'),'rows':len(j.get('data',[])),
                     'received_utc':datetime.now(timezone.utc).isoformat()}
    except (OSError,requests.exceptions.RequestException,ValueError) as e:
        return name,{'url':ask,'error':type(e).__name__}

with ThreadPoolExecutor(max_workers=5) as ex:
    result=dict(ex.map(get,want.items()))
(p/'market-receipts-6165.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result)
