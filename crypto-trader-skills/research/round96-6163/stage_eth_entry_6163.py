from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

root=Path.cwd()
params={'symbol':'ETHUSDT','interval':'1','start':1796138940000,'end':1796139179999,'limit':10}
refs={}
for h in ('api.bybit.com','api.bybitglobal.com'):
    refs[f'eth-entry-spot-{h}.json']=(f'https://{h}/v5/market/kline',params|{'category':'spot'})
    refs[f'eth-entry-index-{h}.json']=(f'https://{h}/v5/market/index-price-kline',params|{'category':'linear'})


def take(item):
    label,(url,p)=item
    r=requests.get(url,params=p,timeout=17)
    r.raise_for_status(); data=r.json(); assert data['retCode']==0
    (root/label).write_bytes(r.content)
    print(label,len(data['result']['list']),data['result']['list'][-1])
    return label,{'url':r.url,'sha256':sha256(r.content).hexdigest(),'retrieved_utc':datetime.now(timezone.utc).isoformat()}

with ThreadPoolExecutor(max_workers=4) as p:
    out=dict(p.map(take,refs.items()))
(root/'eth-entry-market-6163.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
