"""Build a local, checksum-verified public archive cache for the frozen round 6 test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zipfile import ZipFile

from collect import collect, utc
from round6_rules import SYMBOLS

BLOCKS=tuple((s,f"2026-{n:02}-16",f"2026-{n:02}-31") for s,n in (("july",7),("august",8)))+(
    ("september","2026-09-16","2026-10-01"),)
BASE="https://data.binance.vision/data/futures/um"


def get(url):
    for n in range(4):
        try:
            with urlopen(url,timeout=18) as resp:
                return resp.read()
        except HTTPError as e:
            if e.code==404 or n==3:raise
        except (URLError,OSError):
            if n==3:raise
        sleep(1+n)


def fetch(job):
    folder,url=job
    name=url.rsplit("/",1)[1]
    file=folder/name
    check=folder/(name+".CHECKSUM")
    try:
        expected=(check.read_bytes() if check.exists() else get(url+".CHECKSUM")).split()[0].decode()
        content=file.read_bytes() if file.exists() else get(url)
    except HTTPError as e:
        if e.code==404:return dict(url=url,status="unavailable")
        raise
    if sha256(content).hexdigest()!=expected:
        raise ValueError("Archive hash mismatch "+name)
    if not file.exists():file.write_bytes(content)
    if not check.exists():check.write_text(expected+"  "+name+"\n",encoding="ascii")
    return dict(url=url,status="verified",sha256=expected)


def urls():
    for _,left,right in BLOCKS:
        first,end=utc(left),utc(right)
        for sym in SYMBOLS:
            pair=sym+"T"
            month=left[:7]
            yield f"{BASE}/monthly/klines/{pair}/5m/{pair}-5m-{month}.zip"
            for t in range(first-86400,end,86400):
                date=datetime.fromtimestamp(t,timezone.utc).date().isoformat()
                yield f"{BASE}/daily/metrics/{pair}/{pair}-metrics-{date}.zip"


def prepare(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts=list(pool.map(fetch,((folder,u) for u in urls())))
    delta=folder/"round6-delta.json.gz"
    if not delta.exists():collect(delta,BLOCKS,SYMBOLS)
    receipt=dict(binance=receipts,delta_sha256=sha256(delta.read_bytes()).hexdigest(),
                 delta_source="https://cdn-ind.testnet.deltaex.org/v2/history/candles",
                 delta_resolution="5m",blocks=BLOCKS,symbols=SYMBOLS)
    (folder/"round6-manifest.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
    return receipt


def rows(path):
    with ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)!=1:raise ValueError("Unexpected ZIP membership")
        with archive.open(names[0]) as stream, io.TextIOWrapper(stream,encoding="utf8") as text:
            yield from csv.DictReader(text)


def inputs(folder):
    manifest=json.loads((folder/"round6-manifest.json").read_bytes())
    delta=(folder/"round6-delta.json.gz").read_bytes()
    if sha256(delta).hexdigest()!=manifest["delta_sha256"]:raise ValueError("Delta input changed")
    data={s:{} for s in SYMBOLS}
    for record in manifest["binance"]:
        if record["status"]!="verified":continue
        path=folder/record["url"].split("/")[-1]
        if sha256(path.read_bytes()).hexdigest()!=record["sha256"]:raise ValueError("Binance input changed")
        pair=path.name.split("-")[0]
        sym=pair[:-1]
        metrics="-metrics-" in path.name
        for r in rows(path):
            if metrics:
                if r["symbol"]!=pair:raise ValueError("Metrics symbol mismatch")
                t=int(datetime.fromisoformat(r["create_time"]).replace(tzinfo=timezone.utc).timestamp())
                keys=("sum_open_interest","sum_toptrader_long_short_ratio","count_long_short_ratio")
                if any(r[k].strip().lower() in ("","nan","null") for k in keys):continue
                part=dict(zip(("oi","top","crowd"),map(float,(r[k] for k in keys))))
            else:
                t=int(r["open_time"])//1000
                if int(r["close_time"]) != (t+300)*1000-1:raise ValueError("Invalid kline span")
                part=dict(close=float(r["close"]),buy=float(r["taker_buy_volume"]),volume=float(r["volume"]))
            if t%300:raise ValueError("Off-grid source row")
            bar=data[sym].setdefault(t,{"time":t})
            if set(part)&set(bar):raise ValueError("Duplicate source row")
            bar.update(part)
    out={s:{t:r for t,r in series.items() if len(r)==7} for s,series in data.items()}
    return json.loads(gzip.decompress(delta)),out,manifest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    result=prepare(p.parse_args().cache)
    print(len(result["binance"]),"requested files;",sum(r["status"]=="verified" for r in result["binance"]),"checksum verified")
