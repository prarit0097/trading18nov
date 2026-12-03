"""Recalculate the prior-cost gate in integer units and enumerate all 16 endpoints."""
from collections import Counter, defaultdict
from datetime import date,timedelta,datetime,timezone
from decimal import Decimal
import gzip
from itertools import product
import json
from pathlib import Path

from vol_budget import study

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
LOT=(3,30,3000,3000)  # underlying units in thousandths, for three contracts
USD=10**7  # price scaled by 10,000 times units scaled by 1,000


def parsed():
    result=defaultdict(dict)
    for key, obj in json.loads(gzip.decompress((ROOT/"positioning_public_evidence.json.gz").read_bytes())).items():
        if key.startswith("product_"):
            continue
        block,s,*_=key.split("_")
        for row in json.loads(obj["raw"],parse_float=Decimal)["result"]:
            price=Decimal(row["open"])*10000
            assert int(price)==price
            if row["volume"]>=3:
                result[block][s,row["time"]]=int(price)
    return result


def audit():
    market=parsed()
    summary,saved=study()
    assert summary==json.loads((ROOT/"vol_budget_results.json").read_bytes())
    for block,start in [("july",date(2026,7,16)),("august",date(2026,8,16))]:
        inputs=market[block]
        reference={r["t"]:r for r in saved[block]}
        checks=Counter()
        for day_id in range(15):
            day=start+timedelta(days=day_id)
            for hour,minute in product(range(24),(5,20,35)):
                t=int(datetime(day.year,day.month,day.day,hour,minute,tzinfo=timezone.utc).timestamp())
                ref=reference[t]
                try:
                    hist=[[inputs[s,t-i*300] for i in range(13,0,-1)] for s in COINS]
                except KeyError:
                    assert ref["gate"]=="unknown_history"
                    checks["unknown_history"]+=1
                    continue
                signed=[]
                prior_gross=prior_notional=0
                for lot,prices in zip(LOT,hist):
                    for j in range(0,12,2):
                        prior_gross+=lot*abs(prices[j+2]-prices[j])
                        prior_notional+=lot*(prices[j+2]+prices[j])
                    signed.append((prices[12]>prices[10])-(prices[12]<prices[10]))
                after=prior_gross*100000-prior_notional*89
                gate="selected" if after>0 else "rejected"
                assert ref["gate"]==gate and ref["trailing_six_net"]*USD*100000==after
                checks[gate]+=1
                try:
                    pairs=[(inputs[s,t],inputs[s,t+600]) for s in COINS]
                except KeyError:
                    assert "cost" not in ref
                    continue
                moves=[(future-now)*lot for (now,future),lot in zip(pairs,LOT)]
                positions={pattern:sum(sign*x for sign,x in zip(pattern,moves)) for pattern in product((-1,1),repeat=4)}
                all_long=positions[(1,1,1,1)]
                expected=dict(perfect_direction=max(positions.values()),common_direction=max(all_long,-all_long),
                    always_long=all_long,last_direction=positions.get(tuple(signed)))
                cost_num=89*sum((a+b)*lot for (a,b),lot in zip(pairs,LOT))
                assert ref["cost"]*USD*100000==cost_num
                for mode,amount in expected.items():
                    if amount is None:
                        assert ref["gross"][mode] is None
                        continue
                    assert ref["gross"][mode]*USD==amount
                    checks[gate,mode,"observed"]+=1
                    checks[gate,mode,"positive"]+=int(100000*amount>cost_num)
                    checks[gate,mode,"stress_positive"]+=int(200000*amount>3*cost_num)
        block_result=summary["blocks"][block]
        assert len(reference)==block_result["scheduled"]==15*24*3
        for gate,count in block_result["counts"].items():
            assert checks[gate]==count
        for gate,models in block_result["cohorts"].items():
            for mode,metrics in models.items():
                for key in ("observed","positive","stress_positive"):
                    assert checks[gate,mode,key]==metrics[key]
        print(block,"verified",len(reference),"unselected and selected clocks, four-direction oracle and causal controls")


if __name__=="__main__":
    audit()
