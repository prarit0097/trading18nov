from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json, requests, sys

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
root.mkdir(parents=True,exist_ok=True)
queries=[
 ('coinbase-raw-witness','coinbase','ETH-BTC','2019-08-01',1237,['l2update','match']),
 ('okex-raw-b-witness','okex','ETH-USDT','2019-08-01',1237,['spot/depth','spot/trade']),
 ('okex-raw-c-witness','okex','BTC-USDT','2019-08-01',1237,['spot/depth','spot/trade']),
 ('poloniex-second-witness','poloniex','BTC_ETH','2021-10-01',628,['price_aggregated_book']),
]

def fetch(query):
    name,venue,market,day,offset,channels=query
    params={'from':day,'offset':offset,'filters':json.dumps([{'channel':ch,'symbols':[market]} for ch in channels])}
    with requests.get(f'https://api.tardis.dev/v1/data-feeds/{venue}',params=params,timeout=(12,25),stream=True) as response:
        response.raise_for_status()
        blob=response.raw.read(2_000_000,decode_content=True)
        assert len(blob)<2_000_000
        (root/(name+'.body')).write_bytes(blob)
        return {'name':name,'status':response.status_code,'url':response.url,'bytes':len(blob),'sha256':sha256(blob).hexdigest(),'signature':blob[:60].decode(errors='replace')}

with ThreadPoolExecutor(max_workers=4) as pool: rows=list(pool.map(fetch,queries))
(root/'raw39-witness-probes.json').write_text(json.dumps(rows[:3],indent=2)+'\n',encoding='utf8')
for row in rows: print(row['name'],row['bytes'],row['sha256'])
