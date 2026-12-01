from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from subprocess import run
from hashlib import sha256
import json,datetime

root=Path(__file__).resolve().parent
cdx=json.loads((root/'cmc-cdx-generic.json').read_bytes())[1:]
target=[r for r in cdx if '2019'<=r[1]<'2021']
def fetch(row):
 url='https://web.archive.org/web/'+row[1]+'id_/'+row[2]
 file=root/f'v2-full-cmc-{row[1]}.json'
 command=['curl.exe','-4','-fLsS','--connect-timeout','8','--max-time','30','-D',str(file)+'.headers',url,'-o',str(file)]
 proc=run(command,capture_output=True)
 if proc.returncode:return {'capture':row[1],'url':url,'error':proc.stderr.decode(errors='replace').strip()}
 raw=file.read_bytes()
 try:
  payload=json.loads(raw)
  hit=payload['data']['825']
  assert hit['id']==825 and hit['symbol']=='USDT'
  provider_quote=hit['quotes']['USD']['price']
  assert 0.9<provider_quote<1.2
  print(row[1],provider_quote,hit.get('last_updated'),payload.get('metadata',{}).get('timestamp'),flush=True)
  return {'capture':row[1],'url':url,'payload_sha256':sha256(raw).hexdigest(),'file':file.name,
      'v2_tether':hit,'metadata':payload.get('metadata',{})}
 except (ValueError,KeyError,TypeError) as e:
  return {'capture':row[1],'url':url,'payload_sha256':sha256(raw).hexdigest(),'parse_failure':str(e)}
with ThreadPoolExecutor(max_workers=4) as pool:
 rows=list(pool.map(fetch,target))
(root/'cmc-exact-v2-legacy-tether.json').write_bytes((json.dumps(rows,indent=2)+'\n').encode())
print('Verified legacy full-ticker CMC samples',sum('v2_tether' in x for x in rows))
