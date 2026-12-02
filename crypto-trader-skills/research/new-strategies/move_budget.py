"""Quantify how often absolute deadline-to-deadline moves cover basket friction.

This compares the best hindsight direction of each leg on fixed, non-overlapping
ten-minute clocks. It is an idealized cost diagnostic and has no entry signal.
"""
import gzip
import json
from pathlib import Path
from statistics import median

from basket_replay import PERIODS, SYMBOLS
from collect import utc
from replay import FEE, DRAG
from round2 import UNITS


def audit(path):
    data=json.loads(gzip.decompress(path.read_bytes()))
    output={}
    for name,b in data.items():
        month=PERIODS[name]
        first,end=utc(f"2026-{month:02}-01"),utc(f"2026-{month:02}-16")
        series={s:{r["time"]:r for r in b[s]} for s in SYMBOLS}
        counts=dict(scheduled=0,missing_trade_endpoint=0,observed=0,
                    positive_with_perfect_foresight=0,positive_with_long_only=0)
        move,fees,slips=[],[],[]
        for t in range(first,end-600,600):
            if t%3600==0 or t//3600!=(t+600)//3600:
                continue
            counts["scheduled"]+=1
            pairs=[(s,series[s].get(t),series[s].get(t+600)) for s in SYMBOLS]
            if any(not a or not z or min(a["volume"],z["volume"])<=0 for s,a,z in pairs):
                counts["missing_trade_endpoint"]+=1
                continue
            counts["observed"]+=1
            legs=[UNITS[s]*(z["open"]-a["open"]) for s,a,z in pairs]
            turn=sum(UNITS[s]*(z["open"]+a["open"]) for s,a,z in pairs)
            gross=sum(abs(x) for x in legs)
            cost=turn*(FEE+DRAG)
            counts["positive_with_perfect_foresight"]+=gross>cost
            counts["positive_with_long_only"]+=sum(legs)>cost
            move.append(gross)
            fees.append(turn*FEE)
            slips.append(turn*DRAG)
        eligible=counts["observed"]
        output[name]=dict(counts=counts,clairvoyant_positive_fraction=counts["positive_with_perfect_foresight"]/eligible if eligible else None,
                          median_max_gross_usd=median(move) if eligible else None,
                          median_round_trip_fee_usd=median(fees) if eligible else None,
                          median_execution_allowance_usd=median(slips) if eligible else None)
    return output


if __name__=="__main__":
    periods={}
    for path in ("delta-round2.json.gz","delta-basket-repeat.json.gz"):
        periods.update(audit(Path(path)))
    out=dict(periods=periods,units="One four-leg basket of three contracts on each market.",
             limitations="Ten-minute entry and exit candle opens on all four active markets; selective missing coverage. "
                         "Ignores intraperiod brackets, actual books and margin. Perfect hindsight is unavailable in trading. "
                         "Only a ceiling for compulsory entry on this fixed clock and deadline-only price model. "
                         "It places no upper bound on the win rate of a selective signal or another execution model.")
    Path("move-budget.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    print([(k,round(v["clairvoyant_positive_fraction"]*100,1),v["counts"]["observed"]) for k,v in periods.items()])
