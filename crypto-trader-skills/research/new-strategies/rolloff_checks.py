"""Derive predictions by replaying the source SMA condition on hypothetical next closes."""
from collections import Counter,defaultdict
from fractions import Fraction
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip,json

from btc_print_check_replay import leg
from holdout_calendar import utc_date

ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def direct(history,close):
    last=history[-1];previous=sum(history[-14:])/14
    next_short=(sum(history[-13:])+close)/14
    next_long=(sum(history[-49:])+close)/50
    if last<=previous and close>next_short>next_long:return 1
    if last>=previous and close<next_short<next_long:return -1
    return 0


def verify():
    q=read(ROOT/"rolloff_results.json.gz");assert q["orders"]==0
    assert q["protocol"]==sha256((ROOT/"rolloff_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    text=Path("F:/Trade-research-scratch/openlot-audit/2078.md")
    if text.exists():
        assert sha256(text.read_bytes()).hexdigest()==q["source_sha256"]
        for condition in ("ma1 > ma2 and crossover(close, ma1)","ma1 < ma2 and crossunder(close, ma1)"):
            assert condition in text.read_text(encoding="utf8")
    meta=read(ROOT/"openlot_802_market.json.gz")["products"];out={}
    for label,o in q["blocks"].items():
        epoch=utc_date("2026-07-11" if label=="july" else "2026-11-22")
        tapes=defaultdict(lambda:defaultdict(dict))
        for n,h in o["dependencies"].items():
            p=ROOT/n;assert sha256(p.read_bytes()).hexdigest()==h
            v="demo" if "_demo_" in n else "production"
            for packet in read(p):
                for row in packet["rows"]:tapes[v][packet["symbol"]][row[0]]=row
        mins=tapes["demo"]["BTCUSD"];closes={}
        for b in range(epoch,epoch+864000,900):
            if not all(t in mins for t in range(b,b+900,60)):continue
            active=[mins[t] for t in range(b,b+900,60) if mins[t][5]>0]
            if active:closes[b+900]=Fraction(str(active[-1][4]))
        truth={};counts=Counter();actuals=Counter();validations=0
        windows={d["t"]:d for d in o["triggers"]}
        for t in range(epoch+86400,epoch+864000,300):
            if (t//60)%60 not in (5,20,35):continue
            k=t-300;hist=[closes.get(i) for i in range(k-49*900,k+1,900)]
            if any(x is None for x in hist):
                counts["missing_50_source_bars"]+=1;continue
            p=hist[-1];pred=direct(hist,p);real=direct(hist,closes[t+600]) if t+600 in closes else None
            actuals[str(real) if real is not None else "unknown"]+=1
            if not pred:
                counts["no_projected_cross"]+=1;assert t not in windows;continue
            event=windows[t];assert event["side"]==pred and event["actual"]==real
            probe=p*(1-pred*Fraction(267,100000))
            robust=direct(hist,probe)==pred
            assert event["robust"]==robust
            # On either side of the recorded threshold the original predicate must flip.
            margin=Fraction(str(event["buffer_bps"]))/10000
            epsilon=Fraction(1,10**12)
            assert direct(hist,p*(1-pred*(margin-epsilon)))==pred
            assert direct(hist,p*(1-pred*(margin+epsilon)))!=pred
            counts["robust_cross" if robust else "cross_below_buffer"]+=1
            truth[t]=pred
        assert actuals==o["actuals"] and counts==o["counts"]
        for group in o["models"].values():
            for venue,models in group.items():
                for mode,m in models.items():
                    totals=Counter();n=0
                    for t,state,net,_,_ in m["outcomes"]:
                        if state!="modeled":continue
                        sign=1 if mode=="all_long" else truth[t]*(-1 if mode=="reversed" else 1)
                        all_legs=[]
                        for s in ("BTCUSD","ETHUSD","SOLUSD","XRPUSD"):
                            result,values=leg(tapes[venue],meta[venue][s],s,t,sign)
                            assert result=="modeled";all_legs.append(values)
                        for key in ("gross","fee","drag","net"):totals[key]+=sum(r[key] for r in all_legs)
                        assert isclose(net,sum(r["net"] for r in all_legs),abs_tol=1e-9)
                        n+=1;validations+=len(all_legs)
                    assert n==m["standalone"]["closed"]
                    if n:
                        for key,total in totals.items():
                            assert isclose(total,m["standalone"]["totals"][key],abs_tol=1e-9)
        out[label]={"source_clocks":sum(counts.values()),"predictions":len(truth),"signed_leg_checks":validations}
    return out


if __name__=="__main__":print(verify())
