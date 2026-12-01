"""Fetch dated native Binance/Huobi spot books and prints for the exact actor."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import file_digest
from urllib.request import urlopen, Request
import gzip
import json

ROOT=Path(__file__).parent
DAY="2020-04-01"
VENUES=("binance","huobi")
KINDS=("book_snapshot_5","trades")

def download(spec):
    v,k=spec
    addr=f"https://datasets.tardis.dev/v1/{v}/{k}/2020/04/01/BTCUSDT.csv.gz"
    file=ROOT/f"{DAY}-{v}-BTCUSDT-{k}.csv.gz"
    if not file.exists():
        temp=file.with_suffix(".part")
        with urlopen(Request(addr,headers={"User-Agent":"offline-market-research"}),timeout=45) as source,temp.open("wb") as out:
            for block in iter(lambda:source.read(1048576),b""):
                out.write(block)
        temp.replace(file)
    with gzip.open(file,"rt",encoding="ascii") as s:
        assert s.readline().startswith("exchange,symbol,")
        assert s.readline().startswith(v+",BTCUSDT,")
    with file.open("rb") as s:
        digest=file_digest(s,"sha256").hexdigest()
    return f"{v}/{k}",{"filename":file.name,"bytes":file.stat().st_size,"sha256":digest,"url":addr}

if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        refs=dict(pool.map(download,((v,k) for v in VENUES for k in KINDS)))
    (ROOT/"tapes3886.json").write_text(json.dumps(refs,indent=2)+"\n",encoding="utf8",newline="\n")
    print(refs,flush=True)
