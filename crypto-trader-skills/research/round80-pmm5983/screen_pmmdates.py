
"""Rank free first-of-month spot samples for original-spread event replay."""
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

BASE = "https://data.binance.vision/data/spot/daily/klines"
DATES = [f"{year}-{month:02d}-01" for year, last in ((2025,12),(2026,10))
         for month in range(1,last+1) if (year,month)!=(2026,2)]
PAIRS = ("BTCUSDT","ETHUSDT")
ROOT = Path(__file__).resolve().parent


def inspect(task):
    symbol, date = task
    name = f"{symbol}-1m-{date}.zip"
    link = f"{BASE}/{symbol}/1m/{name}"
    path = ROOT/name
    checksum = path.with_suffix(".zip.CHECKSUM")
    for file, url in ((path,link),(checksum,link+".CHECKSUM")):
        if not file.exists():
            with urlopen(url,timeout=25) as response:
                bytes_ = response.read()
            file.write_bytes(bytes_)
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == checksum.read_text().split()[0]
    with ZipFile(path) as stream:
        with stream.open(stream.namelist()[0]) as pipe:
            rows = list(csv.reader(TextIOWrapper(pipe,encoding="ascii",newline="")))
    if not rows[0][0].isdigit():
        rows.pop(0)
    assert len(rows)==1440
    prices=[(float(r[2]),float(r[3])) for r in rows]
    # Reversible candidates on a two-minute OHLC envelope. This does not order ticks.
    up = sum(right[0] >= left[1]*1.01 for left,right in zip(prices,prices[1:]))
    down = sum(right[1] <= left[0]*.99 for left,right in zip(prices,prices[1:]))
    return {"asset":symbol,"date":date,"upper_bound_up_candidates":up,
            "upper_bound_down_candidates":down,"sha256":digest,"url":link}


def main():
    tasks=[(symbol,date) for symbol in PAIRS for date in DATES]
    with ThreadPoolExecutor(max_workers=5) as pool:
        outputs=list(pool.map(inspect,tasks))
    path=ROOT/"minute-volatility-screen.json"
    path.write_text(json.dumps(outputs,indent=2)+"\n",encoding="utf8",newline="\n")
    for pair in PAIRS:
        scoped=sorted((r for r in outputs if r["asset"]==pair),
                      key=lambda r:(-min(r["upper_bound_up_candidates"],r["upper_bound_down_candidates"]),r["date"]))
        print(pair,[(r["date"],r["upper_bound_up_candidates"],r["upper_bound_down_candidates"])
                    for r in scoped[:5]])


if __name__=="__main__":
    main()
