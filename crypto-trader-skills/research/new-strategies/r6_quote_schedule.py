"""One registered balanced crossover of two authenticated, read-only testnet market schedules."""
import asyncio
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

from account_preflight import authenticated
from ioc_pilot_broker import IOCReceiptEvidence
from pilot_delta_broker import demo
from pilot_lifecycle import SYMBOLS, VALUES
from r6_quote_latency import flags

ROOT=Path(__file__).resolve().parent
SPEC="77495ea8725993b4a37f315396f9ad9a3883db28379ae9c56b2c445eeb8929ee"
RESULT=ROOT/"r6_quote_schedule_results.json"
SEQUENCE="ABBABAAB"
KINDS=("get_product","get_product_leverage","get_ticker","get_orderbook")
LOCAL=Path("F:/Trade-research-scratch/r6-quote-schedule/checkpoint.json")


class Measured:
    def __init__(self,call,symbol):
        self.call=call;self.symbol=symbol;self.values={};self.log={}

    def params(self,k):
        if k=="get_product_leverage":return dict(product_id=self.values["get_product"]["result"]["id"])
        if k=="get_orderbook":return dict(symbol=self.symbol,depth=1)
        if k in ("get_product","get_ticker"):return dict(symbol=self.symbol)
        raise ValueError("Unexpected endpoint")

    async def read(self,k,args):
        assert k in KINDS and args==self.params(k) and k not in self.log
        r=self.log[k]={"start":time.time()}
        try:
            msg=await self.call(k,args)
            r["end"]=time.time()
            v=msg["result"]
            assert msg.get("success",True) is True
            if k=="get_product":
                assert v["symbol"]==self.symbol and type(v["id"]) is int and v["id"]>0
            if k=="get_ticker":
                assert v["symbol"]==self.symbol
                r.update(mark=str(v["mark_price"]),published_us=v["timestamp"],product_id=v["product_id"])
            if k=="get_orderbook":
                assert v["symbol"]==self.symbol and len(v["buy"])==len(v["sell"])==1
                bid,ask=v["buy"][0],v["sell"][0]
                r.update(bid=str(bid["price"]),ask=str(ask["price"]),bid_size=int(bid["size"]),ask_size=int(ask["size"]),
                         published_us=v["last_updated_at"])
                assert D(str(bid["size"]))==r["bid_size"] and D(str(ask["size"]))==r["ask_size"]
            self.values[k]=msg
            return msg
        except Exception as exc:
            r.setdefault("end",time.time());r["error"]=type(exc).__name__
            raise

    async def replay(self,k,args):
        assert k in KINDS and args==self.params(k)
        return self.values[k]

    async def normalized(self,reordered):
        reader=IOCReceiptEvidence()
        reader.clock=(lambda:self.log["get_orderbook"]["end"]) if reordered else time.time
        try:
            market=await reader.market_snapshot(self.replay if reordered else self.read,self.symbol)
            ok=market["operational"] and market["linear_usd"] and market["leverage"] in (1,2,5)
            ok=ok and D(str(market["contract_value"]))==VALUES[self.symbol] and 0<=D(str(market["taker_fee"]))<D(".01")
            return dict(book={k:market[k] for k in ("bid","ask","bid_size","ask_size","exchange_at","received_at","mark_at","mark")},
                        static_eligible=bool(ok))
        except Exception as exc:
            return dict(error=type(exc).__name__)


def guarded_start(t):
    within=t%3600
    return not any(-20<=within-slot<=75 for slot in (300,1200,2100))


async def run(call):
    async def status(name,args):
        assert (name,args)==("get_connection_status",{})
        return await call(name,args)
    await demo(status)
    report=dict(protocol=SPEC,environment="india_testnet",rounds=[],orders=0)
    for i,arm in enumerate(SEQUENCE):
        if i:await asyncio.sleep(7.015)
        while not guarded_start(time.time()):
            await asyncio.sleep(1)
        async def phase(items):
            return await asyncio.gather(*(client.read(k,client.params(k)) for client,k in items),return_exceptions=True)
        start=time.time();clients={s:Measured(call,s) for s in SYMBOLS}
        if arm=="B":
            await phase([(c,"get_product") for c in clients.values()])
            await phase([(c,"get_product_leverage") for c in clients.values() if "get_product" in c.values])
            await phase([(c,k) for c in clients.values() for k in ("get_ticker","get_orderbook")])
        normalized=await asyncio.gather(*(c.normalized(arm=="B") for c in clients.values()))
        end=time.time()
        symbols={}
        for (s,c),n in zip(clients.items(),normalized,strict=True):
            if "book" in n:
                n["issues"]=flags(n["book"],end)
                b=n["book"]
                n["spread_eligible"]=(D(b["ask"])-D(b["bid"]))/D(b["bid"])<=D(".003")
            symbols[s]=dict(n,calls=c.log)
        report["rounds"].append(dict(arm=arm,start=start,end=end,symbols=symbols))
        stage=LOCAL.with_suffix(".tmp")
        stage.write_text(json.dumps(report,separators=(",",":")),encoding="utf8");stage.replace(LOCAL)
    return report


def verify(z):
    assert z["protocol"]==SPEC and z["environment"]=="india_testnet" and z["orders"]==0
    assert "".join(r["arm"] for r in z["rounds"])==SEQUENCE
    previous=None;passes=Counter();lasts=Counter();stats={}
    for entry in z["rounds"]:
        start,end=entry["start"],entry["end"];arm=entry["arm"]
        assert guarded_start(start) and (previous is None or start-previous>=7)
        previous=end
        good=0
        logs=[(k,v) for row in entry["symbols"].values() for k,v in row["calls"].items()]
        if arm=="B":
            assert max(v["end"] for k,v in logs if k in KINDS[:2])<=min(v["start"] for k,v in logs if k in KINDS[2:])
        assert set(entry["symbols"])==set(SYMBOLS)
        for s,rec in entry["symbols"].items():
            calls=rec["calls"]
            assert set(calls)<=set(KINDS) and all(start<=v["start"]<=v["end"]<=end for v in calls.values())
            if "error" in rec:continue
            assert set(calls)==set(KINDS) and not any("error" in v for v in calls.values())
            assert calls["get_product"]["end"]<=calls["get_product_leverage"]["start"]
            public_book=calls["get_orderbook"];ticker=calls["get_ticker"];b=rec["book"]
            assert all(b[k]==public_book[k] for k in ("bid","ask","bid_size","ask_size"))
            assert D(str(b["mark"]))==D(ticker["mark"]) and D(ticker["mark"])>0
            xs=public_book["published_us"]/1e6;ms=ticker["published_us"]/1e6
            assert b["exchange_at"]==xs and b["mark_at"]==ms and public_book["end"]<=b["received_at"]<=end
            if arm=="B":assert b["received_at"]==public_book["end"]
            assert set(rec["issues"])==set(flags(b,end))
            width=(D(b["ask"])-D(b["bid"]))/D(b["bid"])
            assert rec["spread_eligible"]==(width<=D(".003"))
            ok=not rec["issues"] and rec["static_eligible"] and rec["spread_eligible"]
            good+=ok
            for label,cl,pub in (("book",public_book,xs),("mark",ticker,ms)):
                scope=stats.setdefault(arm+"_"+label,Counter())
                initial=cl["end"]-pub;final=end-pub
                scope["read"]+=1;scope["stale_at_receipt"]+=initial>3
                scope["became_stale"]+=0<=initial<=3 and final>3
                scope["future_at_receipt"]+=initial<0
        passes[arm]+=good;lasts[arm]+=good==4
        print(arm,round(end-start,3),good,"fresh+market-eligible")
    print("Per symbol",passes,"complete",lasts,"sources",stats)


if __name__=="__main__":
    assert sha256((ROOT/"r6_quote_schedule_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if "--capture" in sys.argv:
        LOCAL.parent.mkdir(parents=True,exist_ok=True)
        if LOCAL.exists() or RESULT.exists():raise SystemExit("Original collection already started")
        LOCAL.write_text('{"state":"registered_capture_started"}',encoding="ascii")
        report=asyncio.run(authenticated(run))
        verify(report)
        with RESULT.open("x",encoding="utf8") as out:json.dump(report,out,allow_nan=False,indent=2)
    else:verify(json.loads(RESULT.read_bytes()))
