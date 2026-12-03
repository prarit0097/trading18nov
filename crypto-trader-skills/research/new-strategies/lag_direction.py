"""Direction-choice diagnostic on the 101 standalone candidate baskets with known prices."""
import gzip
import json
from collections import Counter
from decimal import Decimal
from itertools import product
from pathlib import Path

from lag_response import CASH, INPUTS, KEYS, PRODUCTS, SYMBOLS, trial

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"lag_direction_results.json"


def evaluate():
    markets=json.loads(gzip.decompress(INPUTS.read_bytes()))["blocks"]
    outcomes=json.loads((ROOT/"lag_response_results.json").read_bytes())["blocks"]
    products=json.loads(PRODUCTS.read_bytes())["products"]
    result={}
    for label,block in markets.items():
        tapes={s:{row[0]:dict(zip(KEYS,row)) for row in rows} for s,rows in block["delta"].items()}
        rows=[]
        for event in outcomes[label]["events"]:
            original=event["standalone"]
            if original["status"]!="settled":
                continue
            nets={}
            missing=Counter()
            for sides in product((1,-1),repeat=4):
                direction=dict(zip(SYMBOLS,sides))
                attempt=trial(event["t"],tapes,products,direction,CASH,Decimal(0))
                if attempt["status"]!="settled":
                    missing[attempt["status"]]+=1
                    continue
                tag="".join("L" if s==1 else "S" for s in sides)
                estimate=attempt["models"]["candidate"]
                nets[tag]=[estimate["net"],estimate["stress"]]
                if direction==event["sides"]:
                    assert estimate==original["models"]["candidate"]
            rows.append(dict(t=event["t"],nets=nets,missing=missing))
        complete=[r["nets"] for r in rows if len(r["nets"])==16]
        winners=[sum(x[0]>0 for x in v.values()) for v in complete]
        result[label]=dict(total=len(rows),complete=len(complete),density=dict(Counter(winners)),
            potentially_profitable=sum(n>0 for n in winners),
            any_stressed_win=sum(max(x[1] for x in v.values())>0 for v in complete),
            random_mean_win=sum(winners)/(len(complete)*16) if complete else None,rows=rows)
    return result


if __name__=="__main__":
    import sys
    data=evaluate()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(data,separators=(",",":"))+"\n",encoding="utf8")
    assert json.loads(OUT.read_bytes())==json.loads(json.dumps(data))
    for name,row in data.items():
        print(name,{k:v for k,v in row.items() if k!="rows"})
