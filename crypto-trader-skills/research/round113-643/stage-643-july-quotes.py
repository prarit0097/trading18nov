import csv,gzip,hashlib,json,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
root=Path(sys.argv[1])
assert (root/"protocol.md").is_file()
def fetch(sym):
 url=f"https://datasets.tardis.dev/v1/okex-futures/quotes/2020/07/01/{sym}.csv.gz"
 path=root/(sym+".csv.gz")
 if not path.exists():
  with urlopen(url,timeout=20) as response:
   assert response.status==200
   raw=response.read(80_000_001)
  assert len(raw)<=80_000_000 and raw[:2]==b"\x1f\x8b"
  path.write_bytes(raw)
 with gzip.open(path,"rt",encoding="ascii") as stream:
  reader=csv.reader(stream)
  assert next(reader)==["exchange","symbol","timestamp","local_timestamp","ask_amount","ask_price","bid_price","bid_amount"]
  assert next(reader)[:2]==["okex-futures",sym]
 return {"symbol":sym,"url":url,"file":path.name,"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
symbols=[f"{a}-USD-{e}" for a in ("BTC","ETH") for e in ("200703","200710","200925")]
with ThreadPoolExecutor(max_workers=6) as workers:
 o=list(workers.map(fetch,symbols))
(root/"quotes-receipts.json").write_text(json.dumps(o,indent=2)+"\n",encoding="utf-8",newline="\n")
print([(x["symbol"],x["bytes"]) for x in o])
