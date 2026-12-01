import concurrent.futures,datetime,hashlib,json,pathlib,sys
from urllib.request import Request,urlopen
s=pathlib.Path(sys.argv[1]); days=sys.argv[2:]; jobs=[]
for d in days:
 d0=(datetime.date.fromisoformat(d)-datetime.timedelta(days=1)).isoformat()
 jobs.append((f'{d0}-bybit-official-trades.csv.gz',f'https://public.bybit.com/trading/BTCUSD/BTCUSD{d0}.csv.gz'))
 for k in ('trades','incremental_book_L2','derivative_ticker','quotes'):
  jobs.append((f'{d}-bybit-{k}.csv.gz',f"https://datasets.tardis.dev/v1/bybit/{k}/{d.replace('-', '/')}/BTCUSD.csv.gz"))
def get(v):
 n,url=v; path=s/n; h=hashlib.sha256(); length=0
 with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=45) as r,path.open('wb') as out:
  assert r.status==200,(n,r.status)
  while chunk:=r.read(1<<20):
   out.write(chunk); h.update(chunk); length+=len(chunk)
  assert length==int(r.headers['Content-Length'])
 ret={'name':n,'url':url,'bytes':length,'sha256':h.hexdigest()}; print(json.dumps(ret),flush=True); return ret
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
 results=list(ex.map(get,jobs)); (s/'bybit-raw-provenance.json').write_text(json.dumps(results,indent=2))
