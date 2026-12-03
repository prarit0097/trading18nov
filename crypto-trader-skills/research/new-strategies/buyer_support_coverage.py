"""Measure all-clock mark and underlying returns for the unchanged buyer filter."""
from collections import defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from buyer_support import ROOT, classify, clocks
from crosslead_v2 import load
from crosslead_v2_capture import listed
from depth_replenishment import SYMBOLS,UNITS,COST

INPUT=ROOT/"buyer_support_coverage_inputs.json.gz"
OUT=ROOT/"buyer_support_coverage_results.json"


def extract():
    tape=load("nov22_dec01",json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes()))
    slots=clocks("nov22_dec01")
    feed={s:tape["BIN:"+s] for s in SYMBOLS}
    rows=[]
    for t in slots:
        why,features=classify(t,feed);prices={}
        for venue in ("delta_mark","binance_trade"):
            legs={}
            for s in SYMBOLS:
                q=tape[("MARK:" if venue=="delta_mark" else "BIN:")+s]
                if t not in q or t+600 not in q:continue
                k="open" if venue=="delta_mark" else 1
                legs[s]=[q[t][k],q[t+600][k]]
            prices[venue]=legs
        rows.append(dict(t=t,why=why,features=features,prices=prices))
    return rows


def evaluate(rows):
    groups=defaultdict(list)
    for r in rows:
        for venue,legs in r["prices"].items():
            if set(legs)!=set(SYMBOLS):continue
            change=cost=D(0)
            for s,pair in legs.items():
                a,b=map(lambda v:D(str(v)),pair)
                change+=UNITS[s]*(b-a)
                cost+=COST*UNITS[s]*(a+b)
            grp="accepted" if r["why"]=="accept" else "declined"
            for k in ("all",str(r["t"]//60%60)):
                groups[(venue,grp,k)].append((r["t"],change,cost))
    report={}
    for (venue,group,k),values in groups.items():
        gross=sum(v[1] for v in values);cost=sum(v[2] for v in values)
        days=defaultdict(D)
        for t,g,c in values:days[listed(t)]+=g-c
        report[f"{venue}/{group}/{k}"]=dict(clocks=len(values),wins=sum(g>c for _,g,c in values),
           gross=str(gross),net=str(gross-cost),stress=str(gross-D("1.5")*cost),mean=str((gross-cost)/len(values)),
           positive_dates=sum(v>0 for v in days.values()),days={d:str(n) for d,n in days.items()})
    return report


if __name__=="__main__":
    import sys
    if "--write" in sys.argv:
        INPUT.write_bytes(gzip.compress(json.dumps(extract(),separators=(",",":")).encode(),mtime=0))
    buf=INPUT.read_bytes(); out=dict(input_sha256=sha256(buf).hexdigest(),groups=evaluate(json.loads(gzip.decompress(buf))))
    if "--write" in sys.argv:OUT.write_text(json.dumps(out,separators=(",",":"))+"\n",encoding="utf8")
    assert out==json.loads(OUT.read_bytes())
    for k,r in out["groups"].items():
        if k.endswith("/all"):print(k,r["clocks"],r["wins"],r["net"],r["mean"])
