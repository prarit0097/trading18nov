from collections import defaultdict
import csv,gzip,hashlib,json,sys
from decimal import Decimal as D, ROUND_DOWN
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

root=Path(sys.argv[1])
url="https://datasets.tardis.dev/v1/binance-futures/book_snapshot_25/2023/10/01/BTCUSDT.csv.gz"
path=root/"october-book25.gz"
if not path.is_file():
    tmp=path.with_suffix(".part")
    with urlopen(url,timeout=22) as data,tmp.open("wb") as handle:
        while part:=data.read(1048576):
            handle.write(part)
            assert handle.tell()<=60_000_000
    tmp.replace(path)
primary=json.loads((root/"date-close-quote-evidence.json").read_bytes())["windows"][1]
cut=primary["entry"]["cutoff"]
matches=defaultdict(list)
for p in sorted(root.glob("native-*.gz")):
    with gzip.open(p,"rb") as stream:
        for line in stream:
            if not line.strip():continue
            received, raw=line.split(b" ",1)
            packet=json.loads(raw).get("data",{})
            if packet.get("e")!="depthUpdate":continue
            E,T=packet.get("E"),packet.get("T")
            if E is None or T is None or not cut-2000 <= max(E,T) <= cut: continue
            day_time, frac=received.decode("ascii").removesuffix("Z").split(".")
            from datetime import datetime,UTC
            stamp=int(datetime.fromisoformat(day_time).replace(tzinfo=UTC).timestamp())*1_000_000+int(frac[:6].ljust(6,"0"))
            matches[stamp].append(packet)
selected=None
with gzip.open(path,"rt",encoding="utf-8",newline="") as f:
    records=csv.DictReader(f)
    assert {"asks[0].price","asks[24].amount","bids[0].price","local_timestamp","timestamp"} <= set(records.fieldnames)
    for row in records:
        stamp=int(row["local_timestamp"])
        if stamp>(cut+5000)*1000:break
        pack=matches.get(stamp)
        if not pack:continue
        p=next((q for q in pack if int(row["timestamp"]) in (q["T"]*1000,q["E"]*1000)),None)
        if p is None:continue
        book={d:{D(row[f"{d}[{i}].price"]):D(row[f"{d}[{i}].amount"])
                  for i in range(25) if row[f"{d}[{i}].price"] and row[f"{d}[{i}].amount"]} for d in ("asks","bids")}
        if not all(book.values()) or max(book["bids"])>=min(book["asks"]):continue
        # Match a changed native price level in the normalized snapshot for any updated visible level.
        update_count=0
        for d,raw in (("asks","a"),("bids","b")):
            for px,qty in p[raw]:
                if D(px) not in book[d]:continue
                assert book[d][D(px)]==D(qty)
                update_count+=1
        if update_count and (selected is None or p["u"]>selected[0]["u"]):
            selected=(p,book,stamp,update_count)
report={"id":2954,"url":url,"archive_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
        "cutoff":cut,"native_eligible_candidates":sum(map(len,matches.values()))}
if selected:
    p,book,stamp,crosschecks=selected
    leftover=dict(book["asks"])
    trades=root/"BTCUSDT-aggTrades-2023-10-01.zip"
    n=0
    with ZipFile(trades) as z,z.open(z.namelist()[0]) as f:
        f.readline()
        for line in f:
            columns=line.strip().split(b",")
            t=int(columns[5])
            if t<max(p["T"],p["E"]):continue
            if t>cut:break
            if columns[6]!=b"false":continue
            n+=1
            price,size=D(columns[1].decode()),D(columns[2].decode())
            leftover={k:q for k,q in leftover.items() if k>=price}
            if price in leftover:
                leftover[price]=max(D(0),leftover[price]-size)
    eligible=[(k,q) for k,q in sorted(leftover.items()) if q>0]
    report.update({"snapshot":{"event_ms":p["E"],"transaction_ms":p["T"],"collector_us":stamp,
                               "final_update_id":p["u"],"matched_price_updates":crosschecks},
                   "signed_depletion_prints":n,
                   "first_displayed_ask":str(min(book["asks"])),
                   "post_depletion_levels": [[str(px),str(q)] for px,q in eligible],
                   "post_depletion_quantity":str(sum((q for _,q in eligible),D(0)))})
    if eligible:
        target=(D("50000")/eligible[0][0]).quantize(D(".001"),rounding=ROUND_DOWN)
        used=[];remaining=target
        for price,qty in eligible:
            amount=min(qty,remaining)
            used.append((price,amount));remaining-=amount
            if not remaining:break
        notional=sum((a*b for a,b in used),D(0))
        report.update({"requested_btc":str(target),"remaining_btc":str(remaining),
                       "checked_entry_notional":str(notional) if remaining==0 else None,
                       "selected_price_levels": [[str(px),str(q)] for px,q in used]})
(root/"october1-depth25-boundary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(report)
