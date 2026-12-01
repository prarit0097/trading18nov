"""Check the positive-long path against first-second KuCoin perpetual archive data."""

import argparse
from bisect import bisect_left
from collections import defaultdict
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

SECOND = 1_000_000
WIDTH = 300 * SECOND
DAY = 86400 * SECOND
DOCUMENT_SHA = "e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559"
SCRIPT_SHA = "d08a1886a3f7ef568d1e8a1ad575cb9bfcf8079e0846139602102fb1b484cb06"


def digest(path):
    with path.open("rb") as raw:
        return hashlib.file_digest(raw, "sha256").hexdigest()


def read_2023(old):
    tape = old / "BTCUSDTM-trades-2023-01-01.zip"
    checksum, name = tape.with_name(tape.name + ".CHECKSUM").read_text().split()
    assert tape.name == name and hashlib.md5(tape.read_bytes()).hexdigest() == checksum
    with ZipFile(tape) as archive, archive.open(archive.namelist()[0]) as file:
        rows = csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig"))
        trades = [(int(r["trade_time"])*1000,int(r["trade_time"])*1000,D(r["price"]),int(r["size"]),r["side"]) for r in rows]
    return trades, {"filename":tape.name,"published_md5":checksum,"sha256":digest(tape),
                    "url":f"https://historical-data.kucoin.com/data/futures/daily/trades/BTCUSDTM/{tape.name}"}


def read_2024(folder):
    path = folder / "XBTUSDTM-2024-02-01-trades.csv.gz"
    with gzip.open(path, "rt", encoding="ascii") as raw:
        trades=[]
        for row in csv.DictReader(raw):
            assert row["exchange"] == "kucoin-futures" and row["symbol"]=="XBTUSDTM"
            mark=int(row["timestamp"])
            receipt=int(row["local_timestamp"])
            trades.append((mark,receipt,D(row["price"]),int(row["amount"]),row["side"]))
    assert all(left[1]<=right[1] for left,right in zip(trades,trades[1:]))
    return trades, {"filename":path.name,"sha256":digest(path),
                    "url":"https://datasets.tardis.dev/v1/kucoin-futures/trades/2024/02/01/XBTUSDTM.csv.gz"}


def samples(trades, day):
    bars=defaultdict(list)
    for row in trades:
        if day<=row[0]<day+DAY:
            bars[row[0]-row[0]%WIDTH].append(row)
    buckets=sorted(bars)
    ordinary, skipped_count=[],0
    for stamp in range(day,day+DAY,WIDTH):
        at=bisect_left(buckets,stamp)
        previous=[bucket for bucket in buckets[max(at-35,0):at] if stamp-bucket<=35*WIDTH]
        if len(previous)<30:
            skipped_count+=1
            continue
        prefixes=[r for r in bars[stamp] if stamp<=r[0]<=r[1]<stamp+SECOND]
        if not prefixes:
            continue
        available = [r[1] for b in previous[-30:] for r in bars[b]]
        fully_known=max(available)
        for event, receipt, mid, size, side in prefixes:
            if receipt<fully_known:
                continue
            high=max(r[2] for b in previous[-30:] for r in bars[b])
            low=min(r[2] for b in previous[-30:] for r in bars[b])
            ordinary.append({"stamp_us":stamp,"print_event_us":event,"print_receipt_us":receipt,"known_history_through_us":fully_known,
                             "source_price":int(mid),"print_price":mid,"print_lots":size,"print_taker_side":side,
                             "low":low,"high":high,"range":(high-low)/(high+low)})
    return ordinary, skipped_count


def quote_witness(folder, timings):
    path=folder/"XBTUSDTM-2024-02-01-quotes.csv.gz"
    clock=iter(sorted(set(timings)))
    wanted=next(clock,None)
    previous=None
    data={}
    with gzip.open(path,"rt",encoding="ascii",newline="") as raw:
        for row in csv.DictReader(raw):
            assert row["exchange"]=="kucoin-futures" and row["symbol"]=="XBTUSDTM"
            arrival=int(row["local_timestamp"])
            assert previous is None or previous["receipt_us"]<=arrival
            while wanted is not None and wanted < arrival:
                data[wanted]=previous
                wanted=next(clock,None)
            if wanted is None:
                break
            origin=int(row["timestamp"])
            assert origin<=arrival
            previous={"receipt_us":arrival,"event_us":origin,"bid":D(row["bid_price"]),"ask":D(row["ask_price"]),
                      "bid_size":int(row["bid_amount"]),"ask_size":int(row["ask_amount"])}
    assert wanted is None
    return data, {"filename":path.name,"sha256":digest(path),
                  "url":"https://datasets.tardis.dev/v1/kucoin-futures/quotes/2024/02/01/XBTUSDTM.csv.gz"}


def quote_at(quotes, signal, side):
    t=signal["print_receipt_us"]+100_000
    q=quotes.get(t)
    if q is None:
        return {}
    px,cap=(q["ask"],q["ask_size"]) if side=="buy" else (q["bid"],q["bid_size"])
    marketable=px<=signal["source_price"] if side=="buy" else px>=signal["source_price"]
    return {"arrival_us":t,"quote":q,"marketable_and_capacity_one_lot":marketable and cap>=1}


def through(trades, signal, side):
    ready=signal["print_receipt_us"]+100_000
    return next(({"event_us":t,"receipt_us":rcpt,"price":p,"lots":qty,"taker_side":s}
                for t,rcpt,p,qty,s in trades if ready<t<=rcpt and s==("sell" if side=="buy" else "buy")
                and (p<signal["source_price"] if side=="buy" else p>signal["source_price"])), None)


def scenarios(trades, start, quote_folder=None):
    checks, skips=samples(trades,start)
    buy_signals=[row for row in checks if row["source_price"]>row["high"]]
    if quote_folder:
        quotes, quote_manifest=quote_witness(quote_folder,[q["print_receipt_us"]+100_000 for q in checks])
    else:
        quotes,quote_manifest={},None
    windows=[]
    for open_long in buy_signals:
        exit_long=next((q for q in checks if q["stamp_us"]>open_long["stamp_us"] and q["source_price"]<q["low"]),None)
        previous_original_sells=sum(q["source_price"]<q["high"] and q["range"]<=open_long["range"]
            for q in checks if q["stamp_us"]<open_long["stamp_us"])
        item={"open":open_long,"modeled_entry_bbo":quote_at(quotes,open_long,"buy"),
              "later_trade_strictly_through_entry":through(trades,open_long,"buy"),
              "prior_sell_prefixes_necessarily_admitted_by_same_valve":previous_original_sells,
              "first_later_long_lower_break":exit_long}
        if exit_long is not None:
            item.update({
              "clean_valve_window_exists":open_long["range"]<exit_long["range"],
              "entry_valve_exclusive_lower":open_long["range"],"exit_valve_inclusive_upper":exit_long["range"],
              "modeled_exit_bbo":quote_at(quotes,exit_long,"sell"),
              "later_trade_strictly_through_exit":through(trades,exit_long,"sell"),
             })
        windows.append(item)
    return {"bars_with_insufficient_same_day_lookback":skips,"qualifying_origin_and_receipt_prefixes":len(checks),
            "unique_boundary_seconds":len({q["stamp_us"] for q in checks}),"buy_prefixes":len(buy_signals),
            "unique_buy_seconds":len({q["stamp_us"] for q in buy_signals}),"cases":windows,
            "quote_input":quote_manifest}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old",type=Path,required=True)
    ap.add_argument("--folder",type=Path,default=Path(__file__).resolve().parent)
    args=ap.parse_args()
    md=args.old/"5661.md"
    assert digest(md)==DOCUMENT_SHA
    code=md.read_text(encoding="utf-8").split("\x60\x60\x60 python\n",1)[1].split("\n\x60\x60\x60",1)[0]+"\n"
    assert hashlib.sha256(code.encode()).hexdigest()==SCRIPT_SHA
    for clause in ("order_flag == 1 and now_price < low_track","interval_range < shock.valve and order_flag == 0",
                   "if now_price < high_track:", "if now_price > high_track:","if time_to != data['t'][-1]:"):
        assert clause in code
    output={}
    for date, reader, loc in (("2023-01-01",read_2023,args.old),("2024-02-01",read_2024,args.folder)):
        trades,manifest=reader(loc)
        day=int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp())*SECOND
        info=scenarios(trades,day,args.folder if date.startswith("2024") else None)
        info["trade_input"]=manifest
        info["trade_count"]=len(trades)
        output[date]=info
        print(date,info["unique_boundary_seconds"],info["unique_buy_seconds"],len(info["cases"]),flush=True)
        for item in info["cases"]: print(item,flush=True)
    (args.folder/"long-exit-gates.json").write_text(json.dumps(output,indent=2,default=str,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")


if __name__=="__main__":
    main()

