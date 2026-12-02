"""Frozen four-coin positioning rules. Every input is already lagged."""
from math import isfinite, log
from statistics import median

SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
UNITS = dict(BTCUSD=.003, ETHUSD=.03, SOLUSD=3, XRPUSD=3)
NAMES = ("position_build", "large_trader_divergence", "deleveraging_reversal")


def sign(value):
    return (value > 0) - (value < 0)


def propose(inputs, closes):
    result = dict.fromkeys(NAMES)
    if set(inputs) != set(SYMBOLS) or set(closes) != set(SYMBOLS):
        return result
    price, interest, flow, top, crowd = {}, {}, {}, {}, {}
    activity = notional = 0.
    for s in SYMBOLS:
        rows = inputs[s]
        if len(rows) != 7 or any(b["time"]-a["time"]!=300 for a,b in zip(rows,rows[1:])):
            return result
        if any(rows[i]["time"]!=inputs[SYMBOLS[0]][i]["time"] for i in range(7)):
            return result
        if not (isfinite(closes[s]) and closes[s] > 0):
            return result
        for r in rows:
            if (not all(isfinite(r[k]) and r[k]>0 for k in ("close","oi","top","crowd"))
                    or not 0<=r["buy"]<=r["volume"] or not isfinite(r["volume"])):
                return result
        volumes=sum(r["volume"] for r in rows[1:])
        if volumes<=0:
            return result
        price[s],interest[s],top[s],crowd[s]=(
            log(rows[-1][k]/rows[0][k]) for k in ("close","oi","top","crowd"))
        flow[s]=sum(2*r["buy"]-r["volume"] for r in rows[1:])/volumes
        weight=closes[s]*UNITS[s]
        notional+=weight
        activity+=weight*median(abs(log(rows[j+2]["close"]/rows[j]["close"])) for j in (0,2,4))
    if activity<=.00267*notional:
        return result
    agreement=sum(price[s]*flow[s]>0 for s in SYMBOLS)
    if agreement>=3 and sum(v>0 for v in interest.values())>=3 and all(price.values()):
        result[NAMES[0]]={s:sign(price[s]) for s in SYMBOLS}
    diffs={s:top[s]-crowd[s] for s in SYMBOLS}
    if all(abs(v)>=.001 for v in diffs.values()) and sum(top[s]*crowd[s]<0 for s in SYMBOLS)>=2:
        result[NAMES[1]]={s:sign(diffs[s]) for s in SYMBOLS}
    if agreement>=3 and sum(v<0 for v in interest.values())>=3 and all(abs(v)>=.05 for v in flow.values()):
        result[NAMES[2]]={s:-sign(flow[s]) for s in SYMBOLS}
    return result


def checks():
    groups={s:[dict(time=j*300,close=100*1.005**j,oi=100+j,top=1+j*.01,
                    crowd=1-j*.01,buy=60.,volume=100.) for j in range(7)] for s in SYMBOLS}
    prices=dict.fromkeys(SYMBOLS,100.)
    a=propose(groups,prices)
    assert a[NAMES[0]]==a[NAMES[1]]==dict.fromkeys(SYMBOLS,1) and a[NAMES[2]] is None
    for bars in groups.values():
        for j,bar in enumerate(bars):
            bar["oi"]=100-j
    assert propose(groups,prices)[NAMES[2]]==dict.fromkeys(SYMBOLS,-1)
    groups[SYMBOLS[-1]][4]["time"]+=1
    assert not any(propose(groups,prices).values())


if __name__=="__main__":
    checks()
