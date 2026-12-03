"""Capture public production candles, public specs and prespecified March windows."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import gzip
import json
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from option_delta_capture import read_response

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/repricing-public-india")
PUBLIC="https://api.india.delta.exchange/v2"
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
REG="abffdba0d5b32f164ba58d1443b77798beab2f8ff4cbf5a76724d5178b3305b2"
PACK=ROOT/"repricing_public_candles.json.gz"


def cached(url,path):
    if path.exists(): return gzip.decompress(path.read_bytes())
    for attempt in range(4):
        try:
            with urlopen(Request(url,headers={"User-Agent":"MarketResearch/1.0"}),timeout=20) as remote:
                result=remote.read()
            assert json.loads(result)["success"] is True
            tmp=path.with_suffix(".part")
            tmp.write_bytes(gzip.compress(result,mtime=0));tmp.replace(path)
            return result
        except OSError:
            if attempt==3: raise
            time.sleep(2**attempt)


def collect(task):
    s,day,wanted=task
    url=PUBLIC+"/history/candles?"+urlencode(dict(symbol=s,resolution="1m",start=day,end=day+86400-1))
    raw=cached(url,CACHE/(f"{s.replace(':','_')}-{day}.json.gz"))
    bars=read_response(raw,day,day+86400)
    return dict(url=url,s=s,day=day,source_sha256=sha256(raw).hexdigest(),source_rows=len(bars),
                rows=[bars[t] for t in sorted(wanted) if t in bars])


def main():
    assert sha256((ROOT/"repricing_public_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==REG
    CACHE.mkdir(parents=True,exist_ok=True)
    src=(ROOT/"repricing_transfer_results.json").read_bytes()
    events=json.loads(src)["events"]
    assert len(events)==140 and len({r["t"] for r in events})==140
    registry={}
    for s in COINS:
        raw=cached(PUBLIC+"/products/"+s,CACHE/(s+"-spec.json.gz"))
        product=json.loads(raw)["result"]
        registry[s]={k:product[k] for k in ("symbol","id","contract_value","tick_size","taker_commission_rate")}
        registry[s]["raw_sha256"]=sha256(raw).hexdigest()
    days=defaultdict(set)
    for e in events:
        for t in range(e["t"]-3900,e["t"]+660,60): days[t//86400*86400].add(t)
    tasks=[(s,day,times) for day,times in sorted(days.items()) for s in (*COINS,*("MARK:"+k for k in COINS))]
    with ThreadPoolExecutor(4) as pool: responses=list(pool.map(collect,tasks))
    evidence=dict(reg=REG,source_sha256=sha256(src).hexdigest(),specs=registry,responses=responses)
    raw=json.dumps(evidence,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if PACK.exists(): assert gzip.decompress(PACK.read_bytes())==raw
    else: PACK.write_bytes(gzip.compress(raw,mtime=0))
    print(len(responses),"source responses;",sum(len(x["rows"]) for x in responses),"required minute rows;",PACK.stat().st_size,"bytes")


if __name__=="__main__": main()
