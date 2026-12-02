from check_indexes import capture, root
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import urlopen
import json

candidates = {
 'github-author-gists':'https://api.github.com/users/alinwo/gists?per_page=100',
 'github-author-repository-parent':'https://api.github.com/repos/alinwo/documentation-examples',
 'original-template-public-rest':'https://www.pcclean.io/wp-json/wp/v2/wpdmpro/5404',
 'original-template-public-rest-alt':'https://www.pcclean.io/?rest_route=%2Fwp%2Fv2%2Fwpdmpro%2F5404',
}
for key,sid in [('cal',157635),('turtle',157372),('ema',203272)]:
    for date in ('20190718','20200301','20200901'):
        candidates[f'avail-{key}-{date}']='https://archive.org/wayback/available?'+urlencode({'url':f'www.fmz.com/strategy/{sid}', 'timestamp':date})
with ThreadPoolExecutor(max_workers=15) as pool:
    records=dict(pool.map(capture,candidates.items()))
archives={}
for key,record in records.items():
    if key.startswith('avail-') and record.get('status')==200:
        data=json.loads(root.joinpath(key+'.body').read_bytes())
        capture_info=data.get('archived_snapshots',{}).get('closest')
        record['snapshot']=capture_info
        if capture_info:
            role=key.split('-')[1]
            stamp=capture_info['timestamp']
            archives[f'archive-{role}-{stamp}']=capture_info['url'].replace('http://web.archive.org','https://web.archive.org').replace(f'/{stamp}/',f'/{stamp}id_/')
with ThreadPoolExecutor(max_workers=10) as pool:
    records.update(dict(pool.map(capture, archives.items())))
(root/'related-index-receipts.json').write_bytes((json.dumps(records,indent=2)+'\n').encode())
for key,rec in records.items():
    print(key,rec.get('status'),rec.get('bytes'),(rec.get('snapshot') or {}).get('timestamp',''))
