"""Conditional opportunity ceilings at recorded Delta fill timestamps. Publishes aggregates only."""
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from itertools import product
from pathlib import Path
from hashlib import sha256
import json
import sys

from fill_reference import BOOK, FOUR, read_trades
from external_fee_effect import workbook_rows

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"payoff_frontier_results.json"
VALUATIONS=("gross","mark_move","spot_move")
SCENARIOS=("opposite_funding","same_funding","adverse_funding","favorable_funding")
D=Decimal


def snapshot(values):
    return dict(n=len(values),wins=sum(v>0 for v in values),flat=sum(v==0 for v in values),net_usd=str(sum(values,D(0))))


def payoffs(row,field,case):
    # Positive signed funding is a credit to the historical long. Short funding is hypothetical.
    gross,fees,funding=(row[k] for k in (field,"fees","funding"))
    hypothetical={"opposite_funding":-funding,"same_funding":funding,
                  "adverse_funding":-abs(funding),"favorable_funding":abs(funding)}[case]
    return gross-fees+funding,-gross-fees+hypothetical


def simulate(groups,field,case):
    actual,leg_best,unified,independent,long_baskets=[],[],[],[],[]
    per_coin=defaultdict(lambda:[D(0),D(0)])
    costs=total_abs=D(0)
    for basket in groups:
        choices=[payoffs(r,field,case) for r in basket]
        costs+=sum(r["fees"] for r in basket)
        total_abs+=sum(abs(r[field]) for r in basket)
        for r,p in zip(basket,choices):
            actual.append(p[0]);leg_best.append(max(p))
            for j in (0,1):per_coin[r["symbol"]][j]+=p[j]
        all_long,all_short=map(sum,zip(*choices))
        long_baskets.append(all_long);unified.append(max(all_long,all_short))
        independent.append(sum(max(p) for p in choices))
    earnings=dict(long_legs=snapshot(actual),best_legs=snapshot(leg_best),long_baskets=snapshot(long_baskets),
        best_common_baskets=snapshot(unified),best_leg_specific_baskets=snapshot(independent),
        best_one_fixed_side_per_coin_total_usd=str(sum(max(q) for q in per_coin.values())),
        total_fees_usd=str(costs),sum_absolute_leg_price_pnl_usd=str(total_abs))
    if case=="opposite_funding":
        # Long vs short pre-fee payoffs are exactly +x and -x in this model.
        # To break even: 2*correct_absolute_movement - total_absolute_movement = fees.
        cohorts={"independent_leg":leg_best,"common_basket":unified}
        earnings["required_move_weighted_direction_accuracy"]={}
        for name,chosen in cohorts.items():
            movement=sum(chosen)+costs
            earnings["required_move_weighted_direction_accuracy"][name]=str((1+costs/movement)/2) if movement else None
    return earnings


def scenario(groups):
    return {field:{case:simulate(groups,field,case) for case in SCENARIOS} for field in VALUATIONS}


def independent_check(slots,expected):
    from fill_reference_checks import load_legs
    raw,receipt=load_legs()
    assert receipt["verified_legs"]==209
    reconstructed=defaultdict(list)
    for row in raw:
        r=row["expected"];reconstructed[row["batch"]].append(dict(r,symbol=row["s"]))
    assert set(reconstructed)=={t for t,_ in slots}
    assert all(len(batch)==len({r["symbol"] for r in batch}) for _,batch in slots)
    for batch, rows in slots:
        index={r["symbol"]:r for r in reconstructed[batch]}
        assert len(index)==len(rows)
        for r in rows:
            assert all(r[k]==index[r["symbol"]][k] for k in (*VALUATIONS,"funding","fees","net"))
    # Enumerate all coin-side assignments; the common-sign policy restricts the universe to two.
    for field in VALUATIONS:
        for case in SCENARIOS:
            common=[];mixed=[];best_legs=[]
            for rows in reconstructed.values():
                values={}
                for vector in product((1,-1),repeat=len(rows)):
                    total=D(0)
                    for s,r in zip(vector,rows):
                        funding=r["funding"]
                        if s<0:
                            funding={"opposite_funding":-funding,"same_funding":funding,
                                "adverse_funding":-abs(funding),"favorable_funding":abs(funding)}[case]
                        total+=s*r[field]+funding-r["fees"]
                    values[vector]=total
                mixed.append(max(values.values()));common.append(max(v for ss,v in values.items() if min(ss)==max(ss)))
                for r in rows:
                    f=r["funding"];hyp={"opposite_funding":-f,"same_funding":f,"adverse_funding":-abs(f),"favorable_funding":abs(f)}[case]
                    best_legs.append(max(r[field]+f,-r[field]+hyp)-r["fees"])
            for key,vals in (("best_common_baskets",common),("best_leg_specific_baskets",mixed),("best_legs",best_legs)):
                got=expected[field][case][key]
                assert got["n"]==len(vals) and got["wins"]==sum(v>0 for v in vals) and D(got["net_usd"])==sum(vals)
    return {k:v for k,v in receipt["wallet_rows"].items()}


def main():
    slots=read_trades();all_rows=[rs for _,rs in slots]
    groups={"all":all_rows,"exact_four":[g for g in all_rows if {r["symbol"] for r in g}==FOUR],
            "other_compositions":[g for g in all_rows if {r["symbol"] for r in g}!=FOUR]}
    by_day=defaultdict(list)
    for t,g in slots:
        stamp=datetime.fromtimestamp(t//10**9,timezone.utc)
        by_day["decision_utc_"+str(stamp.date())].append(g)
        by_day["decision_ist_"+str(stamp.astimezone(timezone(timedelta(hours=5,minutes=30))).date())].append(g)
    for symbol in sorted({r["symbol"] for g in all_rows for r in g}):
        groups["coin_"+symbol]=[[r] for g in all_rows for r in g if r["symbol"]==symbol]
    # The entire local accounting day is already represented by all; record local denominators explicitly.
    result={k:scenario(g) for k,g in {**groups,**{k:g for k,g in by_day.items() if "_utc_" in k}}.items()}
    source_check=independent_check(slots,result["all"])
    funding=[r["funding"] for g in all_rows for r in g]
    audit=dict(workbook_sha256=sha256(BOOK.read_bytes()).hexdigest(),new_orders=0,source_receipts=source_check,
               funding_legs=sum(v!=0 for v in funding),funding_signed_usd=str(sum(funding)),funding_absolute_usd=str(sum(map(abs,funding))),
               local_days={k:dict(baskets=len(g),legs=sum(map(len,g))) for k,g in by_day.items() if "_ist_" in k},
               groups=result)
    OUT.write_text(json.dumps(audit,indent=2)+"\n",encoding="utf8")
    for key,view in result.items():
        v=view["gross"]["opposite_funding"]
        print(key,*(f"{v[k]['wins']}/{v[k]['n']}:{v[k]['net_usd']}" for k in ("long_legs","best_legs","long_baskets","best_common_baskets","best_leg_specific_baskets")))


def check_public_workbook():
    published=json.loads(OUT.read_bytes());assert published["workbook_sha256"]==sha256(BOOK.read_bytes()).hexdigest()
    groups=defaultdict(list)
    for row in workbook_rows(BOOK).values():
        assert row["Verified"]=="Yes" and row["Side"]=="long" and row["Filled"]==row["Exited"]==3
        groups[row["Batch ID"]].append(dict(symbol=row["Coin"],gross=D(str(row["Gross P&L $"])),
            fees=D(str(row["Fees $"])),funding=D(str(row["Funding $"]))))
    all_rows=list(groups.values())
    for label,baskets in (("all",all_rows),("exact_four",[g for g in all_rows if {r["symbol"] for r in g}==FOUR])):
        for case in SCENARIOS:
            now=simulate(baskets,"gross",case);saved=published["groups"][label]["gross"][case]
            for field in ("long_legs","best_legs","long_baskets","best_common_baskets","best_leg_specific_baskets"):
                assert now[field]["wins"]==saved[field]["wins"] and now[field]["n"]==saved[field]["n"]
                assert abs(D(now[field]["net_usd"])-D(saved[field]["net_usd"]))<D(".000001")
    print("Shared workbook reproduces all and exact-four same-fill ceilings under all four funding assumptions.")


if __name__=="__main__":
    if "--check-workbook" not in sys.argv:main()
    check_public_workbook()
