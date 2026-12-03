"""Decompose the signed basket's displayed gross, fees and execution allowance at either interval bound."""
import argparse
from decimal import Decimal as D
import gzip
import json

import quote_queue
from vol_queue import DISCOVERY, ROOT, SLOTS, publish_json

FEE=D("0.00059")
ALLOWANCE=D("0.00030")


def bounds(books,metadata,side_code,reference):
    if reference is None or reference["status"]!="priced_public_endpoint":
        return None
    assert len(side_code)==4 and set(side_code)<={"S","L"}
    ends=[]
    for upper in (False,True):
        legs={}
        for s,code in zip(quote_queue.SYMBOLS,side_code):
            buy=code=="L"
            q=3*D(str(metadata[s]["contract_value"]))
            opens=list(map(D,books["attempt"]["symbols"][s]["ask_values" if buy else "bid_values"]))
            closes=list(map(D,books["exit"]["symbols"][s]["bid_values" if buy else "ask_values"]))
            entry=(min if buy==upper else max)(opens)
            exit_=(max if buy==upper else min)(closes)
            gross=q*(exit_-entry)*(1 if buy else -1)
            turnover=q*(entry+exit_)
            commission=FEE*turnover
            drag=ALLOWANCE*turnover
            legs[s]=dict(contracts=3,units=str(q),side=code,entry=str(entry),exit=str(exit_),gross=str(gross),
                         turnover=str(turnover),fee=str(commission),allowance=str(drag),net=str(gross-commission-drag))
        sums={k:sum(D(r[k]) for r in legs.values()) for k in ("gross","turnover","fee","allowance","net")}
        stress=sums["gross"]-D("1.5")*(sums["fee"]+sums["allowance"])
        assert sums["net"]==D(reference["net"][upper]) and stress==D(reference["stress_net"][upper])
        assert sums["gross"]-sums["fee"]-sums["allowance"]==sums["net"]
        ends.append(dict(legs=legs,**{k:str(v) for k,v in sums.items()},stress_net=str(stress)))
    return dict(lower=ends[0],upper=ends[1])


def compose(slot):
    evidence=json.loads((ROOT/f"vol_queue_{slot}_results.json").read_bytes())
    path=quote_queue.SOURCES[slot] if slot in quote_queue.SOURCES else ROOT/f"vol_queue_{slot}_native.json.gz"
    meta=json.loads(gzip.decompress(path.read_bytes()))["products"]
    book_name=f"quote_queue_{slot}_results.json" if slot in quote_queue.SOURCES else f"vol_queue_{slot}_books.json"
    books=json.loads((ROOT/book_name).read_bytes())
    assert evidence["queue_source_sha256"]==books["source_sha256"]==quote_queue.digest(path.read_bytes())
    code=evidence["direction"]
    rows=dict(long=bounds(books,meta,"LLLL",evidence["long"]))
    for label,side in (("candidate",code),("mirror",code.translate(str.maketrans("LS","SL")) if code else None)):
        rows[label]=bounds(books,meta,side,evidence[label]) if side else None
    return dict(slot=slot,role=evidence["role"],direction=code,models=rows,actual_fees=None,account_net=None)


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("slots",nargs="+",type=int,choices=(DISCOVERY,*SLOTS))
    for slot in args.parse_args().slots:
        result=compose(slot)
        publish_json(ROOT/f"vol_queue_{slot}_costs.json",result)
        r=result["models"]["candidate"]
        print(slot,{k:r["lower"][k] for k in ("gross","fee","allowance","net","stress_net")} if r else "unpriced")
