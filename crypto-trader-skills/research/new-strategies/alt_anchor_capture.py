"""Capture public BTC anchors and the Delta minutes needed at confirmed clocks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from io import BytesIO,TextIOWrapper
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from zipfile import ZipFile
import csv
import gzip
import json

from collect import page,utc

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/alt_anchor")
PROTOCOL="81d22c7b5bbcfcdd5efa57e86d1e06451e148a96bf68cf2a91ee7420c62eeca1"
COINS=("ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
NAMES=(*COINS,*("MARK:"+s for s in (*COINS,"BTCUSD")))
BLOCKS={"march":(utc("2026-03-16"),utc("2026-03-30")),"november":(utc("2026-11-11"),utc("2026-11-25"))}
PACK=ROOT/"alt_anchor_inputs.json.gz"


def freeze():
    assert sha256((ROOT/"alt_anchor_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL


def grid(a,b):
    return [t for t in range(a,b-600,300) if t%3600 in (300,1200,2100)]


def marketfile(kind,date):
    venue="spot" if kind=="spot" else "futures/um"
    span="monthly" if len(date)==7 else "daily"
    name=f"BTCUSDT-5m-{date}.zip";url=f"https://data.binance.vision/data/{venue}/{span}/klines/BTCUSDT/5m/{name}"
    archive=CACHE/f"{kind}-{name}";checksum=archive.with_suffix(".sha256")
    if not checksum.exists():
        with urlopen(url+".CHECKSUM",timeout=25) as r:digest=r.read().decode().split()[0]
        assert len(digest)==64;checksum.write_text(digest,encoding="ascii")
    if not archive.exists():
        with urlopen(url,timeout=25) as r:data=r.read()
        assert sha256(data).hexdigest()==checksum.read_text().strip();archive.write_bytes(data)
    data=archive.read_bytes();digest=sha256(data).hexdigest();assert digest==checksum.read_text()
    ticks={}
    with ZipFile(BytesIO(data)) as z:
        assert len(z.namelist())==1
        for row in csv.reader(TextIOWrapper(z.open(z.namelist()[0]),encoding="utf8")):
            if not row[0].isdigit():continue
            ost=int(row[0]); scale=1000000 if ost>10**15 else 1000;t=ost//scale
            assert ost%scale==0 and t%300==0 and int(row[6])==ost+300*scale-1 and t not in ticks
            ticks[t]=[float(row[1]),float(row[4]),float(row[5])]
    return ticks,dict(url=url,checksum_url=url+".CHECKSUM",sha256=digest,total_rows=len(ticks))


def btc(spot,perp,t):
    moves=[]
    for series in (spot,perp):
        b=[series.get(u) for u in (t-1200,t-900,t-600)]
        if not all(b) or any(v[2]<=0 for v in b):return "external_unavailable",None,None
        moves.append(b[-1][1]/b[0][0]-1)
    if moves[0]*moves[1]<=0:return "external_disagreement",None,moves
    impulse=min(abs(x) for x in moves)
    if impulse<=.00267:return "external_below_stress",None,moves
    return "confirmed",impulse*(1 if moves[0]>0 else -1),moves


def delta(job):
    day,s,needed=job
    lo,hi=min(needed),max(needed)+60
    p=CACHE/f"{s.replace(':','-')}-{lo}-{hi}.json.gz"
    if not p.exists():
        # Maximum single-day span is < 1,500 minute candles even across an adjacent midnight.
        _,rows=page((s,lo,hi,"1m"))
        values=sorted([[r["time"],r["open"],r["high"],r["low"],r["close"],r.get("volume") or 0] for r in rows])
        assert len({v[0] for v in values})==len(values) and hi-lo<=1500*60
        assert all(lo<=v[0]<hi and v[0]%60==0 and 0<v[3]<=min(v[1],v[4])<=max(v[1],v[4])<=v[2] and v[5]>=0 for v in values)
        p.write_bytes(gzip.compress(json.dumps(values,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    buf=p.read_bytes();raw=json.loads(gzip.decompress(buf))
    return dict(symbol=s,start=lo,end=hi,sha256=sha256(buf).hexdigest(),source_rows=len(raw),
                rows=[v for v in raw if v[0] in needed])


def run():
    freeze();CACHE.mkdir(exist_ok=True,parents=True);periods={}
    for label,(a,b) in BLOCKS.items():
        month=datetime.fromtimestamp(a,timezone.utc).strftime("%Y-%m");clocks=grid(a,b)
        refs={};external={};needed={u for t in clocks for u in (t-1200,t-900,t-600)}
        for k in ("spot","perp"):
            try:
                series,receipt=marketfile(k,month);refs[k]=[receipt]
            except HTTPError as err:
                if err.code!=404:raise
                days=sorted({datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%d") for t in needed})
                with ThreadPoolExecutor(3) as pool:slices=list(pool.map(lambda date:marketfile(k,date),days))
                series={};refs[k]=[]
                for part,receipt in slices:
                    assert not (part.keys() & series.keys())
                    series.update(part);refs[k].append(receipt)
            external[k]={u:series[u] for u in sorted(needed) if u in series}
        confirmed=[t for t in clocks if btc(external["spot"],external["perp"],t)[0]=="confirmed"]
        days={}
        for t in confirmed:
            bucket=days.setdefault(t//86400,set());bucket.update(range(t-1200,t+601,60))
        jobs=[(d,s,used) for d,used in sorted(days.items()) for s in NAMES]
        with ThreadPoolExecutor(4) as pool:receipts=list(pool.map(delta,jobs))
        periods[label]=dict(external_archives=refs,external=external,clocks=clocks,delta=receipts)
        print(label,len(clocks),len(confirmed),len(jobs),flush=True)
    capsule=dict(protocol=PROTOCOL,periods=periods,product_sha256=sha256((ROOT/"rotation_five_receipts.json").read_bytes()).hexdigest())
    buf=gzip.compress(json.dumps(capsule,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if PACK.exists() and PACK.read_bytes()!=buf:raise ValueError("Previous input capture differs")
    PACK.write_bytes(buf);print(len(buf),sha256(buf).hexdigest())


if __name__=="__main__":run()
