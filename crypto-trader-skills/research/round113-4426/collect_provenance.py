from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json

p=Path(__file__).resolve().parent
archive_paths={
 'publisher':'www.fmz.com/strategy/201963',
 'futures-api':'binance-docs.github.io/apidocs/futures/en/',
}
target_dates={
 'publisher':('20200424','20200503','20200601','20201201','20210601'),
 'futures-api':('20200424','20200601'),
}
sources={
 'position-mode':'https://www.binance.com/en/support/announcement/detail/360041952611',
 'usd-m-change-log':'https://developers.binance.com/docs/derivatives/usds-margined-futures/change-log',
 'public-publisher':'https://www.fmz.com/strategy/201963',
 'related-research':'https://www.fmz.com/digest-topic/5364',
}
def get(url):
    try:
        with urlopen(Request(url,headers={'User-Agent':'Public strategy research'}),timeout=9) as r:
            raw=r.read(2_000_000)
            return dict(url=url,final_url=r.url,status=r.status,sha256=sha256(raw).hexdigest(),bytes=len(raw)),raw
    except Exception as e:
        return dict(url=url,error=repr(e)),b''

def discover(task):
    name,date=task
    request='https://archive.org/wayback/available?'+urlencode({'url':archive_paths[name],'timestamp':date})
    result,raw=get(request)
    if raw:
        result['capture']=json.loads(raw).get('archived_snapshots',{}).get('closest')
    return name,date,result

tasks=[(name,date) for name,dates in target_dates.items() for date in dates]
with ThreadPoolExecutor(max_workers=9) as pool:
    records=list(pool.map(discover,tasks))
p.joinpath('archive-discovery.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
for name,_,record in records:
    snap=record.get('capture')
    if snap:
        stamp=snap['timestamp']
        sources[f'{name}-{stamp}']=f'https://web.archive.org/web/{stamp}id_/https://{archive_paths[name]}'

def pull(task):
    name,url=task
    result,raw=get(url)
    if raw:
        p.joinpath(name+'.html').write_bytes(raw)
    return name,result
with ThreadPoolExecutor(max_workers=9) as pool:
    receipts=dict(pool.map(pull,sources.items()))
p.joinpath('source-receipts.json').write_text(json.dumps(receipts,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipts,ensure_ascii=False,indent=2))
