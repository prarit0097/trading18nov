"""Audit testnet price outliers and compare matched exits against native mark valuation."""
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import mean
import argparse
import gzip
import json

from deadline_leader import DEVELOPMENT, INPUTS, examples, source, index
from ridge_forecast import money
from basket_replay import levels

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "deadline_mark_sensitivity.json.gz"


def marked_value(leg,tape,terms,t,side):
    symbol = leg["coin"]
    price = D(str(tape[symbol][t]["open"]))
    x = tape["MARK:"+symbol].get(leg["exit"])
    if not x or x["open"]<=0:
        return None
    mark = D(str(x["open"]))
    used = mark
    quantity = 3 * D(terms[symbol]["contract_value"])
    if leg["reason"]=="target":
        _,target=levels(price,D(terms[symbol]["tick_size"]),side)
        used=min(mark,target) if side>0 else max(mark,target)
    val=money(float(side*(used-price)*quantity),float((price+used)*quantity))
    market=tape[symbol][leg["exit"]]
    return dict(stress=val["stress"],original=leg["stress"],coin=symbol,exit=leg["exit"],
                entry=str(price),trade_open=market["open"],trade_contracts=market["volume"],
                mark_open=str(mark),relative_trade_minus_mark=str(D(str(market["open"]))/mark-1),
                exit_reason=leg["reason"])


def summary(dates):
    ordered=list(dates.values())
    if not ordered:return None
    split=len(ordered)//2
    return dict(dates=len(ordered),earlier=mean(ordered[:split]),later=mean(ordered[split:]),
                mean=mean(ordered),worst_date=min(dates,key=dates.get),
                largest_leave_date_out=max(mean(ordered[:i]+ordered[i+1:]) for i in range(len(ordered))))


def run():
    archive=ROOT/INPUTS[0]
    hist=json.loads(gzip.decompress(archive.read_bytes()))
    terms=source(INPUTS[2])["demo_products"]
    book=defaultdict(lambda:defaultdict(list))
    counts=defaultdict(int)
    outliers=[]
    for month in DEVELOPMENT:
        tape=index(hist[month])
        for t,signal,paths in examples(month,hist[month],terms):
            if not paths or not all(q["status"]=="settled" for q in paths.values()):
                continue
            leader=signal["leader"]
            for duration,p in paths.items():
                details=[marked_value(leg,tape,terms,t,signal["side"]) for leg in p["legs"]]
                key=(leader,duration)
                counts[key]+=1
                if any(v is None for v in details):
                    continue
                marked=sum(x["stress"] for x in details)
                raw=p["stress"]
                book[key][t//86400].append((raw,marked))
                for rec in details:
                    if abs(D(rec["relative_trade_minus_mark"]))>D(".05"):
                        outliers.append(dict(t=t,horizon=duration,leader=leader,side=signal["side"],**rec))
    results={}
    for (leader,duration),values in sorted(book.items()):
        raw={k:mean(x[0] for x in rows) for k,rows in sorted(values.items())}
        marked={k:mean(x[1] for x in rows) for k,rows in sorted(values.items())}
        results.setdefault(leader,{})[duration]=dict(
            matching_count=sum(map(len,values.values())),original_label_count=counts[leader,duration],
            original_trade_exit=summary(raw),mark_proxy_exit=summary(marked))
    outliers.sort(key=lambda m:abs(m["stress"]-m["original"]),reverse=True)
    return dict(input_sha256=sha256(archive.read_bytes()).hexdigest(),
                result=results,outliers=outliers,account_pnl=None,
                treatment="mark open as exit valuation only; archived fills and original model unchanged")


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--write",action="store_true")
    result=run()
    text=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if cli.parse_args().write:
        OUT.write_bytes(gzip.compress(text,mtime=0))
    assert gzip.decompress(OUT.read_bytes())==text
    print(len(result["outliers"]),"five-percent gaps")
    for s,by in result["result"].items():
        for time,r in by.items():
            print(s,time,r["matching_count"],r["original_trade_exit"]["mean"],r["mark_proxy_exit"]["mean"],
                  r["original_trade_exit"]["largest_leave_date_out"])
    print(result["outliers"][:3])
