"""Training and held-out sensitivity of the round-7 model to deadline target gaps.

Calculate the counterfactual in which closing all remaining contracts at the
registered profit target takes priority over a more favorable timed trade print.
The captured mark OHLC cannot identify the exchange's fill price or sequence.
"""
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import json

import basket_replay as engine
import round7_replay as analysis
from round7_model import ACTIONS, fit

ROOT=Path(__file__).resolve().parent


def amount(x):
    return Decimal(str(x))


def adjusted(leg):
    price=amount(leg["exit_price"])
    target=amount(leg["target"])
    side=leg["side"]
    if leg["reason"]!="deadline" or side*(price-target)<=0:
        return tuple(amount(leg[k]) for k in ("gross","fee","drag")),False
    entry=amount(leg["entry_price"])
    size=amount(leg["quantity"])
    turnover=(entry+target)*size
    return ((target-entry)*size*side,turnover*engine.FEE,turnover*engine.DRAG),True


def aggregate(row,tapes,counts):
    total=[Decimal(0)]*3
    for leg in row["legs"]:
        costs,changed=adjusted(leg)
        if changed:
            counts["capped_favorable_deadline_legs"]+=1
            mark=tapes["MARK:"+leg["symbol"]].get(leg["exit"])
            if mark is None:
                key="deadline_mark_missing"
            elif leg["side"]*(amount(mark["open"])-amount(leg["target"]))<0:
                key="deadline_mark_open_did_not_reach_target"
            else:
                key="deadline_mark_open_reached_target"
            counts[key]+=1
        for j,n in enumerate(costs):total[j]+=n
    return list(map(float,total))


def run():
    train_path=ROOT/"delta-round2.json.gz"
    archive=analysis.deserialize(train_path)
    products=analysis.read(engine.PRODUCTS)["products"]
    base_labels=[]; alternatives=[]
    coverage=defaultdict(Counter)
    for period,left,right in analysis.TRAIN:
        tapes=analysis.index(archive[period])
        for t,history,state in analysis.slots(tapes,analysis.utc(left),analysis.utc(right),Counter()):
            for action in ACTIONS:
                status,row=analysis.evaluate(tapes,t,history,action,engine.CASH,Decimal(0),products)
                if status!="settled":continue
                counts=coverage[period]
                counts["settled_action_labels"]+=1
                notional=sum(l["entry_price"]*l["quantity"] for l in row["legs"])
                original=[row[k] for k in ("gross","fee","drag")]
                alternative=aggregate(row,tapes,counts)
                for target,values in ((base_labels,original),(alternatives,alternative)):
                    gross,fee,drag=values
                    target.append(dict(day=analysis.day(t),state=state,action=action,win=int(gross>fee+drag),
                                       stress_bp=(gross-1.5*(fee+drag))*10000/notional))
    baseline=fit(base_labels)
    assert baseline==analysis.read(ROOT/"round7-frozen.json")["model"]
    other=fit(alternatives)
    result=analysis.read(ROOT/"round7-results.json")
    heldout=analysis.deserialize(ROOT/"round7-delta.json.gz")
    comparison={}
    for period, block in result["blocks"].items():
        counts=Counter()
        tapes=analysis.index(heldout[period])
        adjusted_net=[]
        for row in block["baskets"]:
            gross,fee,drag=aggregate(row,tapes,counts)
            adjusted_net.append(gross-fee-drag)
        comparison[period]=dict(same_original_settled_baskets=len(adjusted_net),
                                original_net=block["basket_summary"]["net_usd"] if adjusted_net else None,
                                target_first_net=sum(adjusted_net) if adjusted_net else None,
                                changed_legs=dict(counts))
    def choices(model):return {k:v["action"] for k,v in model["states"].items()}
    return dict(scope="Post-test training sensitivity and fixed original held-out fills, no new performance test",
        archives={p.name:analysis.digest(p) for p in (train_path,ROOT/"round7-delta.json.gz",ROOT/"round7-frozen.json")},
        counts=coverage, original_policy=choices(baseline),alternate_policy=choices(other),
        original_all_long_daymean_stressed_bp=baseline["pooled"]["all_long"]["stress_bp"],
        alternate_all_long_daymean_stressed_bp=other["pooled"]["all_long"]["stress_bp"],
        original_action_probability=baseline["pooled"]["all_long"]["probability"],
        alternate_action_probability=other["pooled"]["all_long"]["probability"],heldout_original_entries=comparison)


if __name__=="__main__":
    analysis.write(ROOT/"deadline-bracket-audit.json",run())
