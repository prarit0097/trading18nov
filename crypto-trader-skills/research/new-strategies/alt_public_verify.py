"""Independent receipt, price, timing, cost, eligibility and drawdown reconstruction."""
from collections import Counter,defaultdict
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from itertools import product
from math import isclose
import gzip
import json

from alt_public_capture import COINS, PACK, ROOT, digest, freeze


def near(x,y):
    assert isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-8),(x,y)


def d(value):
    return D(str(value))


def rounded(x,tick,up):
    return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick


def mark_levels(entry,tick,side):
    return (rounded(entry*(1-d(".01")*side),tick,side<0),
            rounded(entry*(1+d(".02")*side),tick,side>0))


def expected_leg(t,series,meta,s,side):
    o=series[s][t]
    assert o[5]>=3
    p=d(o[1]);stop,target=mark_levels(p,d(meta[s]["tick_size"]),side)
    end=t+600;reason="deadline"
    for minute in range(t,t+600,60):
        row=series["MARK:"+s].get(minute)
        if not row:return None
        start,hi,low=map(d,row[1:4])
        sl=low<=stop if side>0 else hi>=stop
        tp=hi>=target if side>0 else low<=target
        if sl or tp:
            reason="stop" if side*(start-stop)<=0 else "target" if side*(start-target)>=0 else "stop" if sl else "target"
            end=minute+60
            break
    row=series[s].get(end)
    if not row or row[5]<3:return None
    x=d(row[1])
    if reason=="target":x=min(target,x) if side>0 else max(target,x)
    units=3*d(meta[s]["contract_value"])
    gross=units*side*(x-p);turn=units*(x+p)
    return dict(reason=reason,end=end,gross=gross,fee=turn*d(".00059"),drag=turn*d(".0003"))


def reserve_check(allowed,t,side,series,products,cash,dayloss):
    risk=sumfees=D(0);exposure=[]
    for s in COINS:
        entry=d(series[s][t][1]);size=3*d(products[s]["contract_value"])
        stop,target=mark_levels(entry,d(products[s]["tick_size"]),side)
        turn=(entry+max(stop,target))*size
        fee=turn*max(d(".001"),d(products[s]["taker_commission_rate"])*d("1.18")+d(".0001"))
        leg_risk=abs(stop-entry)*size+fee+turn*d(".0003")+d(".50")
        assert leg_risk<=10
        risk+=leg_risk;sumfees+=fee;exposure.append(entry*size)
    near(risk,allowed["planned_loss"])
    assert risk+dayloss<=30 and d(allowed["margin"])<=cash*d(".8")
    assert any(abs(sum(v/n for v,n in zip(exposure,lev))+sumfees-d(allowed["margin"]))<d("1e-8")
               for lev in product((1,2,5),repeat=4))


def run():
    demo=freeze();buf=PACK.read_bytes();source=json.loads(gzip.decompress(buf))
    result=json.loads((ROOT/"alt_public_results.json").read_bytes());assert result["market_sha256"]==digest(buf)
    meta=source["products"];evidence=Counter()
    assert all(not m for m in source["mismatches"].values()) and [3*d(meta[s]["contract_value"]) for s in COINS]==[d(".03"),3,3,300]
    for name,score in result["blocks"].items():
        series=defaultdict(dict)
        for raw in source["series"][name]:
            assert raw["url"].startswith("https://api.india.delta.exchange/v2/history/candles?") and len(raw["response_sha256"])==64
            for x in raw["rows"]:
                if x[0] in series[raw["symbol"]]:assert x==series[raw["symbol"]][x[0]]
                series[raw["symbol"]][x[0]]=x
        assert [(e["t"],e["side"]) for e in score["events"]]==[(x["t"],x["catch_up"]["side"]) for x in demo[name]["events"]]
        cash=peak=d("136.80");dd=D(0);loss=defaultdict(D);suspended=False
        for e in score["events"]:
            t,side=e["t"],e["side"];day=(t+19800)//86400
            assert t//3600==(t+600)//3600 and t%3600 in (300,1200,2100)
            for action,sign in (("candidate",side),("long",1),("mirror",-side)):
                estimate=D(0)
                for s in COINS:
                    begin=series["MARK:"+s].get(t);end=series["MARK:"+s].get(t+600)
                    if not begin or not end:estimate=None;break
                    units=3*d(meta[s]["contract_value"]);p,x=d(begin[1]),d(end[1])
                    estimate+=units*(sign*(x-p)-d(".00089")*(p+x))
                if estimate is None:assert e["marks"][action] is None
                else:near(estimate,e["marks"][action])
            for mode in ("standalone","account"):
                state=e[mode]
                if mode=="account" and suspended:assert state["status"]=="suspended";continue
                if any(series[s].get(t-60,[0]*6)[5]<=0 for s in COINS):
                    assert state["status"]=="inactive_planning_minute";continue
                if any(series[s].get(t,[0]*6)[5]<3 for s in COINS):
                    assert state["status"]=="insufficient_entry_minute";continue
                reserve_check(state["reserve"],t,side,series,meta,cash if mode=="account" else d("136.80"),loss[day] if mode=="account" else 0)
                for action,sign in (("candidate",side),("long",1),("mirror",-side)):
                    model=state["models"][action];g=f=x=D(0);priced=True;leg_losses=defaultdict(D)
                    for s in COINS:
                        test=expected_leg(t,series,meta,s,sign);actual=model["legs"][s]
                        evidence["leg_decisions"]+=1
                        if test is None:
                            assert actual["status"]!="modeled";priced=False;continue
                        assert actual["reason"]==test["reason"] and actual["exit_evidence_clock"]==test["end"]
                        for key in ("gross","fee","drag"):near(test[key],actual[key])
                        g+=test["gross"];f+=test["fee"];x+=test["drag"]
                        leg_losses[(test["end"]+19800)//86400]+=max(D(0),test["fee"]+test["drag"]-test["gross"])
                    if priced:
                        near(g-f-x,model["net"]);near(g-d("1.5")*(f+x),model["stress"])
                    else:assert model["net"] is None
                    if action=="candidate":
                        assert state["status"]==("modeled" if priced else "unresolved_exit")
                        if mode=="account":
                            if not priced:suspended=True
                            else:
                                cash+=g-f-x;peak=max(cash,peak);dd=max(dd,peak-cash)
                                for k,v in leg_losses.items():loss[k]+=v
            evidence["clocks"]+=1
        near(dd,score["account"]["observed_close_drawdown"])
        if suspended:assert score["account"]["terminal_net"] is None and score["account"]["terminal_drawdown"] is None
        else:near(cash-d("136.80"),score["account"]["terminal_net"])
        for mode in ("standalone","account"):
            rows=[e[mode]["models"] for e in score["events"] if e[mode]["status"]=="modeled"]
            assert len(rows)==score[mode]["modeled"] and sum(q["candidate"]["net"]>0 for q in rows)==score[mode]["wins"]
            for k,v in score[mode]["totals"].items():near(sum(q["candidate"][k] for q in rows),v)
            for k,paired in score[mode]["paired"].items():
                pairs=[q for q in rows if q[k]["net"] is not None]
                assert len(pairs)==paired["n"];near(sum(q[k]["net"] for q in pairs),paired["control"])
                near(sum(q["candidate"]["net"] for q in pairs),paired["candidate"])
    print(evidence)


if __name__=="__main__":
    run()
