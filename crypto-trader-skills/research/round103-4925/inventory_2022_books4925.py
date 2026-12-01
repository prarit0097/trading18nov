"""Inventory staged quote receipts by exchange, instrument and UTC session."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,UTC
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

TESTED={"2022-01-01","2022-06-01"}
TARGET={"BTCUSDT","ETHUSDT"}

def clock(row):
    return int(row["local_timestamp"])

def day_num(t):
    return datetime.fromtimestamp(t/1e6,UTC).date().isoformat()

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--research",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    scan=subprocess.run(["rg","--files","--hidden","--no-ignore",str(args.research)],check=True,encoding="utf-8",capture_output=True)
    candidates=[]
    for line in scan.stdout.splitlines():
        p=Path(line)
        lower=p.name.lower()
        if not lower.endswith(".csv.gz"):
            continue
        if re.search(r"(btc|eth)[_-]?usdt",lower) or re.search(r"quote|orderbook|bbo|book_snapshot|bookticker",lower):
            candidates.append(p)
    spot=defaultdict(lambda:defaultdict(list))
    status=defaultdict(int)
    for p in sorted(candidates):
        with gzip.open(p,"rt",encoding="utf-8-sig",errors="replace",newline="") as stream:
            reader=csv.DictReader(stream)
            fields=set(reader.fieldnames or [])
            required={"exchange","symbol","timestamp","local_timestamp","ask_price","bid_price","ask_amount","bid_amount"}
            if not required<=fields:
                status["other_csv_shape"]+=1
                continue
            row=next(reader,None)
            if not row:
                status["empty_quote_file"]+=1
                continue
            if row["exchange"]!="binance" or row["symbol"] not in TARGET:
                status["other_exchange_or_pair"]+=1
                continue
            first=clock(row)
            day=day_num(first)
            if not day.startswith("2022-") or not day.endswith("-01"):
                status["outside_2022_month_starts"]+=1
                continue
            latest=first
            for item in reader:
                latest=clock(item)
            before_first_model_poll=first%86_400_000_000 < 60_000_000
            at_least_last_model_poll=latest%86_400_000_000 >= 86_383_100_000
            status["target_2022_quote_files"]+=1
            with p.open("rb") as raw:
                fingerprint=sha256(raw.read()).hexdigest()
            spot[day][row["symbol"]].append({
                "staged_file":str(p.relative_to(args.research)),
                "sha256":fingerprint,"first_receipt_us":first,"last_receipt_us":latest,
                "full_model_time_bounds":before_first_model_poll and at_least_last_model_poll and day_num(latest)==day
            })
    viable=[]
    for day,pairs in sorted(spot.items()):
        if day not in TESTED and set(pairs)==TARGET and all(any(item["full_model_time_bounds"] for item in paths) for paths in pairs.values()):
            viable.append(day)
    report={"strategy_id":4925,"tested_days":sorted(TESTED),"complete_untested_days":viable,
            "staged_spot_session_receipts":spot,"archive_headers_examined":len(candidates),"file_dispositions":dict(status),
            "next_missing_data":"Paired January-independent and June-independent completed 2022 first-of-month Binance spot BTCUSDT plus ETHUSDT BBO receipt-time archives. First target for an oldest-first staged plan is February 1, 2022 UTC.",
            "scope":"Metadata-only inventory. Session candidacy requires UTC receipt coverage before 00:01 and through the last scheduled quote boundary within the previous staleness tolerance. Interior gaps and immutable venue filters would be checked in replay. No strategy run or scoring follows from archive discovery alone."}
    raw=(json.dumps(report,indent=2,sort_keys=True)+"\n").encode()
    args.output.write_bytes(raw)
    print(sha256(raw).hexdigest())
    for day,pairs in sorted(spot.items()):
        print(day,{s:len(items) for s,items in pairs.items()})
    print("Untested candidates",viable,len(candidates),dict(status))

if __name__=="__main__":
    main()
