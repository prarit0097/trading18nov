"""Seal one-minute public receipts from the registered Binance/Delta instruments."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from basket_replay import SYMBOLS
from collect import page, utc

ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/crosslead_v2")
PROTOCOL = "a5a5650b378638ff28e8e656510f85ba045fc8ba432b5a132e5b9e065288bd7b"
BLOCKS = {"nov11_20":(utc("2026-11-11"),utc("2026-11-21")),
          "nov22_dec01":(utc("2026-11-22"),utc("2026-12-02")),
          "dec03_prereg":(utc("2026-12-03"),utc("2026-12-03")+2*3600+45*60)}


def freeze_ok():
    content = (ROOT/"crosslead_v2_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    if sha256(content).hexdigest()!=PROTOCOL:
        raise ValueError("Registration changed")


def listed(t):
    return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%d")


def external(sym,start,end):
    qs = urlencode(dict(symbol=sym+"T", interval="1m",startTime=start*1000,endTime=end*1000-1,limit=1500))
    for i in range(3):
        try:
            with urlopen("https://fapi.binance.com/fapi/v1/klines?"+qs,timeout=20) as f:
                values = json.load(f)
            break
        except OSError:
            if i==2: raise
            time.sleep(1+i)
    result=[]
    for r in values:
        if not start*1000<=r[0]<end*1000 or r[0]%60000 or r[6]!=r[0]+59999:
            raise ValueError("Invalid Binance timestamps")
        o,c,q,b=[float(r[k]) for k in (1,4,7,10)]
        if not (o>0 and c>0 and q>=b>=0):
            raise ValueError("Invalid Binance trade summary")
        result.append([r[0]//1000,o,c,q,b])
    return result


def fetch(args):
    key,start,end=args
    if key.startswith("BIN:"):
        records=external(key[4:],start,end)
    else:
        _, bars=page((key,start,end,"1m"))
        records=[[b["time"],b["open"],b["high"],b["low"],b["close"],b.get("volume") or 0] for b in bars]
        if any(not 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] or r[5]<0 for r in records):
            raise ValueError("Invalid Delta OHLCV")
    clocks=[r[0] for r in records]
    if len(clocks)!=len(set(clocks)) or any(t%60 or not start<=t<end for t in clocks):
        raise ValueError("Duplicate or outside registered request")
    return key, sorted(records)


def collect():
    freeze_ok(); CACHE.mkdir(exist_ok=True,parents=True)
    manifest={}
    for label,(first,end) in BLOCKS.items():
        chunks=[]
        # Include embargo and a complete lookback; only score inside the block.
        spans=[(first-3600,first)]+[(t,min(t+86400,end)) for t in range(first,end,86400)]
        for a,b in spans:
            filename=f"{label}-{a}-{b}.json.gz"
            path=CACHE/filename
            if not path.exists():
                names=[prefix+s for prefix in ("BIN:","","MARK:") for s in SYMBOLS]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    raw=dict(pool.map(fetch,[(s,a,b) for s in names]))
                encoded=json.dumps(raw,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
                packed=gzip.compress(encoded,mtime=0)
                tmp=path.with_suffix(".part");tmp.write_bytes(packed);tmp.replace(path)
            buf=path.read_bytes()
            raw=json.loads(gzip.decompress(buf))
            chunks.append(dict(file=filename,start=a,end=b,sha256=sha256(buf).hexdigest(),
                               rows={s:len(v) for s,v in raw.items()}))
        manifest[label]=chunks
        print(label,"verified chunks",len(chunks),flush=True)
    (ROOT/"crosslead_v2_manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf8")


if __name__=="__main__":
    collect()
