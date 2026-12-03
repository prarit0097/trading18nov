"""Offline independent reconstruction of all four-symbol poll timing and matching."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

ROOT=Path(__file__).resolve().parent
FIELDS={"get_product","get_product_leverage","get_ticker","get_orderbook"}


def inspect():
    p=ROOT/"r6_quote_schedule_results.json";z=json.loads(p.read_bytes());schedules=("AB","BA","BA","AB")
    assert z["protocol"]==sha256((ROOT/"r6_quote_schedule_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert z["orders"]==0 and z["environment"]=="india_testnet" and len(z["rounds"])==8
    summary=defaultdict(Counter);delays=defaultdict(list);passes=defaultdict(list)
    slices=[];prior=None
    for r,arm in zip(z["rounds"],"".join(schedules),strict=True):
        a,b=r["start"],r["end"];assert b>=a and r["arm"]==arm and (prior is None or a-prior>=7)
        prior=b;delays[arm,"round"].append(b-a);measured=[]
        assert all(not -20<=a%3600-s<=75 for s in (300,1200,2100))
        if arm=="B":
            first=max(v["end"] for item in r["symbols"].values() for k,v in item["calls"].items() if k in {"get_product","get_product_leverage"})
            last=min(v["start"] for item in r["symbols"].values() for k,v in item["calls"].items() if k in {"get_orderbook","get_ticker"})
            assert first<=last
        for symbol,q in r["symbols"].items():
            calls=q["calls"];summary[arm]["calls"]+=len(calls);assert set(calls)<=FIELDS
            assert all(a<=v["start"]<=v["end"]<=b for v in calls.values())
            if "error" in q:
                summary[arm]["incomplete"]+=1;continue
            assert set(calls)==FIELDS
            n=q["book"];book=calls["get_orderbook"];mark=calls["get_ticker"]
            ask,bid=D(n["ask"]),D(n["bid"])
            assert (ask,bid,D(n["mark"]))==(D(book["ask"]),D(book["bid"]),D(mark["mark"]))
            assert (n["bid_size"],n["ask_size"])==(book["bid_size"],book["ask_size"])
            times={"exchange_at":book["published_us"]*1e-6,"mark_at":mark["published_us"]*1e-6,"received_at":n["received_at"]}
            errors=[]
            for k,t in times.items():
                assert abs(t-n[k])<.000001
                if t>b:errors.append(k+"_future")
                elif b-t>3:errors.append(k+"_stale")
            if times["exchange_at"]>n["received_at"]:errors.append("book_after_receipt")
            if min(n["ask_size"],n["bid_size"])<3 or not ask>bid>0:errors.append("price_or_depth")
            assert set(errors)==set(q["issues"])
            assert q["spread_eligible"]==(ask-bid<=bid*D(".003"))
            for k,src in (("book",book),("mark",mark)):
                receipt_age=src["end"]-src["published_us"]/1e6
                final_age=b-src["published_us"]/1e6
                summary[arm][k+"_stale_on_arrival"]+=receipt_age>3
                summary[arm][k+"_aged_out"]+=0<=receipt_age<=3 and final_age>3
                summary[arm][k+"_future_at_receipt"]+=receipt_age<0
                delays[arm,k+"_post_receipt"].append(b-src["end"])
            summary[arm]["fresh"]+=not errors
            if not errors and q["spread_eligible"] and q["static_eligible"]:measured.append(symbol)
        summary[arm]["four"]+=len(measured)==4
        passes[arm].append(len(measured));slices.append((arm,len(measured)))
    print("Time UTC",[(datetime.fromtimestamp(e[k],timezone.utc).isoformat()) for e,k in ((z["rounds"][0],"start"),(z["rounds"][-1],"end"))])
    print("Medians in seconds",{"/".join(k):round(median(v),4) for k,v in delays.items()})
    print("Components",dict(summary),"per-round",dict(passes))
    print("Matched B minus A",[(dict(slices[i:i+2])["B"]-dict(slices[i:i+2])["A"]) for i in range(0,8,2)])


if __name__=="__main__":inspect()
