from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote,urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json

root = Path(__file__).resolve().parent
targets = {
 'github-repositories':'https://api.github.com/search/repositories?'+urlencode({'q':'Botvstools OR botvs_tools in:name'}),
 'github-author-alinwo':'https://api.github.com/users/alinwo/repos?per_page=100',
 'github-author-coin989':'https://api.github.com/users/coin989/repos?per_page=100',
 'gitee-author-alinwo':'https://gitee.com/api/v5/users/alinwo/repos?per_page=100',
 'gitee-author-coin989':'https://gitee.com/api/v5/users/coin989/repos?per_page=100',
 'source-archive-origin':'https://archive.softwareheritage.org/api/1/origin/search/botvstools/?limit=20',
 'source-archive-origin-alias':'https://archive.softwareheritage.org/api/1/origin/search/botvs_tools/?limit=20',
 'author-cnblogs-feed':'https://www.cnblogs.com/alinwo/rss/',
 'fmz-calendar-publisher':'https://www.fmz.com/strategy/157635',
 'fmz-turtle-publisher':'https://www.fmz.com/strategy/157372',
 'fmz-ema-publisher':'https://www.fmz.com/strategy/203272',
}

def capture(task):
    name, url=task
    try:
        try:
            result=urlopen(Request(url, headers={'User-Agent':'Public historical source research','Accept':'application/json, text/html, application/rss+xml'}),timeout=7)
        except HTTPError as e:
            result=e
        with result as r:
            body=r.read(1_250_000)
            artifact=dict(url=url, final_url=r.url,status=r.status, bytes=len(body), sha256=sha256(body).hexdigest())
        (root/f'{name}.body').write_bytes(body)
    except Exception as e:
        artifact=dict(url=url,error=repr(e))
    return name,artifact

with ThreadPoolExecutor(max_workers=12) as pool:
    receipts=dict(pool.map(capture, targets.items()))
(root/'index-receipts.json').write_bytes((json.dumps(receipts,indent=2)+'\n').encode())
for name, record in receipts.items():
    print(name, record.get('status'), record.get('bytes'), record.get('error',''))
    if name.startswith(('source-','github-','gitee-')) and record.get('bytes'):
        payload=(root/f'{name}.body').read_bytes()
        try:
            result=json.loads(payload)
            if isinstance(result,list):
                print('  ', [x.get('full_name',x.get('url')) for x in result])
            else:
                print('  ', result.get('total_count'), result.get('message'), [x['full_name'] for x in result.get('items',[])])
        except ValueError:
            print('  ',payload[:150])
