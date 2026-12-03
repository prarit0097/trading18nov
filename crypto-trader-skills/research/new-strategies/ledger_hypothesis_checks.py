"""Independently verify chronology, portfolio direction gates, net and sample counts."""
from collections import Counter
from math import isclose
import gzip
import json

from ledger_hypothesis import BLOCKS,CASH,D,DRAG,FEE,OUT,PRODUCTS,REG,SYMBOLS,TAPE,utc,filehash,plan


def check():
    reg=json.loads(REG.read_bytes())
    report=json.loads(OUT.read_bytes())
    assert report["registration_sha256"]==filehash(REG) and report["capture_sha256"]==filehash(TAPE)
    book=reg["ledger"]["groups"]
    assert sum(v["verified_legs"] for v in book.values())==209 and sum(v["net_wins"] for v in book.values())==49
    assert all(isclose(x["gross"]-x["fee"]+x["funding"],x["net"],abs_tol=1e-7) for x in book.values())
    sides=reg["ledger"]["sides"]
    assert sides=={s:1 if book[s]["gross"]>0 else -1 for s in SYMBOLS}
    raw=json.loads(gzip.decompress(TAPE.read_bytes()))
    products=json.loads(PRODUCTS.read_bytes())["products"]
    size={s:3*float(products[s]["contract_value"]) for s in SYMBOLS}
    for label,a,b in BLOCKS:
        block=report["blocks"][label]
        data={k:{r["time"]:r for r in v} for k,v in raw[label].items()}
        expected=[]
        triggers=0
        actual={r["t"]:r for r in block["outcomes"]}
        assert block["counts"]["scheduled"]==(utc(b)-utc(a))//86400*72
        for t in range(utc(a),utc(b),300):
            if (t//60)%60 not in (5,20,35):
                continue
            hist={s:[data[s].get(ts) for ts in range(t-2100,t,300)] for s in SYMBOLS}
            if any(None in x for x in hist.values()) or any(x[-1]["volume"]<=0 for x in hist.values()):
                continue
            if any(u not in data["MARK:"+s] for s in SYMBOLS for u in range(t-2100,t,300)):
                continue
            series={s:data["MARK:"+s] for s in SYMBOLS}
            def edge(left,right,which,signs,mult):
                return sum(size[s]*(signs[s]*(series[s][right][which]-series[s][left][which])-
                    float(FEE+DRAG)*mult*(series[s][right][which]+series[s][left][which])) for s in SYMBOLS)
            past=[edge(left,left+600,"close",sides,1.5) for left in (t-2100,t-1500,t-900)]
            if past[-1]<=0 or sum(v>0 for v in past)<2:
                continue
            triggers+=1
            if not plan(hist,sides,t,products,CASH,D(0)) or any(t+600 not in x or t not in x for x in series.values()):
                continue
            expected.append(t)
            row=actual[t]
            assert all(isclose(x,y,abs_tol=1e-7) for x,y in zip(row["prior_stressed"],past))
            for name,signs in (("candidate",sides),("long",dict.fromkeys(SYMBOLS,1)),("reverse",{s:-v for s,v in sides.items()})):
                assert isclose(edge(t,t+600,"open",signs,1),row[name]["net"],abs_tol=1e-7)
                assert isclose(edge(t,t+600,"open",signs,1.5),row[name]["stress"],abs_tol=1e-7)
        assert sorted(actual)==expected and triggers==block["counts"].get("trigger",0)
        assert sum(v["n"] for v in block["by_utc_day"].values())==len(expected)
        assert block["by_direction"]["candidate"]["wins"]==sum(r["candidate"]["net"]>0 for r in actual.values())
        counts=Counter({k:sum(r[k]["net"] for r in actual.values()) for k in ("candidate","long","reverse")})
        assert all(isclose(v,block["by_direction"][k]["net"] or 0,abs_tol=1e-7) for k,v in counts.items())
        print(label,block["counts"]["scheduled"],triggers,len(expected),dict(counts))


if __name__=="__main__":
    check()
