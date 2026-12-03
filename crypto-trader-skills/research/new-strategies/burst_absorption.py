"""Scan the first jointly absorbed high-turnover BTC and ETH burst of each date."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D

from flow_learning import ROOT, CACHE, hashfile
from seasonal_room import save
from spot_futures_flow import archive, evaluate
from residual_forward import filehash

SPEC="7446f9c385b0887f7f9b8d17dbf68446f44fa075c0dd88e6e0d991c5adde28c6"
PREFIX="burst_absorption"
MONTHS=(3,7,11)
PAIRS=("BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT")


def start(month):
    return int(datetime(2026,month,1,tzinfo=timezone.utc).timestamp())


def trapped(bars):
    if any(v is None or v[2]<=0 for v in bars):
        return None
    reference=sum(v[2] for v in bars[:12])
    turn=sum(v[2] for v in bars[12:])
    buy=sum(v[3] for v in bars[12:])
    o,c,q,b=bars[-1]
    if 2*turn<reference:
        return 0
    if 100*buy>=55*turn and 2*b>q and c<o:
        return 1
    if 100*buy<=45*turn and 2*b<q and c>o:
        return -1
    return 0


def scan(month):
    markets,receipts={},[]
    for i,pair in enumerate(PAIRS):
        receipt,bars=archive("um",pair,month)
        receipts.append(receipt)
        if i<2:
            prior,history=archive("um",pair,month-1)
            receipts.append(prior)
            bars.update({t:v for t,v in history.items() if t>=start(month)-86400})
        markets[pair]=bars
    decisions,offers,labels=[],[],[]
    used=set()
    risk_unknown=set()
    counts=Counter()
    for t in range(start(month),start(month+1),300):
        if t%3600==0 or t//3600!=(t+600)//3600:
            continue
        counts["funding_clear"]+=1
        anchor=[]
        for pair in PAIRS[:2]:
            vals=[markets[pair].get(k) for k in range(t-4800,t-300,300)]
            anchor.append(trapped(vals))
        day=t//86400
        side=0
        if None in anchor:
            risk_unknown.add(day)
            counts["missing"]+=1
        elif anchor[0] and anchor[0]==anchor[1]:
            counts["joint_absorption"]+=1
            if day not in used and day not in risk_unknown:
                side=-anchor[0]
                offers.append((t,side))
                used.add(day)
        decisions.append([t,*anchor,side])
        if side:
            prices=[]
            for pair in PAIRS:
                x,y=markets[pair].get(t),markets[pair].get(t+600)
                if x and y and min(x[2],y[2])>0:
                    prices.append([str(x[0]),str(y[0])])
            labels.append(dict(t=t,side=side,prices=prices if len(prices)==4 else None))
    path=ROOT/f"{PREFIX}_signals_{month:02}.json.gz"
    save(path,dict(protocol=SPEC,receipts=receipts,decisions=decisions,offers=offers,labels=labels,counts=counts))
    print(month,dict(counts),"first signals",len(offers),flush=True)
    return offers,hashfile(path)


if __name__=="__main__":
    assert filehash(ROOT/f"{PREFIX}_protocol.md")==SPEC
    for m in MONTHS:
        offers,digest=scan(m)
        evaluate(m,offers,digest,prefix=PREFIX,protocol=SPEC,cache=CACHE.parent/"burst-absorption")
