"""Independently enumerate hourly thresholds and factor signs from portable public data."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path

from option_census import ANCHORS,BARS,DVOL,GATES,OUTPUT,SYMBOLS,blocks


def verify():
    payload=json.loads(gzip.decompress(DVOL.read_bytes()),parse_float=D)
    native=json.loads(gzip.decompress(BARS.read_bytes()),parse_float=D)
    signals=json.loads(OUTPUT.read_bytes())
    census=json.loads(GATES.read_bytes())
    iv={}
    for label,currencies in payload.items():
        for coin,receipts in currencies.items():
            iv[label,coin]={}
            for r in receipts:
                assert sha256(r["raw"].encode()).hexdigest()==r["sha256"]
                for t,_,_,_,close in json.loads(r["raw"],parse_float=D)["result"]["data"]:
                    iv[label,coin][t//1000]=D(close)
    quotes={s:{} for s in SYMBOLS}
    for chunk in native:
        quotes[chunk["symbol"]].update({r[0]:r[1:] for r in chunk["rows"]})
    regimes=[]; result=[]; independent=[]
    for label,(a,b) in blocks().items():
        for h in range(a,b,3600):
            t=h+300
            legs=[iv[label,s] for s in ANCHORS]
            if any(h-3600 not in v or h-7200 not in v for v in legs):reason="missing_dvol"
            elif min(v[h-3600]-v[h-7200] for v in legs)<=0:reason="dvol_not_jointly_rising"
            # Square both sides, avoiding reuse of the implementation's square-root conversion.
            elif min((100*v[h-3600])**2 for v in legs)<=D("26.7")**2*(365*144):reason="implied_move_below_stress"
            else:
                reason="eligible_volatility"
                regimes.append(t)
                clocks=range(h-1560,h+240,60)
                assert all(all(k in quotes[s] for k in clocks) for s in SYMBOLS)
                moves={s:quotes[s][clocks[-1]][1]/quotes[s][clocks[0]][0]-1 for s in SYMBOLS}
                sign=(sum(moves.values())>0)-(sum(moves.values())<0)
                if sign and all(sign*moves[s]>0 for s in ("BTCUSD","ETHUSD")):
                    result.append((t,label,sign))
            independent.append((t,label,reason))
    assert independent==[(r["t"],r["month"],r["status"]) for r in census["complete_clock_statuses"]]
    assert regimes==[r["t"] for r in signals["regimes"]]
    assert result==[(r["t"],r["month"],r["side"]) for r in signals["events"]]
    print("Independent decimal replay:",len(independent),"clocks;",len(regimes),"volatility admissions;",
          len(result),"directed signals;",dict(Counter(s for _,_,s in result)))


if __name__=="__main__":verify()
