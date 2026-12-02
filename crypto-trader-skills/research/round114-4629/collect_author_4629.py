from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json

p=Path(__file__).resolve().parent
urls={
 'index':'https://www.fmz.com/strategy/322094',
 'sibling-1':'https://www.fmz.com/strategy/322060',
 'sibling-2':'https://www.fmz.com/strategy/322284',
 'sibling-2-live':'https://www.fmz.com/robot/367613',
}
def pull(task):
    name,url=task
    try:
        try:
            response=urlopen(Request(url,headers={'User-Agent':'Public historical source research'}),timeout=8)
        except HTTPError as e:
            response=e
        with response as r:
            data=r.read(2_000_000)
            meta=dict(url=url,final_url=r.url,status=r.status,bytes=len(data),sha256=sha256(data).hexdigest())
        p.joinpath(name+'.body').write_bytes(data)
    except Exception as e:
        meta=dict(url=url,error=repr(e))
    return name,meta
archive_queries={}
for name in ('sibling-1','sibling-2','sibling-2-live'):
    for date in ('20211016','20211101','20220201'):
        archive_queries[f'lookup-{name}-{date}']='https://archive.org/wayback/available?'+urlencode({'url':urls[name],'timestamp':date})
with ThreadPoolExecutor(max_workers=14) as pool:
    receipts=dict(pool.map(pull,(urls | archive_queries).items()))
archive={}
for name,record in receipts.items():
    if name.startswith('lookup-') and record.get('status')==200:
        item=json.loads(p.joinpath(name+'.body').read_bytes()).get('archived_snapshots',{}).get('closest')
        record['capture']=item
        if item:
            date=item['timestamp']
            label=name.removeprefix('lookup-').rsplit('-',1)[0]
            archive[f'archive-{label}-{date}']=item['url'].replace('http://web.archive.org','https://web.archive.org').replace(f'/{date}/',f'/{date}id_/')
with ThreadPoolExecutor(max_workers=6) as pool:
    receipts.update(dict(pool.map(pull,archive.items())))
p.joinpath('capture-receipts.json').write_bytes((json.dumps(receipts,indent=2)+'\n').encode())
for name,row in receipts.items():
    print(name,row.get('status'),row.get('bytes'),(row.get('capture') or {}).get('timestamp',''),row.get('error',''))
