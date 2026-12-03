"""Date-batched public India testnet candle receipts for every registered signal."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/option-delta-census")
ENDPOINT="https://cdn-ind.testnet.deltaex.org/v2/history/candles"
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
STREAMS=(*COINS,*("MARK:"+s for s in COINS))
SPEC="f9a99d49422e7b61ebc950f45f168287028a70fccd900e9b65434bb21d856e5d"
KEYS=("time","open","high","low","close","volume")


def read_response(raw,start,end):
    data=json.loads(raw)
    if data.get("success") is not True or not isinstance(data["result"],list):
        raise ValueError("Request did not return a successful candle list")
    result={}
    for row in data["result"]:
        ts=row["time"]
        if not start<=ts<end:
            continue
        if ts%60 or ts in result:
            raise ValueError("Duplicate or off-grid bar")
        o,h,l,c,v=[float(row.get(k) or 0) for k in KEYS[1:]]
        if not all(map(math.isfinite,(o,h,l,c,v))) or not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
            raise ValueError("Invalid OHLCV")
        result[ts]=[ts,o,h,l,c,v]
    return result


def request(task):
    symbol,start,end=task
    url=ENDPOINT+"?"+urlencode(dict(symbol=symbol,resolution="1m",start=start,end=end-1))
    name=f"{symbol.replace(':','_')}-{start}-{end}.json.gz"
    path=CACHE/name
    if path.exists():
        raw=gzip.decompress(path.read_bytes())
        return name,url,raw,read_response(raw,start,end)
    last=None
    for i in range(4):
        try:
            with urlopen(Request(url,headers={"User-Agent":"TradingResearch/1.0"}),timeout=20) as response:
                raw=response.read()
            bars=read_response(raw,start,end)
            tmp=path.with_suffix(".partial")
            tmp.write_bytes(gzip.compress(raw,mtime=0)); tmp.replace(path)
            return name,url,raw,bars
        except (OSError,ValueError) as exc:
            last=exc
            time.sleep(min(4,2**i))
    raise RuntimeError(f"Unresolved request for {symbol} {start}") from last


def run(signals,output):
    days={}
    for event in signals:
        t=event["t"]
        assert t%3600==300 and event["side"] in (-1,1)
        assert event["month"]==datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m")
        day=t//86400*86400
        days.setdefault(day,set()).update(range(t-60,t+660,60))
    control_start=int(datetime(2026,11,18,tzinfo=timezone.utc).timestamp())
    queries={(s,d,d+86400):keys for d,keys in days.items() for s in STREAMS}
    queries[("BTCUSD",control_start,control_start+3600)]=set()
    tape={s:{} for s in STREAMS};receipts=[]
    CACHE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures={pool.submit(request,task):task for task in queries}
        for i,future in enumerate(as_completed(futures),1):
            task=futures[future]
            s,a,b=task
            name,url,raw,rows=future.result()
            is_control=(a==control_start)
            if is_control:
                assert len(rows)>0, "Same-venue positive control returned no bars"
            wanted=queries[task]
            kept=[rows[k] for k in sorted(wanted) if k in rows]
            for r in kept:
                assert r[0] not in tape[s]
                tape[s][r[0]]=r
            receipts.append(dict(symbol=s,start=a,end=b,filename=name,url=url,raw_sha256=sha256(raw).hexdigest(),
                                 rows=len(rows),kept=len(kept),control=is_control))
            if i%60==0: print("Verified date/series responses",i,"of",len(queries),flush=True)
    evidence=dict(spec=SPEC,signals=signals,receipts=sorted(receipts,key=lambda v:(v["start"],v["symbol"])),
                  series={s:sorted(v.values()) for s,v in tape.items()})
    buffer=json.dumps(evidence,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if output.exists() and gzip.decompress(output.read_bytes())!=buffer:
        raise ValueError("Existing source artifact differs")
    if not output.exists(): output.write_bytes(gzip.compress(buffer,mtime=0))
    print("days",len(days),"signals",len(signals),"requests",len(queries),"archive bytes",output.stat().st_size)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--control-only",action="store_true")
    args=p.parse_args()
    assert sha256((ROOT/"option_delta_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    CACHE.mkdir(parents=True,exist_ok=True)
    if args.control_only:
        a=int(datetime(2026,11,18,tzinfo=timezone.utc).timestamp())
        print("Positive control one-hour BTC bars:",len(request(("BTCUSD",a,a+3600))[3]))
    else:
        signals=[{k:r[k] for k in ("t","month","side")} for r in json.loads((ROOT/"option_census_signals.json").read_bytes())["events"]]
        assert [row["t"] for row in signals]==sorted({row["t"] for row in signals})
        run(signals,ROOT/"option_delta_evidence.json.gz")
