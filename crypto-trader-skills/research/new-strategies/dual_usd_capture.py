"""Archive only public five-minute Coinbase USD candles for the two fixed windows."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from crosslead_v2_capture import BLOCKS,ROOT
from basket_replay import SYMBOLS

CACHE=Path("F:/Trade-research-scratch/dual-usd")
DEST=ROOT/"dual_usd_spot.json.gz"
BLOCKS={k:BLOCKS[k] for k in ("nov11_20","nov22_dec01")}
PAIRS=[s[:-3]+"-USD" for s in SYMBOLS]+["USDT-USD"]


def iso(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat()


def page(job):
    label,pair,a,b=job
    path=CACHE/f"{pair}-{a}-{b}.json"
    url=f"https://api.exchange.coinbase.com/products/{pair}/candles?"+urlencode(
        dict(start=iso(a),end=iso(b-1),granularity=300))
    if not path.exists():
        for attempt in range(3):
            try:
                with urlopen(Request(url,headers={"User-Agent":"TradingResearch/1"}),timeout=15) as f:
                    raw=f.read()
                if not isinstance(json.loads(raw),list):raise ValueError("Invalid candle payload")
                path.write_bytes(raw)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(2**attempt)
    raw=path.read_bytes();rows={}
    for ts,lo,hi,o,c,v in json.loads(raw):
        if not a<=ts<b: continue
        assert ts%300==0 and ts not in rows and all(map(isfinite,(lo,hi,o,c,v))) and 0<lo<=min(o,c)<=max(o,c)<=hi and v>=0
        rows[ts]=[ts,c,v]
    return label,pair,dict(url=url,rows=len(rows),start=a,end=b,sha256=sha256(raw).hexdigest()),list(rows.values())


def collect():
    CACHE.mkdir(exist_ok=True,parents=True)
    ranges=[(k,p,t,min(b,t+86400)) for k,(a,b) in BLOCKS.items() for p in PAIRS for t in range(a-3600,b,86400)]
    data={k:{p:[] for p in PAIRS} for k in BLOCKS};sources=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for label,p,src,rows in pool.map(page,ranges):
            sources.append(src);data[label][p].extend(rows)
    for per in data.values():
        for rows in per.values():
            rows.sort()
            assert len(rows)==len({r[0] for r in rows})
    blob=gzip.compress(json.dumps(dict(blocks=data,sources=sources),separators=(",",":")).encode(),mtime=0)
    if DEST.exists(): assert DEST.read_bytes()==blob
    else: DEST.write_bytes(blob)
    print({k:{p:len(r) for p,r in v.items()} for k,v in data.items()})


if __name__=="__main__":collect()
