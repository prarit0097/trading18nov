"""Capture only the registered March signal windows, grouping public queries by UTC date."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import gzip
import json

from collect import page

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/repricing_transfer")
PACK=ROOT/"repricing_transfer_minutes.json.gz"
PROTOCOL="2ca02dd2f115e5948b9d44fdfd8cfb3e1858a87ce99884ba3dd7736e95d3acbe"
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
SOURCES=tuple(s for x in SYMS for s in (x,"MARK:"+x))


def verify_freeze():
    assert sha256((ROOT/"repricing_transfer_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL


def fetch(job):
    day,s,times=job
    start=min(times);end=max(times)+660
    path=CACHE/f"{day}-{s.replace(':','-')}.json.gz"
    if not path.exists():
        _,obs=page((s,start,end,"1m"))
        data=sorted([[q["time"],q["open"],q["high"],q["low"],q["close"],q.get("volume") or 0] for q in obs])
        assert len(data)==len({b[0] for b in data})
        assert all(start<=v[0]<end and v[0]%60==0 and 0<v[3]<=min(v[1],v[4])<=max(v[1],v[4])<=v[2] and v[5]>=0 for v in data)
        path.write_bytes(gzip.compress(json.dumps(data,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    buf=path.read_bytes();data=json.loads(gzip.decompress(buf))
    retain={u for t in times for u in range(t,t+601,60)}
    return dict(file=path.name,start=start,end=end,symbol=s,sha256=sha256(buf).hexdigest(),source_rows=len(data),
                bars=[b for b in data if b[0] in retain])


def capture():
    verify_freeze();CACHE.mkdir(parents=True,exist_ok=True)
    src=(ROOT/"residual_newdays_results.json").read_bytes()
    records=json.loads(src)["blocks"]["march"]["observations"]
    dates=defaultdict(list)
    for r in records:dates[r["t"]//86400].append(r["t"])
    assert len(records)==140 and len(dates)==14 and all(len(v)==len(set(v)) for v in dates.values())
    jobs=[(d,s,times) for d,times in sorted(dates.items()) for s in SOURCES]
    with ThreadPoolExecutor(4) as pool:receipts=list(pool.map(fetch,jobs))
    out=dict(protocol=PROTOCOL,source_sha256=sha256(src).hexdigest(),receipts=receipts,clocks=sorted(r["t"] for r in records))
    buf=gzip.compress(json.dumps(out,separators=(",",":"),sort_keys=True,allow_nan=False).encode(),mtime=0)
    if PACK.exists() and PACK.read_bytes()!=buf:raise ValueError("Protected capture changed")
    PACK.write_bytes(buf);print(len(receipts),len(buf),sha256(buf).hexdigest())


if __name__=="__main__":capture()
