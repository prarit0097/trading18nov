"""Independent exact endpoint, economic, chronology and affordability arithmetic."""
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json

ROOT=Path(__file__).resolve().parent
UNITS={"BTCUSD":D(".003"),"ETHUSD":D(".03"),"SOLUSD":D(3),"XRPUSD":D(3)}


def main():
    report=json.loads((ROOT/"option_external_results.json").read_bytes())
    external=(ROOT/"option_external_evidence.json.gz").read_bytes()
    assert sha256(external).hexdigest()==report["evidence_sha256"]
    registry=(ROOT/"option_census_signals.json").read_bytes()
    assert sha256(registry).hexdigest()==report["registry_sha256"]
    signals={r["t"]:r for r in json.loads(registry)["events"]}
    input_products=(ROOT.parents[1]/"runs/trade1/candidate-input-products.json").read_bytes()
    assert sha256(input_products).hexdigest()==report["products_sha256"]
    products=json.loads(input_products)["products"]
    source=json.loads(gzip.decompress((ROOT/"option_census_binance.json.gz").read_bytes()))
    # Both source extracts must point to the same eight original, checksum-published ZIPs.
    packets=json.loads(gzip.decompress(external))
    hashes={p["sha256"] for p in packets}
    assert len(hashes)==8 and all(h in json.dumps(source) for h in hashes)
    tape={}
    for p in packets:
        assert p["sha256"]==p["published_checksum"].split()[0]
        for t,row in p["rows"].items():
            t=int(t); assert int(row[0])==t*1000 and int(row[6])==t*1000+59999
            assert (p["symbol"],t) not in tape
            tape[p["symbol"],t]=row
    assert len(tape)==120 and {r["t"] for r in report["events"]}==set(signals)
    metrics={k:Counter() for k in ("candidate","reverse","long")}
    for r in report["events"]:
        t=r["t"];e=signals[t]
        assert e["external_end_exclusive"]==t-60 and e["side"]==r["side"]
        for name,sign in {"candidate":e["side"],"reverse":-e["side"],"long":1}.items():
            out=r["models"][name]; gross=fees=drag=margin=risk=D(0);hits=0
            for s,q in UNITS.items():
                assert D(products[s]["contract_value"])*3==q
                a,b=[D(tape[s,k][1]) for k in (t,t+600)]
                assert D(tape[s,t-60][5])>0
                pnl=sign*(b*q-a*q); hits+=int(pnl>0)
                assert pnl==D(out["legs"][s]["gross"])
                gross+=pnl
                fees+=(q*a*D(".00059")+q*b*D(".00059"))
                drag+=(q*a*D(".0003")+q*b*D(".0003"))
                tick=D(products[s]["tick_size"])
                stop=(a*(1-D(".01")*sign)/tick).to_integral_value(rounding=ROUND_CEILING if sign<0 else ROUND_FLOOR)*tick
                target=(a*(1+D(".02")*sign)/tick).to_integral_value(rounding=ROUND_CEILING if sign>0 else ROUND_FLOOR)*tick
                buffer_turnover=(a+max(stop,target))*q
                buffer=buffer_turnover*max(D(".001"),D(products[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
                leg=abs(stop-a)*q+buffer+buffer_turnover*D(".0003")+D(".5")
                lev=out["affordability"]["leverage"][s]
                assert 0<lev<=5 and leg<=10
                margin+=a*q/lev+buffer; risk+=leg
            assert margin<=D("136.8")*D(".8") and risk<=30
            assert isclose(float(margin),out["affordability"]["hypothetical_margin"],abs_tol=1e-7)
            assert isclose(float(risk),out["affordability"]["hypothetical_combined_risk"],abs_tol=1e-7)
            for key,val in (("gross",gross),("fee",fees),("drag",drag),("net",gross-fees-drag),("stress",gross-D("1.5")*(fees+drag))):
                assert D(out[key])==val
                metrics[name][key]+=val
                metrics[name][key+"_positive"]+=int(val>0)
            assert out["direction"].get("hit",0)==hits
            metrics[name]["hits"]+=hits
    for name,stats in metrics.items():
        a=report["summary"][name]["all"]
        assert a==report["summary"][name]["eligible"] and a["n"]==10
        assert stats["hits"]==a["coin_direction_counts"]["hit"]
        assert all(stats[k]==D(x) for k,x in a["amounts"].items())
        assert all(stats[k+"_positive"]==v for k,v in a["basket_positive"].items())
    print("Verified 120 original minute rows, 8 monthly archive checksums, 30 outcomes and 120 independent leg-level affordability checks.")


if __name__=="__main__": main()
