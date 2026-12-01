import concurrent.futures, gzip, hashlib, json, pathlib, sys, time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

scratch=pathlib.Path(sys.argv[1]); windows={'2021-03-01':(0,60),'2021-07-01':(400,440)}

def get(job):
 day,minute=job
 query=urlencode({'from':day,'offset':minute,'filters':'[{"channel":"liquidation"}]'})
 url='https://api.tardis.dev/v1/data-feeds/bitmex?'+query
 filename=f'{day}-bitmex-liquidation-{minute:04}.ndjson'; path=scratch/filename
 for n in range(4):
  try:
   with urlopen(Request(url,headers={'Accept-Encoding':'gzip','User-Agent':'Mozilla/5.0'}),timeout=20) as r:
    assert r.status==200,(url,r.status)
    payload=r.read()
    if r.headers.get('Content-Length') is not None: assert len(payload)==int(r.headers['Content-Length'])
    assert r.headers.get('Content-Encoding')=='gzip',(url,r.headers)
   decoded=gzip.decompress(payload); path.write_bytes(decoded)
   return {'day':day,'minute':minute,'url':url,'filename':filename,'body_sha256':hashlib.sha256(decoded).hexdigest(),'rows':len(decoded.splitlines()),'compressed_bytes':len(payload)}
  except Exception:
   if n==3: raise
   time.sleep(0.5 * 2**n)
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
 rows=list(pool.map(get,[(d,m) for d,(a,b) in windows.items() for m in range(a,b)]))
(scratch/'bitmex-raw-provenance.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print({d:sum(x['rows'] for x in rows if x['day']==d) for d in windows},flush=True)
