"""Independent price, forecast, timing and paired fee arithmetic checks."""
import argparse
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from math import isclose, log
from pathlib import Path

P=Path(__file__).resolve().parent
SYMS=["BTCUSD","ETHUSD","SOLUSD","XRPUSD"]
Q=[.003,.03,3.,3.]


def near(a,b):
    assert isclose(a,b,rel_tol=1e-8,abs_tol=2e-10),(a,b)


def beta(xs,ys):
    n=len(xs)
    denominator=n*sum(x*x for x in xs)-sum(xs)**2
    return (n*sum(x*y for x,y in zip(xs,ys))-sum(xs)*sum(ys))/denominator


def source_audit(pack, label):
    tape={}
    index=json.loads((P/"crosslead_v2_manifest.json").read_bytes())
    for chunk in index[label]:
        buf=(Path("F:/Trade-research-scratch/crosslead_v2")/chunk["file"]).read_bytes()
        assert sha256(buf).hexdigest()==chunk["sha256"]
        for s,rows in json.loads(gzip.decompress(buf)).items():
            dest=tape.setdefault(s,{})
            for r in rows:
                assert r[0] not in dest
                dest[r[0]]=r
    for k,reduction in pack["groups"].items():
        expected=[]
        for s in SYMS:
            stamps=range(int(k),int(k)+300,60)
            er=[tape["BIN:"+s].get(z) for z in stamps]
            nr=[tape["MARK:"+s].get(z) for z in stamps]
            if any(r is None or min(r[1],r[2],r[3])<=0 for r in er) or any(r is None or min(r[1],r[4])<=0 for r in nr):
                expected=None
                break
            expected.append([er[0][1],er[-1][2],nr[0][1],nr[-1][4]])
        assert reduction==expected
    for s,rows in pack["prices"].items():
        assert all(tape[s][r[0]]==r for r in rows)


def verify(raw_sources):
    summary=json.loads((P/"lead_asymmetry_summary.json").read_bytes())
    load=lambda name:json.loads(gzip.decompress((P/name).read_bytes()))
    for name,key in [("lead_asymmetry_results.json.gz","results"),("lead_asymmetry_inputs.json.gz","source")]:
        assert sha256((P/name).read_bytes()).hexdigest()==summary[key]
    packs=load("lead_asymmetry_inputs.json.gz")
    assert all(float(packs["products"][s]["contract_value"])*3==n for s,n in zip(SYMS,Q))
    results=load("lead_asymmetry_results.json.gz")
    for label,start in (("nov11_20",(2026,11,11)),("nov22_dec01",(2026,11,22))):
        pack=packs["blocks"][label]
        if raw_sources: source_audit(pack,label)
        start=int(datetime(*start,tzinfo=timezone.utc).timestamp())
        times=[start+86400*d+3600*h+60*m for d in range(10) for h in range(24) for m in (5,20,35)]
        rows=results[label]
        assert [r["t"] for r in rows]==times
        prices={s:{r[0]:r for r in values} for s,values in pack["prices"].items()}
        agg=Counter()
        for t,r in zip(times,rows):
            starts=[t-360-300*k for k in range(24,-1,-1)]
            assert starts[-1]+300==t-60
            obs=[pack["groups"][str(k)] for k in starts]
            if None in obs:
                assert r["status"]=="missing_history"
                continue
            weights=[x[3]*q for x,q in zip(obs[-1],Q)]
            forecasts=[]
            for i,s in enumerate(SYMS):
                external=[log(v[i][1]/v[i][0]) for v in obs];native=[log(v[i][3]/v[i][2]) for v in obs]
                dx=external[-1]-sum(external[:-1])/24
                forecasts.append(dx*(beta(external[:-2],native[1:-1])-beta(external[1:-1],native[:-2])))
                near(forecasts[-1],r["pred"][s])
            expected_bp=sum(abs(f)*w for f,w in zip(forecasts,weights))/sum(weights)*10000
            near(expected_bp,r["bp"])
            assert r["status"]==("signal" if expected_bp>17.8 else "below_cost")
            for arm in ("candidate","long","mirror"):
                signs=[(1 if f>0 else -1)*(-1 if arm=="mirror" else 1) if arm!="long" else 1 for f in forecasts]
                px=[(prices["MARK:"+s][t][1],prices["MARK:"+s][t+600][1]) for s in SYMS]
                turnover=sum((a+b)*q for (a,b),q in zip(px,Q))
                gross=sum(d*q*(b-a) for (a,b),q,d in zip(px,Q,signs))
                net=gross-turnover*.00089
                near(gross,r["marks"][arm]["gross"]);near(net,r["marks"][arm]["net"])
                near(gross-turnover*.001335,r["marks"][arm]["stress"])
                if arm=="candidate":agg["wins"]+=int(net>0)
                if "account" in r and r["account"]["status"]=="settled":
                    basket=r["account"]["models"][arm]
                    for s,q,side in zip(SYMS,Q,signs):
                        m=basket["legs"][s]
                        assert prices[s][t][5]>=3 and prices[s][m["exit_evidence_clock"]][5]>=3
                        assert prices[s][t][1]==m["entry"]
                        if m["reason"]!="target":
                            assert prices[s][m["exit_evidence_clock"]][1]==m["exit"]
                        gross=side*q*(m["exit"]-m["entry"])
                        near(gross,m["gross"])
                        near(gross-q*(m["exit"]+m["entry"])*.00089,m["net"])
                    near(sum(l["net"] for l in basket["legs"].values()),basket["net"])
            if "account" in r and r["account"]["status"]=="inactive_prior":
                assert any(t-60 not in prices[s] or prices[s][t-60][5]==0 for s in SYMS)
        assert agg["wins"]==summary["blocks"][label]["all_sign_marks"]["candidate"]["wins"]
    print("Verified both schedules, 1,440 classifications, all paired mark returns and all admitted economic outcomes",
          "against raw public receipts" if raw_sources else "against portable price reductions")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--raw",action="store_true")
    verify(parser.parse_args().raw)
