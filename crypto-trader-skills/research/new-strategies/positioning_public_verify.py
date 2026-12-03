"""Reprice every published simulated leg independently against the public production OHLC."""
from collections import defaultdict
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
import json

from positioning_public import REG,REPORT,inputs,engine


def amount(x):return D(str(x))


def verify():
    reg=json.loads(REG.read_bytes())
    report=json.loads(REPORT.read_bytes())
    public,tapes=inputs(reg)
    specs=json.loads(engine.PRODUCTS.read_bytes())["products"]
    count=0
    for block,section in report["blocks"].items():
        for scheme in ("models","production_tick_models"):
            for name,model in section[scheme].items():
                assert [(r["t"],r["sides"]) for r in model["events"]]==[
                    (x["t"],{s:(1 if name=="all_long" else v if name=="candidate" else -v) for s,v in x["sides"].items()})
                    for x in reg["blocks"][block]["events"]]
                equity=peak=dd=D(0);totals=defaultdict(D);wins=closed=0;last_exit=0
                for row in model["events"]:
                    if row["status"]!="settled":continue
                    r=row["outcome"];basket=D(0);closed+=1
                    assert r["entry"]>=last_exit and r["exit"]<=r["entry"]+600 and len(r["legs"])==4
                    last_exit=r["exit"]
                    for leg in r["legs"]:
                        s=leg["symbol"];t=r["entry"];side=row["sides"][s];bars=tapes[block][s]
                        entry=amount(bars[t]["open"]);size=3*amount(specs[s]["contract_value"])
                        tick=amount((public if scheme=="production_tick_models" else specs)[s]["tick_size"])
                        stop=(entry*(1-side*D(".01"))/tick).to_integral_value(rounding=ROUND_CEILING if side<0 else ROUND_FLOOR)*tick
                        target=(entry*(1+side*D(".02"))/tick).to_integral_value(rounding=ROUND_CEILING if side>0 else ROUND_FLOOR)*tick
                        assert (entry,stop,target,size)==tuple(amount(leg[k]) for k in ("entry_price","stop","target","quantity"))
                        for at in (t,t+300):
                            bar=bars[at]
                            if bar["volume"]<=0:continue
                            o,lo,hi=(amount(bar[k]) for k in ("open","low","high"))
                            if (o-stop)*side<=0: px,when=o,at
                            elif (o-target)*side>=0:px,when=target,at
                            elif (lo<=stop if side==1 else hi>=stop):px,when=stop,at+300
                            elif (hi>=target if side==1 else lo<=target):px,when=target,at+300
                            else:continue
                            break
                        else:
                            when=t+600;px=amount(bars[when]["open"]);assert bars[when]["volume"]>0
                        gross=(px-entry)*side*size;fee=(px+entry)*size*D(".00059");drag=(px+entry)*size*D(".00030")
                        assert (px,when)==(amount(leg["exit_price"]),leg["exit"])
                        for k,v in (("gross",gross),("fee",fee),("drag",drag)):
                            assert abs(v-amount(leg[k]))<D("1e-10");totals[k]+=v
                        basket+=gross-fee-drag;count+=1
                    wins+=basket>0;equity+=basket;peak=max(peak,equity);dd=max(dd,peak-equity)
                stats=model["metrics"]
                assert stats["wins"]==wins and stats["trades"]==closed
                for k,v in (("net_usd",equity),("closed_drawdown_usd",dd),("gross_usd",totals["gross"]),
                            ("stress_net_usd",totals["gross"]-D("1.5")*(totals["fee"]+totals["drag"]))):
                    assert abs(amount(stats[k])-v)<D("1e-8")
    print(count,"leg observations reconciled across two tick conventions, two blocks and three model arms.")


if __name__=="__main__":verify()
