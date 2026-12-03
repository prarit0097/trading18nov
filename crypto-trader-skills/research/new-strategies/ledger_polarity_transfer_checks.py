"""Independently enumerate all post-ledger ranking clocks and price each eligible side."""
from collections import Counter
from decimal import Decimal as D
from itertools import combinations
from math import isclose
import gzip
import json
from alt_public_verify import expected_leg
from ledger_polarity_transfer import ROOT,OUT,read,SYMBOLS,utc


def check():
    five,one,terms,_=read()
    bars={s:{t:[r[k] for k in ("time","open","high","low","close","volume")] for t,r in rr.items()} for s,rr in one.items() if not s.startswith("BIN:")}
    doc=json.loads(gzip.decompress(OUT.read_bytes()))
    verified=Counter()
    for begin,block in doc["blocks"].items():
        seen={r["t"]:r for r in block["events"]}
        for hour in range(120):
            for minute in [5,20,35]:
                t=utc(begin)+3600*hour+60*minute
                verified["grid"]+=1
                prices={}
                for s in SYMBOLS:
                    ix=t-300
                    if ix not in five[s] or five[s][ix]["volume"]<=0:break
                    hist=[five[s].get(ix-j*300) for j in range(1,21)]
                    if any(b is None for b in hist):break
                    prices[s]=(D(str(five[s][ix]["close"])),max(D(str(b["high"])) for b in hist))
                if len(prices)!=4:
                    assert t not in seen
                    continue
                if any(a[0]*b[1]==b[0]*a[1] for a,b in combinations(prices.values(),2)):
                    counts={s:sum(a[0]*b[1]>b[0]*a[1] for b in prices.values()) for s,a in prices.items()}
                    if len([s for s in counts if counts[s]==min(counts.values())])!=1 or len([s for s in counts if counts[s]==max(counts.values())])!=1:
                        assert t not in seen
                        continue
                order=sorted(prices,key=lambda s:sum(prices[s][0]*b[1]>b[0]*prices[s][1] for b in prices.values()))
                rec=seen.pop(t)
                assert rec["short"]==dict(weak=order[0],strong=order[-1],long=None)
                for arm,short in rec["short"].items():
                    obs=rec["fixed"][arm]
                    gross=cost=D(0)
                    for s in SYMBOLS:
                        a,b=[D(str(bars["MARK:"+s][k][1])) for k in (t,t+600)]
                        q=3*D(terms[s]["contract_value"]);sd=-1 if s==short else 1
                        gross+=q*(b-a)*sd;cost+=q*(a+b)*D(".00089")
                    assert isclose(float(gross-cost),rec["marks"][arm]["net"],abs_tol=1.e-8)
                    verified["directional_marks"]+=1
                    if any(bars[s].get(t-60,[0]*6)[5]<=0 for s in SYMBOLS):
                        assert obs["status"]=="inactive_prior"
                        continue
                    if any(bars[s].get(t,[0]*6)[5]<3 for s in SYMBOLS):
                        assert obs["status"]=="entry_insufficient"
                        continue
                    legs=[expected_leg(t,bars,terms,s,-1 if s==short else 1) for s in SYMBOLS]
                    verified["protective_legs"]+=4
                    if None in legs:
                        assert obs["status"]=="unknown_exit"
                        continue
                    assert obs["status"]=="settled"
                    result={k:sum(z[k] for z in legs) for k in ("gross","fee","drag")}
                    result.update(net=result["gross"]-result["fee"]-result["drag"],
                       stress=result["gross"]-D("1.5")*(result["fee"]+result["drag"]))
                    assert all(isclose(float(x),obs[k],abs_tol=1.e-8) for k,x in result.items())
        assert not seen
        matched=[r["fixed"] for r in block["events"] if all(v["status"]=="settled" for v in r["fixed"].values())]
        for arm in ("weak","strong","long"):
            q=block["summary"]["paired_fixed"][arm]
            assert q["n"]==len(matched) and q["wins"]==sum(r[arm]["net"]>0 for r in matched)
            assert isclose(sum(r[arm]["net"] for r in matched),q["net"],abs_tol=1.e-8)
        chain=[r["walk"]["status"] for r in block["events"]]
        k=chain.index("unknown_exit")
        assert set(chain[k+1:])=={"suspended"} and "settled" not in chain[:k]
        assert block["summary"]["walk"]["terminal_net"] is None
    print(dict(verified))


if __name__=="__main__":check()

