"""Resolve FMZ #4831's cross-resolution discrepancies against official prints."""
from collections import defaultdict
import csv
from datetime import datetime, UTC
from decimal import Decimal as D
import hashlib
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).parent
HOUR = 3_600_000
MINUTE = 60_000
MARKET = Path("E:/coding/code/.pine-research/round31/4831-market")
CHECKS = {
    ("BTCUSDT","2025-01-14"): (1736859600000,1736866800000),
    ("ETHUSDT","2025-01-14"): (1736859600000,),
    ("ETHUSDT","2025-01-29"): (1738112400000,),
}
START = 1735660800000
STOP = 1743264000000
# 2024-12-31 16 UTC and 2025-03-29 16 UTC, respectively.
assert datetime.fromtimestamp(START/1000,UTC).isoformat() == "2024-12-31T16:00:00+00:00"
assert datetime.fromtimestamp(STOP/1000,UTC).isoformat() == "2025-03-29T16:00:00+00:00"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_zip(path):
    assert path.with_suffix(".zip.CHECKSUM").read_text().split()[0]==sha(path)
    return path


def read_rows(path):
    with ZipFile(verify_zip(path)) as arch:
        member,=arch.namelist()
        with TextIOWrapper(arch.open(member),encoding="utf8",newline="") as file:
            yield from csv.reader(file)


def get_bars(symbol, month, interval):
    root = ROOT if month == "2024-12" else MARKET
    path = root / f"{symbol}-{interval}-{month}.zip"
    rows = {}
    for p in read_rows(path):
        if not p[0].isdigit():
            continue
        stamp = int(p[0])
        assert stamp not in rows
        rows[stamp] = tuple(map(D,p[1:6]))
    return rows, path


def aggregate(rows):
    return (rows[0][0],max(o[1] for o in rows),min(o[2] for o in rows),rows[-1][3],sum(o[4] for o in rows))


def compare(aggregate_tape=True):
    out=[]
    for (symbol,day), stamps in CHECKS.items():
        tape_kind = "aggTrades" if aggregate_tape else "trades"
        path = ROOT/f"{symbol}-{tape_kind}-{day}.zip"
        mins, hour, stops = {}, {}, tuple(t+HOUR for t in stamps)
        extremes = {}
        count=defaultdict(int)
        for row in read_rows(path):
            if not row[0].isdigit():
                continue
            ms=int(row[5 if aggregate_tape else 4])
            if ms>=max(stops):
                break
            t=ms//HOUR*HOUR
            if t not in stamps:
                continue
            p,q=D(row[1]),D(row[2])
            count[t]+=1
            m=ms//MINUTE*MINUTE
            if m in mins:
                o,h,l,c,v = mins[m]
                mins[m] = (o,max(h,p),min(l,p),p,v+q)
            else:
                mins[m]=(p,p,p,p,q)
        monthly_hour,hp=get_bars(symbol,day[:7],"1h")
        monthly_minute,mp=get_bars(symbol,day[:7],"1m")
        for t in stamps:
            times = range(t,t+HOUR,MINUTE)
            rawassert = [m for m in times if m in mins]
            assert len(rawassert)==60
            raw=aggregate([mins[n] for n in times])
            native, rebuilt=monthly_hour[t], aggregate([monthly_minute[n] for n in times])
            delta = {str(n):list(map(str,mins[n])) for n in times if mins[n]!=monthly_minute[n]}
            out.append({
                "market":symbol,"utc":datetime.fromtimestamp(t/1000,UTC).isoformat(),"hour_ms":t,
                "print_file":path.name,"print_sha256":sha(path),"prints":count[t],"source_ohlcv_hour":list(map(str,native)),
                "source_ohlcv_minute_parent":list(map(str,rebuilt)),"reconstructed_prints_ohlcv":list(map(str,raw)),
                "raw_matches_hour_ohlcv":raw==native,
                "raw_matches_minute_parent_ohlcv":raw==rebuilt,
                "raw_matches_hour_ohlc":raw[:4]==native[:4],
                "raw_matches_minute_parent_ohlc":raw[:4]==rebuilt[:4],
                "minute_diffs":delta,
            })
    (ROOT/f"fmz4831-{tape_kind}-crosscheck.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8",newline="\n")
    for x in out:
        print(x["market"],x["utc"],x["prints"],x["raw_matches_hour_ohlcv"],x["raw_matches_minute_parent_ohlcv"],
              x["raw_matches_hour_ohlc"],x["raw_matches_minute_parent_ohlc"],len(x["minute_diffs"]),x["reconstructed_prints_ohlcv"])

if __name__=="__main__":
    compare()
    compare(aggregate_tape=False)
