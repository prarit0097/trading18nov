import requests
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
base="https://datasets.tardis.dev/v1/deribit"
api="https://www.deribit.com/api/v2/public/get_funding_rate_history"
opt="BTC-25JUN21-12000-C"
perp="BTC-PERPETUAL"
cases={"normalizer.ts":("https://raw.githubusercontent.com/tardis-dev/tardis-node/master/src/mappers/deribit.ts",None)}
for m in ("04","05","06"):
 d=f"2021/{m}/01"
 if m!="04":
  for label,kind,inst in [("perp-quotes","quotes",perp),("perp-ticker","derivative_ticker",perp),("option-quotes","quotes",opt),("option-l2","incremental_book_L2",opt)]:
   cases[f"{label}-{m}.csv.gz"]=(f"{base}/{kind}/{d}/{inst}.csv.gz",None)
 start=int(datetime.fromisoformat(f"2021-{m}-01T00:00:00+00:00").timestamp()*1000)
 cases[f"official-funding-{m}.json"]=(api,dict(instrument_name=perp,start_timestamp=start,end_timestamp=start+86400000))
def f(t):
 name,(u,p)=t
 try:
  r=requests.get(u,params=p,timeout=22);print(name,r.status_code,len(r.content),flush=True)
  if r.ok and (not name.endswith(".gz") or r.content.startswith(b"\x1f\x8b")):Path(name).write_bytes(r.content)
 except Exception as e:print(name,repr(e),flush=True)
with ThreadPoolExecutor(max_workers=5) as p:list(p.map(f,cases.items()))
