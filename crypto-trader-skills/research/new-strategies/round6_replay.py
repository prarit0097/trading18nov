"""Replay independently registered positioning rules on four-leg Delta baskets."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import basket_replay as lifecycle
from collect import utc
from replay import day, summarize, valid
from round6_inputs import BLOCKS, inputs
from round6_rules import NAMES, SYMBOLS, propose


def evaluate(raw,features,start,end,products):
    tapes={}
    for sym in SYMBOLS:
        candles=raw[sym]
        tapes[sym]={row["time"]:row for row in candles}
        if len(candles)!=len(tapes[sym]) or any(r["time"]%300 or not valid(r) for r in candles):
            raise ValueError("Invalid Delta candles")
    counts=Counter()
    states={n:dict(cash=lifecycle.CASH,available=start,daily=defaultdict(Decimal),
                   counters=Counter(),baskets=[],unresolved=[]) for n in NAMES}
    for t in range(start,end-600,300):
        if t%3600==0 or t//3600!=(t+600)//3600:
            counts["hour_boundary"]+=1
            continue
        counts["scheduled"]+=1
        history={s:[tapes[s].get(u) for u in range(t-7200,t,300)] for s in SYMBOLS}
        indicators={s:[features[s].get(u) for u in range(t-2400,t-300,300)] for s in SYMBOLS}
        if any(None in series for series in indicators.values()):
            counts["incomplete_external_history"]+=1
            continue
        if any(None in series for series in history.values()):
            counts["incomplete_delta_history"]+=1
            continue
        if any(series[-1]["volume"]<=0 for series in history.values()):
            counts["inactive_prior_delta_trade"]+=1
            continue
        counts["observable_decisions"]+=1
        proposals=propose(indicators,{s:history[s][-1]["close"] for s in SYMBOLS})
        for n,sides in proposals.items():
            if sides is None:continue
            if len(sides)!=4 or set(sides)!=set(SYMBOLS) or any(x not in (-1,1) for x in sides.values()):
                raise ValueError("Incomplete strategy proposal")
            state=states[n]
            counter=state["counters"]
            counter["signals"]+=1
            if t<state["available"]:
                counter["busy_or_suspended"]+=1
                continue
            loss=max(Decimal(0),-state["daily"][day(t+19800)])
            planned=lifecycle.plan(history,sides,t,products,state["cash"],loss)
            if not planned:
                counter["planning_veto"]+=1
                continue
            orders,pre=planned
            counter["planned"]+=1
            status,row=lifecycle.close_basket(tapes,t,orders,sides,products,state["cash"],loss)
            counter[status]+=1
            if status=="opening_budget_veto":continue
            if status!="settled":
                state["unresolved"].append(dict(row,entry=t,kind=status,sides=sides))
                if status=="exit_unobservable":state["available"]=end
                continue
            row.update(cash_before=float(state["cash"]),daily_loss_before=float(loss),pretrade_reserve=pre)
            for leg in row["legs"]:
                net=Decimal(str(leg["gross"]))-Decimal(str(leg["fee"]))-Decimal(str(leg["drag"]))
                state["daily"][day(leg["exit"]+19800)]+=net
                state["cash"]+=net
            row["cash_after"]=float(state["cash"])
            state["baskets"].append(row)
            state["available"]=row["exit"]
    reports={}
    for n,state in states.items():
        b=state["baskets"]
        metrics=summarize(b,start,end,attempts=18)
        legs=[leg for basket in b for leg in basket["legs"]]
        counter=state["counters"]
        passes=(metrics["trades"]>=30 and metrics["trading_days"]>=10 and metrics["net_usd"]>0 and
                metrics["stress_net_usd"]>0 and metrics["lower_day_bootstrap_mean_usd"]>0
                and not state["unresolved"])
        if 4*len(b)!=len(legs) or not abs(float(state["cash"]-lifecycle.CASH)-metrics["net_usd"])<1e-8:
            raise AssertionError("Basket accounting mismatch")
        reports[n]=dict(basket_summary=metrics,leg_summary=summarize(legs,start,end,attempts=18),
                        counters=dict(counter),unresolved=state["unresolved"],baskets=b,passes=passes)
    return dict(coverage=dict(counts),rules=reports)


def run(cache):
    raw,features,manifest=inputs(cache)
    products=json.loads(lifecycle.PRODUCTS.read_bytes())["products"]
    this=Path(__file__).resolve()
    sources={s:sha256((this.parent/s).read_bytes()).hexdigest() for s in (
        "round6_rules.py","round6-protocol.md","round6_inputs.py","round6_replay.py",
        "basket_replay.py","replay.py")}
    out=dict(code_sha256=sources,delta_sha256=manifest["delta_sha256"],
             public_archives_verified=sum(f["status"]=="verified" for f in manifest["binance"]),
             blocks={})
    for label,left,right in BLOCKS:
        out["blocks"][label]=evaluate(raw[label],features,utc(left),utc(right),products)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=run(a.cache)
    a.output.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    for block,b in result["blocks"].items():
        print(block,b["coverage"])
        for name,r in b["rules"].items():
            m=r["basket_summary"]
            print(name,m["trades"],m["wins"],round(m["net_usd"],4),round(m["stress_net_usd"],4),r["counters"])
