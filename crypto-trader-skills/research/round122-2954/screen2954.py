from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from zipfile import ZipFile

root = Path(sys.argv[1])
days = 86400000
base = "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/"
months = [f"{y}-{m:02}" for y in range(2020, 2027) for m in range(1, (12 if y == 2026 else 13))]

def load(month):
    name = f"BTCUSDT-1d-{month}.zip"
    location = root / name
    checksum = location.with_suffix(".zip.CHECKSUM")
    for path in (checksum, location):
        if not path.exists():
            with urlopen(base + path.name, timeout=18) as r:
                body = r.read(1_000_000)
                assert len(body) < 1_000_000 and r.status == 200
            path.write_bytes(body)
    digest = sha256(location.read_bytes()).hexdigest()
    assert digest == checksum.read_text().split()[0]
    with ZipFile(location) as z, z.open(z.namelist()[0]) as file:
        rows = [(datetime.fromtimestamp(int(row[0])/1000,UTC).date(), *map(D,row[1:5]))
                for row in csv.reader(io.TextIOWrapper(file,encoding="ascii")) if row[0].isdigit()]
    assert rows and all((r[0].isoformat().startswith(month) and r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2]) for r in rows)
    return rows, {"url": base + name, "sha256": digest, "rows": len(rows)}

def levels(daily, anchor, mode):
    groups = {}
    for row in daily:
        key = row[0] - timedelta(days=(row[0].weekday() - anchor) % 7)
        groups.setdefault(key, []).append(row)
    weeks = [(g, rows[0][1], max(r[2] for r in rows), min(r[3] for r in rows), rows[-1][4])
             for g, rows in sorted(groups.items()) if len(rows) == 7]
    anchors = {}
    direction = 0
    dot = upper = lower = None
    for p, c in zip(weeks,weeks[1:]):
        prior_up, prior_down = p[4]>=p[1], p[4]<=p[1]
        now_up, now_down = c[4]>=c[1], c[4]<=c[1]
        value = None
        if prior_up and now_down and direction!=-1:
            value = max(p[2],c[2])
        elif prior_down and now_up and direction!=1:
            value = min(p[3],c[3])
        if prior_up and now_down:
            direction = -1
        elif prior_down and now_up:
            direction = 1
        if value is not None:
            if dot is not None and value>dot:
                upper=value
            if dot is not None and value<dot:
                lower=value
            dot=value
        date = c[0] + timedelta(days=(8 if mode=="closed" else 1))
        anchors[date] = upper, lower
    values={}
    last=(None,None)
    for t, *_ in daily:
        last=anchors.get(t,last)
        values[t]=last
    return values

with ThreadPoolExecutor(max_workers=10) as pool:
    partitions=list(pool.map(load,months))
native=[r for rows,_ in partitions for r in rows]
assert all((b[0]-a[0]).days==1 for a,b in zip(native,native[1:]))
fields=[(0,"closed"),(3,"closed"),(0,"legacy"),(3,"legacy")]
shelves={f:levels(native,*f) for f in fields}
candidates=[]
for i, (t,op,hi,lo,cl) in enumerate(native):
    if t.year < 2021 or t.day!=1:
        continue
    views=[shelves[f][t] for f in fields]
    if any(None in pair for pair in views):
        continue
    if not any(hi > a+D(".1") for a,b in views):
        continue
    possible=[]
    for f, (a,b) in zip(fields,views):
        if hi<=a+D(".1"):
            possible.append(None)
            continue
        terminal=None
        for d, o2,h2,l2,c2 in native[i:]:
            low=shelves[f][d][1]
            if l2<low-D(".1"):
                terminal={"day":str(d),"at_first_of_month":d.day==1,"trigger":str(low-D(".1")),
                          "same_day":d==t}
                break
        possible.append({"entry_trigger":str(a+D(".1")),"exit":terminal})
    ready=all(p is not None and p["exit"] for p in possible)
    agrees=ready and len({(p["entry_trigger"],p["exit"]["day"],p["exit"]["trigger"]) for p in possible})==1
    candidates.append({"day":str(t),"screens":possible,"all_agree":agrees,
                       "all_tape_days_public":agrees and possible[0]["exit"]["at_first_of_month"]})
report={"id":2954,"results":[],"feeds":[x for _,x in partitions],"candidate_count":len(candidates),
        "daily_rows":len(native),"levels_order":[list(x) for x in fields],"candidates":candidates,
        "usable_public_date_pairs":[c for c in candidates if c["all_tape_days_public"]],
        "scope":"UTC day range diagnostics. Weekly pivots use the FMZ formula and preserved offsets. A common day at a stop is only a possible chronology. No modeled order inferred from candles alone."}
out=root/"round122-2954-first-day-screen.json"
out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print({k:report[k] for k in ("daily_rows","candidate_count","usable_public_date_pairs")})
