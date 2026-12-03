"""Capture the prespecified spread features and matched public Delta minute windows."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from math import isfinite, log
from pathlib import Path
from statistics import median
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile

import alt_public_capture as production
from crosslead_v2 import load
import holdout_calendar as history
from peer_public_capture import source_job

ROOT = Path(__file__).resolve().parent
DIR = Path("F:/Trade-research-scratch/calendar_impulse")
PROTO = "408c1e2a769e04d329f01b37cf55e5df5e5b0f2330fd5ac5cb4f5c01b043bdc1"
PACK = ROOT/"calendar_impulse_inputs.json.gz"
S = ("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
NAMES = S+tuple("MARK:"+s for s in S)
KEYS=("time","open","high","low","close","volume")
BLOCKS = {"sep25":("2025-09-01",15,"250926"),"nov25":("2025-11-01",15,"251226"),
          "nov11_20":("2026-11-11",10,"261225"),"nov22_dec01":("2026-11-22",10,"261225")}


def digest(raw):return sha256(raw).hexdigest()


def freeze():
    assert digest((ROOT/"calendar_impulse_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO


def serial(x):return json.dumps(x,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


def markets(expiry):
    return [s+suffix for s in ("BTCUSDT","ETHUSDT") for suffix in ("","_"+expiry)]


def clock_grid(first,days):
    t=history.utc_date(first)
    return [v for v in range(t,t+days*86400,300) if v%3600 in (300,1200,2100)]


def fetch(url):
    for attempt in range(4):
        try:
            with urlopen(url,timeout=18) as f:return f.read()
        except OSError:
            if attempt==3:raise
            time.sleep(1+attempt)


def external(job):
    symbol,day=job;label=datetime.fromtimestamp(day,timezone.utc).date().isoformat()
    name=f"{symbol}-5m-{label}.zip"
    url="https://data.binance.vision/data/futures/um/daily/klines/"+symbol+"/5m/"+name
    dest=DIR/name;check=DIR/(name+".CHECKSUM")
    if not check.exists():check.write_bytes(fetch(url+".CHECKSUM"))
    expected,filename=check.read_text().strip().split()
    assert filename.lstrip("*")==name
    if not dest.exists():
        buf=fetch(url);assert digest(buf)==expected
        dest.write_bytes(buf)
    buf=dest.read_bytes();assert digest(buf)==expected
    with ZipFile(BytesIO(buf)) as archive:
        assert archive.namelist()==[name[:-3]+"csv"]
        with archive.open(archive.namelist()[0]) as f:
            data=list(csv.reader(TextIOWrapper(f,encoding="utf8")))
    rows=[]
    for row in data:
        if row[0].lower()=="open_time":continue
        a,b=int(row[0]),int(row[6]);z=1000 if a<10**14 else 1_000_000
        assert a%z==0 and a//z%300==0 and b//z==a//z+299 and day<=a//z<day+86400
        o,c,v=map(float,(row[1],row[4],row[5]))
        assert all(isfinite(x) for x in (o,c,v)) and min(o,c)>0 and v>=0
        rows.append([a//z,o,c,v])
    assert len(set(r[0] for r in rows))==len(rows)
    return symbol,rows,dict(url=url,sha256=expected,rows=len(rows),day=day,symbol=symbol)


def prediction(t,external_data,expiry):
    anchors={}
    for base in ("BTCUSDT","ETHUSDT"):
        diff=[]
        for end in range(t-11100,t-299,900):
            # Thirteen disjoint intervals, each containing three completed five-minute candles.
            sides=[]
            for symbol in (base+"_"+expiry,base):
                bars=[external_data[symbol].get(u) for u in range(end-900,end,300)]
                if any(r is None for r in bars):return "missing_input",None,{}
                if any(r[3]<=0 for r in bars):return "inactive_input",None,{}
                sides.append(log(bars[-1][2]/bars[0][1]))
            diff.append(sides[0]-sides[1])
        assert len(diff)==13 and end==t-300
        anchors[base]=[diff[-1],median(map(abs,diff[:-1]))]
    a,b=anchors.values()
    if a[0]*b[0]<=0:return "nonconcordant",None,anchors
    if any(abs(x)<=m for x,m in anchors.values()):return "below_median",None,anchors
    return "signal",(1 if a[0]>0 else -1),anchors


def old_venue(venue,days,ref):
    series=defaultdict(list);receipts=[]
    for day,minutes in sorted(days.items()):
        for s in NAMES:
            kind="mark" if s.startswith("MARK:") else "trade";coin=s.removeprefix("MARK:")
            key=(venue,kind,coin,day)
            record=ref[key]
            f=history.CACHE/f"{venue}_{kind}_{coin}_{day}.gz"
            raw=gzip.decompress(f.read_bytes())
            assert digest(raw)==record["raw_sha256"]==f.with_suffix(".sha256").read_text()
            obj=json.loads(raw);assert obj["success"] is True
            allowed=history.decode(record["valid_mask"])
            selected=[r for r in obj["result"] if r["time"] in minutes and
                      ((allowed>>((r["time"]-day)//60))&1)]
            series[s].extend([[r[k] for k in KEYS[:-1]]+[r.get("volume") or 0] for r in selected])
            receipts.append(dict(url=record["url"],sha256=digest(raw),symbol=s,day=day,rows=len(selected)))
    return dict(series=dict(series),receipts=receipts)


def capture():
    freeze();DIR.mkdir(parents=True,exist_ok=True)
    production.CACHE=DIR
    ref=json.loads(gzip.decompress(history.PACK.read_bytes()))
    rows=ref if isinstance(ref,list) else ref["records"]
    old={(r["venue"],r["kind"],r["s"],r["start"]):r for r in rows}
    source=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    meta=json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    output=dict(protocol=PROTO,products={k:meta[k+"_products"] for k in ("demo","production")},
                products_receipts=meta["production_product_receipts"],blocks={})
    for label,(first,day_count,expiry) in BLOCKS.items():
        grid=clock_grid(first,day_count); t0=history.utc_date(first)
        jobs=[(s,day) for s in markets(expiry) for day in range(t0-86400,t0+day_count*86400,86400)]
        with ThreadPoolExecutor(8) as pool: data=list(pool.map(external,jobs))
        bins=defaultdict(dict);bin_ref=[]
        for symbol,rows,receipt in data:
            bin_ref.append(receipt)
            for r in rows:
                assert r[0] not in bins[symbol]
                bins[symbol][r[0]]=r
        needed=defaultdict(set);lo=min(grid)-12000;hi=max(grid)-300
        for t in grid:
            state,_,_=prediction(t,bins,expiry)
            if state=="signal":
                for z in range(t-60,t+601,60):needed[(z//86400)*86400].add(z)
        part=dict(binance={s:[v for z,v in sorted(tape.items()) if lo<=z<hi] for s,tape in bins.items()},binance_receipts=bin_ref)
        if first.startswith("2025"):
            for v in ("production","demo"):part[v]=old_venue(v,needed,old)
        else:
            demo=load(label,source)
            minutes=set().union(*needed.values()) if needed else set()
            part["demo"]=dict(series={s:[[q[k] for k in KEYS] for z in sorted(minutes) if (q:=demo[s].get(z))] for s in NAMES},receipts=source[label])
            with ThreadPoolExecutor(6) as p:replies=list(p.map(source_job,[(s,"1m",m) for m in needed.values() for s in NAMES]))
            series=defaultdict(list)
            for r in replies:series[r["symbol"]].extend(r.pop("rows"))
            part["production"]=dict(series=dict(series),receipts=replies)
        output["blocks"][label]=part
        print(label,len(grid),len(needed),flush=True)
    raw=gzip.compress(serial(output),mtime=0)
    if PACK.exists():assert raw==PACK.read_bytes()
    else:PACK.write_bytes(raw)
    print(len(raw),digest(raw))


if __name__=="__main__":capture()

