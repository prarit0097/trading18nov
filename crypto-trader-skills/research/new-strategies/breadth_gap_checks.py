"""Recalculate the peer-gap screen, ten-minute endpoints and original planner refusal reasons."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

from alt_public_verify import near
import basket_replay as engine

ROOT=Path(__file__).resolve().parent
Q=dict(BTCUSD=D(".003"),ETHUSD=D(".03"),SOLUSD=D(3),XRPUSD=D(3))
SYMS=tuple(Q)
DIGEST="4fd26dfed7a93b50c28262fd4d110b615396c0745a4278143a39cc52683a8e99"


def data(filename):return json.loads(gzip.decompress((ROOT/filename).read_bytes()))


def classify(t,market):
    notional={};ret={}
    for s in SYMS:
        trail=[market[s].get(u) for u in (t-1200,t-900,t-600)]
        if None in trail:return "missing",None,None,None
        if min(v["volume"] for v in trail)<3:return "insufficient_volume",None,None,None
        old,end=[F(str(v["close"])) for v in trail[::2]]
        notional[s]=end*F(Q[s]);ret[s]=(end-old)/old
    tops=[s for s in SYMS if notional[s]==max(notional.values())]
    if len(tops)!=1:return "tied_largest",None,None,None
    leader=tops[0];others=sorted(ret[s] for s in SYMS if s!=leader)
    if others[0]*others[-1]<=0 or others[0]*ret[leader]>=0:return "no_disagreement",leader,None,None
    direction=1 if others[0]>0 else -1
    room=notional[leader]*abs(ret[leader]-others[1]);cost=sum(notional.values())*F(178,100000)
    return "signal" if room>cost else "below_cost",leader,direction,(room,cost)


def plan_reason(t,tape,meta,side):
    history={s:[tape[s].get(k) for k in range(t-7200,t,300)] for s in SYMS}
    inactive=[s for s,h in history.items() if h[-1] is None or h[-1]["volume"]<=0]
    missing=[s for s,h in history.items() if any(x is None for x in h)]
    if inactive or missing:return dict(reason="missing_prior_coverage",inactive=inactive,missing=missing)
    batches=[];original=engine.plan_batch
    def capture(*args,**kw):
        result=original(*args,**kw);batches.append(result);return result
    with patch.object(engine,"plan_batch",side_effect=capture):
        decision=engine.plan(history,side,t,meta,engine.CASH,D(0))
    assert decision is None and len(batches)==1
    b=batches[0]
    if b["status"]=="budget_blocked":
        minimum=b["minimum_margin_at_5x"]
        if minimum is not None:
            assert D(minimum)>D(b["margin_budget"])
            return dict(reason="combined_margin_at_5x",minimum=minimum,budget=b["margin_budget"])
        return dict(reason="daily_risk_budget",budget=b["daily_risk_budget"])
    if b["status"]=="insufficient_distinct_coins":return dict(reason=b["status"],rejected=b["rejected"])
    assert b["status"]=="planned"
    return dict(reason="side_specific_second_reserve")


def main():
    actual=data("breadth_gap_results.json.gz")
    assert sha256((ROOT/"breadth_gap_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==actual["protocol"]==DIGEST
    orig=json.loads((ROOT/"positioning_public_registration.json").read_bytes())["blocks"]
    native=data("round6-delta.json.gz");public=data("positioning_public_evidence.json.gz")
    assert sha256((ROOT/"round6-delta.json.gz").read_bytes()).hexdigest()==actual["demo_input"]
    assert sha256((ROOT/"positioning_public_evidence.json.gz").read_bytes()).hexdigest()==actual["production_input"]
    markets={block:{s:{} for s in SYMS} for block in orig}
    base=json.loads(engine.PRODUCTS.read_bytes())["products"]
    new={}
    for k,r in public.items():
        raw=r["raw"].encode();assert sha256(raw).hexdigest()==r["sha256"]
        values=json.loads(raw)["result"]
        if k.startswith("product_"):
            s=values["symbol"];new[s]=dict(base[s],tick_size=values["tick_size"])
            assert 3*D(values["contract_value"])==Q[s];continue
        b,s,a,z=k.split("_")
        for row in values:
            assert int(a)<=row["time"]<int(z) and row["time"] not in markets[b][s]
            markets[b][s][row["time"]]=row
    for b,w in orig.items():
        part=actual["blocks"][b];prod=markets[b];seen=Counter();signals={}
        for t in range(w["first"],w["end"],300):
            if t%3600 not in (300,1200,2100):continue
            flag,leader,sign,room=classify(t,prod)
            expected=part["decisions"][str(t)]
            assert flag==expected["state"] and leader==expected.get("largest") and sign==expected.get("direction")
            if room:
                near(room[0],expected["room"]);near(room[1],expected["cost"])
            seen[flag]+=1
            if flag=="signal":signals[t]=(leader,sign)
        assert sum(seen.values())==1080==len(part["decisions"]) and dict(seen)==part["counts"]
        print(b,dict(seen),"leaders",dict(Counter(s for s,_ in signals.values())),"sides",dict(Counter(v for _,v in signals.values())))
        for v in ("production","demo"):
            meta,tape=(new,prod) if v=="production" else (base,{s:{bar["time"]:bar for bar in bars} for s,bars in native[b].items()})
            run=part["venues"][v];economics=defaultdict(D);coverage=Counter();restrictions=[];gaps=[]
            expected={int(k):q for k,q in run["endpoints"].items()};assert set(expected)==set(signals)
            for t,(leader,sign) in signals.items():
                why=plan_reason(t,tape,meta,dict.fromkeys(SYMS,sign));restrictions.append((t,why))
                for mode in ("account","standalone"):
                    for model in ("candidate","all_long","reversed"):
                        saved=next(x for x in run[mode]["models"][model]["events"] if x["t"]==t)
                        reason=why if model=="candidate" else plan_reason(t,tape,meta,dict.fromkeys(SYMS,1 if model=="all_long" else -sign))
                        assert saved["status"]==("unavailable_production_history" if reason["reason"]=="missing_prior_coverage" else "planning_veto")
                holes=[];g=turn=D(0);direction=0
                for s in SYMS:
                    bars=[tape[s].get(u) for u in (t,t+600)]
                    holes.extend((s,u,o["volume"] if o else None) for u,o in zip(("entry","exit"),bars) if o is None or o["volume"]<3)
                    if any(bar is None or bar["volume"]<3 for bar in bars):continue
                    p,x=[D(str(bar["open"])) for bar in bars]
                    move=Q[s]*sign*(x-p)
                    if s==leader:direction=(move>0)-(move<0)
                    g+=move;turn+=Q[s]*(x+p)
                if holes:
                    assert expected[t] is None;gaps.append((t,holes));continue
                q=expected[t];fee=turn*D(".00059");drag=turn*D(".00030");net=g-fee-drag
                near(q["gross"],g);near(q["net"],net);near(q["costs"],fee+drag)
                assert q["leader_flat"]==(direction==0) and q["leader_in_predicted_direction"]==(direction>0)
                coverage["priced"]+=1;coverage["win"]+=int(net>0);coverage["correct"]+=int(direction>0);coverage["flat"]+=int(direction==0)
                for k,z in (("gross",g),("fees",fee),("drag",drag),("net",net),("stress",g-D("1.5")*(fee+drag))):economics[k]+=z
            print(v,dict(coverage),{k:str(val) for k,val in economics.items()},restrictions,gaps)
            for mode in ("account","standalone"):
                for model in run[mode]["models"].values():
                    assert model["metrics"]["trades"]==model["metrics"]["wins"]==0
    print("Verified frozen dates, all venue decisions, matched pricing and planner diagnostics.")


if __name__=="__main__":main()

