"""Reduce checksum-verified public BTC perpetual archive records to minute flow totals."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
from time import sleep
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/btc-prints")
OUTPUT = ROOT / "btc_print_flow.json.gz"
PROTOCOL = "865b7cb96590620004a5c5b7a931961940651aee91108072f198b770fbe067fe"
BASE = "https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/"
DATES = [date(2026,11,first)+timedelta(days=n) for first in (11,22) for n in range(10)]


def get(url):
    for attempt in range(3):
        try:
            with urlopen(url,timeout=45) as response:
                return response.read()
        except OSError:
            if attempt==2:
                raise
            sleep(2**attempt)


def reduce_day(day):
    import numpy as np
    import pandas as pd

    name = f"BTCUSDT-aggTrades-{day}.zip"
    location = CACHE / name
    checksum_file = CACHE / (name+".CHECKSUM")
    if not checksum_file.exists():
        checksum_file.write_bytes(get(BASE+name+".CHECKSUM"))
    checksum, member_name = checksum_file.read_text().strip().split()
    assert member_name.lstrip("*")==name
    if not location.exists():
        body = get(BASE+name)
        assert sha256(body).hexdigest()==checksum
        tmp = location.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(location)
    assert sha256(location.read_bytes()).hexdigest()==checksum
    midnight = int(datetime(day.year,day.month,day.day,tzinfo=timezone.utc).timestamp())
    with ZipFile(location) as archive:
        assert archive.namelist()==[name[:-4]+".csv"]
        with archive.open(archive.namelist()[0]) as infile:
            table = pd.read_csv(infile,usecols=["agg_trade_id","price","quantity","transact_time","is_buyer_maker"])
    assert not table.isna().any().any() and table["agg_trade_id"].is_unique
    assert table["is_buyer_maker"].dtype==bool
    if not table["transact_time"].is_monotonic_increasing or not table["agg_trade_id"].is_monotonic_increasing:
        table = table.sort_values(["transact_time","agg_trade_id"])
    p = table["price"].to_numpy()*10
    q = table["quantity"].to_numpy()*1000
    assert np.max(np.abs(p-np.rint(p)))<1e-6 and np.max(np.abs(q-np.rint(q)))<1e-6
    ticks = np.rint(p).astype("int64")
    lots = np.rint(q).astype("int64")
    assert np.min(ticks)>0 and np.min(lots)>0
    # Quote turnover is exact to 1/10,000 USDT for the price and quantity grids.
    assert int(ticks.max())*int(lots.sum()) < 2**63
    signed = ticks*lots*np.where(table["is_buyer_maker"],-1,1)
    big = lots>=1000
    minutes = table["transact_time"].to_numpy()//60000*60
    assert minutes.min()>=midnight and minutes.max()<midnight+86400
    frame = pd.DataFrame(dict(minute=minutes,price=ticks,big_flow=np.where(big,signed,0),
        small_flow=np.where(big,0,signed),big_count=big.astype(int),small_count=(~big).astype(int)))
    out = frame.groupby("minute",sort=True).agg(first=("price","first"), last=("price","last"),
        big=("big_flow","sum"),small=("small_flow","sum"),bn=("big_count","sum"),sn=("small_count","sum"))
    rows = out.reset_index().to_numpy().tolist()
    assert sum(r[5]+r[6] for r in rows)==len(table)
    return dict(date=str(day),url=BASE+name,sha256=checksum,records=len(table),minutes=rows)


def collect():
    assert sha256((ROOT/"btc_print_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    CACHE.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(3) as workers:
        payload = list(workers.map(reduce_day,DATES))
    packed = gzip.compress(json.dumps(dict(protocol=PROTOCOL,days=payload),separators=(",",":")).encode(),mtime=0)
    if OUTPUT.exists():
        assert OUTPUT.read_bytes()==packed
    else:
        OUTPUT.write_bytes(packed)
    print(sum(b["records"] for b in payload),"aggregate prints across",len(payload),"days")


if __name__=="__main__":
    collect()
