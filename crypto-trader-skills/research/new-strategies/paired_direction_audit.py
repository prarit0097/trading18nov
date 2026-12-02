"""Reprice the same previously settled four-contract-market baskets with alternative sides.

Counterfactuals keep the original entry clocks, modeled capital, three contracts per
coin, per-product leverage, stops, targets, deadline, fees, drag and cash checks.
This is conditional attribution, not a simulation of a separately funded strategy.
"""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path

import basket_replay as engine
from replay import day

ROOT=Path(__file__).resolve().parent
SOURCES=(("r5_discovery","basket-discovery.json","delta-round2.json.gz"),
         ("r5_repeat","basket-repeat.json","delta-basket-repeat.json.gz"),
         ("r6","round6-results.json","round6-delta.json.gz"),
         ("r7","round7-results.json","round7-delta.json.gz"))
SIDES=("registered","inverted","all_long","all_short")


def price(leg):
    return D(str(leg["gross"]))-D(str(leg["fee"]))-D(str(leg["drag"]))


def audit():
    result={}
    hashes={}
    products=json.loads(engine.PRODUCTS.read_bytes())["products"]
    for study,source,tape in SOURCES:
        inputs=[(ROOT/n).read_bytes() for n in (source,tape)]
        hashes.update({name:sha256(data).hexdigest() for name,data in zip((source,tape),inputs)})
        historical=json.loads(inputs[0])
        archive=json.loads(gzip.decompress(inputs[1]))
        for period,block in historical["blocks"].items():
            indexed={s:{x["time"]:x for x in archive[period][s]} for s in engine.SYMBOLS}
            for rule,run in block.get("rules",{"state_policy":block}).items():
                label="/".join((study,period,rule))
                counts=Counter()
                daily=defaultdict(D)
                net=defaultdict(list)
                for b in sorted(run["baskets"],key=lambda b:b["entry"]):
                    counts["original_settled"]+=1
                    t=b["entry"]
                    cash=D(str(b["cash_before"]))
                    loss=D(str(b.get("daily_loss_before",max(D(0),-daily[day(t+19800)]))))
                    orders=[dict(symbol=l["symbol"],quantity=str(l["quantity"]),leverage=l["leverage"]) for l in b["legs"]]
                    original={l["symbol"]:l["side"] for l in b["legs"]}
                    for l in b["legs"]:
                        daily[day(l["exit"]+19800)]+=price(l)
                    previous={s:D(str(indexed[s][t-300]["close"])) for s in engine.SYMBOLS}
                    signs=(original,{s:-v for s,v in original.items()},dict.fromkeys(original,1),dict.fromkeys(original,-1))
                    paired={}
                    for name,sides in zip(SIDES,signs):
                        if not engine.reserve(orders,previous,sides,products,cash,loss):
                            counts[name+"_prior_budget_veto"]+=1
                            continue
                        status,alt=engine.close_basket(indexed,t,orders,sides,products,cash,loss)
                        if status!="settled":
                            counts[name+"_"+status]+=1
                            continue
                        pnl=sum(price(l) for l in alt["legs"])
                        if name=="registered":
                            assert abs(pnl-sum(price(l) for l in b["legs"]))<D(".0000001")
                        paired[name]=float(pnl)
                    if len(paired)==4:
                        counts["fully_matched"]+=1
                        for name,pnl in paired.items():net[name].append(pnl)
                result[label]=dict(counts=dict(counts),same_clock={
                    k:dict(wins=sum(v>0 for v in values),net_usd=sum(values)) for k,values in net.items()})
    return dict(sources=hashes,groups=result,
                scope="Original settled clocks only; overlapping experiments, conditional on observable paths and original cash. No new strategy qualification.")


if __name__=="__main__":
    (ROOT/"paired-direction-audit.json").write_text(json.dumps(audit(),sort_keys=True,allow_nan=False,indent=2)+"\n",encoding="utf8")
