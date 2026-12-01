from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

HERE=Path(__file__).resolve().parent
HOSTS=('api.bybit.com','api.bybitglobal.com')
PATH='/v5/earn/advance/'


def get(host, path, params, label):
    before=datetime.now(timezone.utc).isoformat()
    response=requests.get(f'https://{host}{PATH}{path}',params=params,timeout=15)
    after=datetime.now(timezone.utc).isoformat()
    data=response.content
    try:
        parsed=response.json()
    except ValueError:
        parsed={}
    (HERE/f'{label}.json').write_bytes(data)
    metadata={'url':response.url,'status':response.status_code,'sha256':sha256(data).hexdigest(),
            'before_utc':before,'after_utc':after,'retCode':parsed.get('retCode'),'data_rows':len(parsed.get('result',{}).get('list',[]))}
    return label,metadata,parsed

jobs=[]
for h in HOSTS:
    for d in ('8h','1d','3d'):
        jobs.append((h,'product',{'category':'DualAssets','coin':'ETH','duration':d},f'live-eth-{d}-{h}'))
with ThreadPoolExecutor(max_workers=6) as pool:
    products=list(pool.map(lambda args:get(*args),jobs))
keys=set()
for tag,md,doc in products:
    print(tag,md['status'],md['retCode'],md['data_rows'],flush=True)
    for row in doc.get('result',{}).get('list',[]):
        print(row.get('baseCoin'),row.get('quoteCoin'),row.get('status'),row.get('productId'),row.get('settlementTime'),flush=True)
        if row.get('baseCoin')=='ETH' and row.get('quoteCoin')=='USDT' and (row.get('duration') in ('8h','1d','3d')):
            keys.add(row['productId'])
quote_jobs=[(h,'product-extra-info',{'category':'DualAssets','productId':k},f'live-quotes-{k}-{h}') for k in sorted(keys)[:20] for h in HOSTS]
with ThreadPoolExecutor(max_workers=6) as pool:
    quotes=list(pool.map(lambda args:get(*args),quote_jobs))
for key,meta,data in quotes:
    print(key,meta['status'],meta['retCode'],[(q.get('currentPrice'),len(q.get('sellHighPrice',[]))) for q in data.get('result',{}).get('list',[])],flush=True)
(HERE/'public-product-call-receipts.json').write_text(json.dumps(dict((k,m) for k,m,_ in products+quotes),indent=2)+'\n',encoding='utf-8')
