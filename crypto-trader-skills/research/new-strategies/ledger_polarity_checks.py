"""Independent source reconstruction of staged ranks, signed risk and contemporaneous cohorts."""
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from itertools import combinations
import json
from pathlib import Path

from fill_reference_checks import ACCOUNT, workbook

HERE=Path(__file__).resolve().parent


def blocked(plans,short,terms):
    losses=[];margins=[]
    for p in plans:
        s=p["symbol"];q=D(p["quantity"]);px=D(p["limit"]);tick=D(terms[s]["tick_size"])
        def grid(v,up):
            return tick*(v/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)
        stopped=grid(px*(D("1.01") if s==short else D(".99")),s==short)
        target=grid(px*(D(".98") if s==short else D("1.02")),s!=short)
        turn=q*(px+max(stopped,target))
        fee=turn*max(D(".001"),D(terms[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
        losses.append(abs(stopped-px)*q+fee+turn*D(".0003")+D(".50"))
        margins.append(px*q/D(p["leverage"])+fee)
    out=set()
    if max(losses)>10:out.add("per_leg_loss")
    if sum(losses)>30:out.add("basket_loss")
    if sum(margins)>D("136.80")*D(".80"):out.add("margin")
    return out


def main():
    projected=json.loads((HERE/"ledger_polarity_results.json").read_bytes())
    terms=json.loads((ACCOUNT/"candidate-input-products.json").read_bytes())["products"]
    entries=json.loads((ACCOUNT/"entries.json").read_bytes())
    # Reconcile only the independently matched order IDs with the original workbook.
    w=workbook(); rounds=defaultdict(list)
    for e in entries:rounds[e["batch_id"]].append(e)
    totals=defaultdict(list);veto=Counter();why=Counter();allranks=0
    for ix,group in enumerate(sorted(rounds.values(),key=lambda rr:int(rr[0]["batch_id"][5:]))):
        t=int(group[0]["batch_id"][5:]); half="earlier" if ix<len(rounds)//2 else "later"
        cues=[e["signal"] for e in group]
        if any("closed_at" not in sig for sig in cues):continue
        if len({v["closed_at"] for v in cues})!=1 or not 0<t-cues[0]["closed_at"]*10**9<=300*10**9:continue
        # Cross-multiply each pair: never divide or use the producer's ranking function.
        ranks=Counter()
        for x,y in combinations(group,2):
            a,b=x["signal"],y["signal"]
            diff=D(a["entry"])*D(b["breakout_level"])-D(b["entry"])*D(a["breakout_level"])
            if diff!=0:ranks[(x if diff>0 else y)["plan"]["symbol"]]+=1
        coins={e["plan"]["symbol"] for e in group}
        minrank=[s for s in coins if ranks[s]==min(ranks[k] for k in coins)]
        maxrank=[s for s in coins if ranks[s]==max(ranks[k] for k in coins)]
        if len(minrank)!=1 or len(maxrank)!=1:continue
        allranks+=1
        reasons=set().union(*(blocked([e["plan"] for e in group],k,terms) for k in coins|{None}))
        if reasons:veto[tuple(sorted(reasons))]+=1
        full=all(e["state"]=="filled" for e in group)
        if not full:continue
        if reasons:why[tuple(sorted(reasons))]+=1
        sets=["all_complete"]+([] if reasons else ["common_reserve"])
        for policy,short in [("long",None),("weak",minrank[0]),("strong",maxrank[0])]:
            net=D(0)
            for e in group:
                r=w[str(e["order"]["id"])]
                assert r["Batch ID"]==e["batch_id"] and r["Coin"]==e["plan"]["symbol"] and r["Filled"]==3
                sign=-1 if r["Coin"]==short else 1
                net+=sign*(D(str(r["Gross P&L $"]))+D(str(r["Funding $"])))-D(str(r["Fees $"]))
            for typ in sets:
                for h in (half,"all"):totals[typ,h,policy].append(net)
    assert allranks==sum(q.get("signal_valid",0) for q in projected["coverage"].values())
    for key,values in totals.items():
        typ,h,policy=key
        expected=projected["results"][typ][h]["policies"]["same_fill_prices"][policy]
        assert expected["baskets"]==len(values) and expected["basket_wins"]==sum(v>0 for v in values)
        assert abs(D(expected["net"])-sum(values))<D(".000001")
    print("Independently matched workbook outcomes, all five signed reserves, ranks and both subperiods.")
    print("Ranked veto reasons",dict(veto),"fully observed veto reasons",dict(why))


if __name__=="__main__":main()

