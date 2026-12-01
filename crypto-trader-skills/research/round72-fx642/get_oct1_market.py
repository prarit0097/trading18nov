from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from subprocess import run
import json,re
work=[]
for asset in ('BTC','ETH'):
 for venue,product in [('okex',asset+'-USDT'),('okex-futures',asset+'-USD-191004')]:
  for channel in ('book_snapshot_5','trades'):
    name=f'oct1-{product}-{channel}.part.gz'
    addr=f'https://datasets.tardis.dev/v1/{venue}/{channel}/2019/10/01/{product}.csv.gz'
    work.append((name,addr,product,channel))
def fetch_job(args):
 name,url,product,channel=args
 status=run(['curl.exe','-4','-fLsS','--connect-timeout','8','--max-time','24',
     '-D',name+'.headers','-r','0-1048575',url,'-o',name],capture_output=True)
 if status.returncode:
    return {'file':name,'url':url,'error':status.stderr.decode(errors='replace').strip()}
 data=Path(name).read_bytes()
 headers=Path(name+'.headers').read_text(encoding='utf8')
 response=list(re.finditer(r'HTTP/[\d.]+ (\d{3})',headers))[-1][1]
 content_range=re.findall(r'(?im)^content-range:\s*(.+)$',headers)
 print(product,channel,len(data),response,content_range,flush=True)
 if response=='206':
    assert content_range and content_range[-1].startswith('bytes 0-')
    assert len(data)<=1_048_576
 return {'file':name,'url':url,'size':len(data),'sha256':sha256(data).hexdigest(),
         'http_status':int(response),'content_range':content_range,'product':product,'channel':channel}
with ThreadPoolExecutor(max_workers=4) as pool:
 archive=list(pool.map(fetch_job,work))
Path('exact-provider-oct1-market-manifest.json').write_bytes((json.dumps(archive,indent=2)+'\n').encode())
