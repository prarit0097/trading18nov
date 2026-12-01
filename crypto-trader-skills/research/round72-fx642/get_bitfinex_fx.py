from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from subprocess import run
import json

ms=lambda d:int(datetime(2025,3,d,tzinfo=timezone.utc).timestamp()*1000)
wanted=[(x,x+21_600_000) for x in range(ms(10),ms(12),21_600_000)]
def fetch(bounds):
 start,end=bounds
 url=f'https://api-pub.bitfinex.com/v2/trades/tUSTUSD/hist?start={start}&end={end-1}&limit=10000&sort=1'
 file=Path(f'fx-{start}-{end}.json')
 if not file.exists():
    response=run(['curl.exe','-4','-fLsS','--connect-timeout','8','--max-time','22',url,'-o',str(file)],capture_output=True,check=True)
 payload=file.read_bytes()
 raw=json.loads(payload)
 assert isinstance(raw,list) and all(isinstance(row,list) and len(row)==4 and start<=row[1]<end for row in raw)
 if len(raw)==10000:
    split=(start+end)//2
    assert end-start>1000
    return [*fetch((start,split)),*fetch((split,end))]
 assert all(b[1]>=a[1] for a,b in zip(raw,raw[1:]))
 return [{'start':start,'end':end,'file':file.name,'url':url,'sha256':sha256(payload).hexdigest(),'n':len(raw)}]
with ThreadPoolExecutor(max_workers=4) as e:
  leaves=[record for batch in e.map(fetch,wanted) for record in batch]
assert leaves[0]['start']==ms(10) and leaves[-1]['end']==ms(12)
assert all(x['end']==y['start'] for x,y in zip(leaves,leaves[1:]))
rows=[r for leaf in leaves for r in json.loads(Path(leaf['file']).read_bytes())]
assert len(rows)==len(set(r[0] for r in rows))
assert all(b[1]>=a[1] for a,b in zip(rows,rows[1:]))
Path('bitfinex-2025-chrono-manifest.json').write_bytes((json.dumps(leaves,indent=2)+'\n').encode())
Path('bitfinex-2025-chrono.json').write_bytes((json.dumps(rows,separators=(',',':'))+'\n').encode())
print('official native FX',len(leaves),len(rows),'first/last',rows[0],rows[-1])
