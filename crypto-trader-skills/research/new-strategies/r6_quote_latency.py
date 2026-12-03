"""Bounded timing-only inspection through the existing IOC market reader on India testnet."""
import argparse
import asyncio
from decimal import Decimal
import json
from pathlib import Path
import time

from account_preflight import authenticated
from ioc_pilot_broker import IOCReceiptEvidence
from pilot_delta_broker import demo
from pilot_lifecycle import SYMBOLS

BASE=Path(__file__).resolve().parent
RESULT=BASE/"r6_quote_latency_results.json"
ALLOWED={"get_connection_status","get_product","get_ticker","get_product_leverage","get_orderbook"}


class ClockedMarket(IOCReceiptEvidence):
    clock=staticmethod(time.time)


def flags(row,finished):
    issues=[]
    for key in ("exchange_at","mark_at","received_at"):
        age=finished-row[key]
        if age<0:
            issues.append(key+"_future")
        if age>3:
            issues.append(key+"_stale")
    if row["exchange_at"]>row["received_at"]:
        issues.append("book_after_receipt")
    if not (Decimal(row["ask"])>Decimal(row["bid"])>0 and min(row["bid_size"],row["ask_size"])>=3):
        issues.append("price_or_depth")
    return issues


async def measure(call):
    async def read(name,params):
        if name not in ALLOWED:
            raise ValueError("Unexpected endpoint")
        return await call(name,params)
    await demo(read)
    samples=[]
    for n in range(3):
        start=time.time()
        reader=ClockedMarket()
        packet=await asyncio.gather(*(reader.market_snapshot(read,s) for s in SYMBOLS),return_exceptions=True)
        end=time.time()
        rows={}
        for symbol,entry in zip(SYMBOLS,packet):
            if isinstance(entry,BaseException):
                rows[symbol]=dict(error=type(entry).__name__)
                continue
            rows[symbol]={key:entry[key] for key in ("exchange_at","received_at","mark_at","bid","ask","bid_size","ask_size")}
            rows[symbol]["issues"]=flags(rows[symbol],end)
        samples.append(dict(start=start,end=end,markets=rows))
        if n<2:
            await asyncio.sleep(7)
    return dict(environment="india_testnet",samples=samples,orders=0)


def verify(x):
    assert x["environment"]=="india_testnet" and x["orders"]==0 and len(x["samples"])==3
    last=None
    for row in x["samples"]:
        assert set(row["markets"])==set(SYMBOLS) and row["start"]<=row["end"]
        assert last is None or row["start"]-last>=6.99
        last=row["end"]
        passing=[]
        for s,m in row["markets"].items():
            if "error" in m:
                continue
            assert row["start"]<=m["received_at"]<=row["end"]
            assert m["issues"]==flags(m,row["end"])
            if not m["issues"]:
                passing.append(s)
        print("four-coin retrieval seconds",round(row["end"]-row["start"],3),"passing",passing,
              "reasons",{s:m.get("issues",m.get("error")) for s,m in row["markets"].items()})


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--capture",action="store_true")
    if cli.parse_args().capture:
        if RESULT.exists():
            raise SystemExit("Timing sample already recorded")
        result=asyncio.run(authenticated(measure))
        verify(result)
        with RESULT.open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    else:
        verify(json.loads(RESULT.read_bytes()))
