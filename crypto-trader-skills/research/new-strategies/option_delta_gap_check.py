"""Repeat older empty calls with alternate actual request widths and resolutions."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import json
from urllib.parse import urlencode
from urllib.request import urlopen
from option_delta_capture import CACHE, ROOT, STREAMS, ENDPOINT


def fetch(task):
    symbol,res,start,end=task
    url=ENDPOINT+"?"+urlencode(dict(symbol=symbol,resolution=res,start=start,end=end-1))
    path=CACHE/f"check-{symbol.replace(':','_')}-{res}-{start}-{end}.json.gz"
    if not path.exists():
        with urlopen(url,timeout=15) as response:
            raw=response.read()
        json.loads(raw)
        path.write_bytes(gzip.compress(raw,mtime=0))
    data=gzip.decompress(path.read_bytes())
    payload=json.loads(data)
    assert payload["success"] is True
    rows=payload["result"]
    assert all(start<=r["time"]<end for r in rows)
    return dict(symbol=symbol,resolution=res,start=start,end=end,url=url,rows=len(rows),
                digest=sha256(data).hexdigest(),payload=payload)


if __name__=="__main__":
    events=json.loads((ROOT/"option_census_signals.json").read_bytes())["events"]
    dates=sorted({v["t"]//86400*86400 for v in events})
    checks=[(s,"5m",d,d+86400) for d in dates for s in STREAMS]
    checks.extend([("BTCUSD","1m",v["t"]-60,v["t"]+660) for v in events])
    checks.extend([(s,"5s",v["t"]-60,v["t"]+660) for v in events for s in ("BTCUSD","ETHUSD")])
    with ThreadPoolExecutor(max_workers=5) as pool:
        receipts=list(pool.map(fetch,checks))
    destination=ROOT/"option_delta_gap_receipts.json.gz"
    content=json.dumps(receipts,sort_keys=True,separators=(",",":")).encode()
    if destination.exists():
        assert gzip.decompress(destination.read_bytes())==content
    else:
        destination.write_bytes(gzip.compress(content,mtime=0))
    for resolution in ("1m","5m","5s"):
        rows=[r for r in receipts if r["resolution"]==resolution]
        print(resolution,len(rows),"requests,",sum(r["rows"] for r in rows),"returned bars")
