"""Reconstruct the gate, each priced or unpriced leg, portfolio balances and control intersections."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
import json
import unittest

from alt_public_verify import near
from positioning_vol_verify import leg_at
from trend_room import ROOT,RESULT,SYMS,classify,source,public


def gate(t,series,units):
    times=[t-sec for sec in (1800,1500,1200,900,600)]
    points={s:[series[s].get(z) for z in times] for s in SYMS}
    flat=[r for arr in points.values() for r in arr]
    if None in flat:return "missing_history",None,None
    if min(r["volume"] for r in flat)<3:return "insufficient_volume",None,None
    diffs={s:[D(str(points[s][j+2]["close"]))-D(str(points[s][j]["close"])) for j in (0,2)] for s in SYMS}
    if any(a*b<=0 for a,b in diffs.values()):return "flat_or_changed",None,None
    signs={s:1 if a>0 else -1 for s,(a,_) in diffs.items()}
    gain=[sum(units[s]*signs[s]*diffs[s][i] for s in SYMS) for i in (0,1)]
    charges=[sum(units[s]*(D(str(points[s][i]["close"]))+D(str(points[s][i+2]["close"]))) for s in SYMS)*D(".00089") for i in (0,2)]
    rooms=[g-c for g,c in zip(gain,charges)]
    label="first_below_cost" if rooms[0]<=0 else "second_below_cost" if rooms[1]<=0 else "signal"
    return label,signs,rooms


class TrendChecks(unittest.TestCase):
    def test_two_distinct_hurdles_and_embargo(self):
        t=180000
        u=dict.fromkeys(SYMS,D(1))
        for p,state in (([100,101,102],"signal"),([100,100.01,105],"first_below_cost"),
                         ([100,102,102.01],"second_below_cost"),([100,99,101],"flat_or_changed")):
            rows={s:{t-a:dict(close=price,volume=3) for a,price in zip((1800,1500,1200,900,600),(p[0],100,p[1],100,p[2]))} for s in SYMS}
            self.assertEqual(classify(t,rows,u)["state"],state)
            for s in SYMS:rows[s].update({t-300:dict(close=1000000,volume=1),t:dict(close=.01,volume=1)})
            self.assertEqual(classify(t,rows,u)["state"],state)
            rows["SOLUSD"][t-1500]["volume"]=2
            self.assertEqual(classify(t,rows,u)["state"],"insufficient_volume")

    def test_every_gate_portfolio_and_control(self):
        reg,prods,units,_,venues=source();public_meta,_=public.inputs(reg)
        expected=json.loads(gzip.decompress(RESULT.read_bytes()));counts=Counter()
        for label,b in expected["blocks"].items():
            block=reg["blocks"][label];base=venues["production"][label]
            signals={};times=[]
            for date in range(block["first"],block["end"],86400):
                for h in range(24):
                    for minute in (5,20,35):
                        times.append(date+3600*h+minute*60)
            assert [e["t"] for e in b["decisions"]]==times
            for e in b["decisions"]:
                t=e["t"]
                flag,side,room=gate(t,base,units)
                assert flag==e["state"]
                if room:
                    assert list(map(D,e["previous_net"]))==room and e["sides"]==side
                if flag=="signal":signals[t]=side
            counts["clocks"]+=len(times);counts["selected"]+=len(signals)
            for venue,results in b["venues"].items():
                tape=venues[venue][label]
                tick={s:D((public_meta if venue=="production" else prods)[s]["tick_size"]) for s in SYMS}
                for mode in ("account","standalone"):
                    section=results[mode];fillmaps={}
                    for label_,m in section["models"].items():
                        counts["portfolio_or_standalone_paths"]+=1
                        closed={};fees=drag=gross=D(0);cash=peak=D("136.8");dd=D(0);busy=0;suspended=False;daily=defaultdict(D)
                        assert list(signals)==[r["t"] for r in m["events"]]
                        for r in m["events"]:
                            t=r["t"];why=r["status"]
                            sides={s:1 if label_=="all_long" else -sd if label_=="reversed" else sd for s,sd in signals[t].items()}
                            assert sides==r["sides"]
                            if mode=="account" and (suspended or busy>t):assert why=="busy_or_suspended";continue
                            assert why!="busy_or_suspended"
                            prior={s:[tape[s].get(k) for k in range(t-7200,t,300)] for s in SYMS}
                            if any(None in bars or bars[-1]["volume"]<=0 for bars in prior.values()):
                                assert why=="unavailable_production_history";continue
                            if why=="planning_veto":continue
                            if any(not tape[s].get(t) or tape[s][t]["volume"]<=0 for s in SYMS):
                                assert why=="entry_unobservable";continue
                            if why=="opening_budget_veto":continue
                            q=r["outcome"];actual={l["symbol"]:l for l in q.get("legs",q.get("observed_legs",[]))}
                            expected_={s:leg_at(tape[s],t,s,sides[s],units[s],tick[s]) for s in SYMS}
                            assert set(actual)=={s for s,v in expected_.items() if v is not None}
                            counts["leg_outcomes"]+=4
                            for s,l in actual.items():
                                for k,value in expected_[s].items():
                                    if isinstance(value,D):near(value,l[k])
                                    else:assert l[k]==value
                            if len(actual)<4:
                                assert why=="exit_unobservable"
                                if mode=="account":suspended=True
                                continue
                            assert why=="settled";budget=q["opening_reserve"]
                            funds,used=(cash,max(-daily[(t+19800)//86400],D(0))) if mode=="account" else (D("136.8"),D(0))
                            assert D(str(budget["planned_loss"]))+used<=30 and D(str(budget["margin"]))<=funds*D(".8")
                            delta=D(0)
                            for l in expected_.values():
                                net=l["gross"]-l["fee"]-l["drag"];delta+=net
                                gross+=l["gross"];fees+=l["fee"];drag+=l["drag"]
                                if mode=="account":daily[(l["exit"]+19800)//86400]+=net
                            closed[t]=delta
                            if mode=="account":
                                near(q["cash_before"],cash);near(q["daily_loss_before"],used)
                                cash+=delta;peak=max(cash,peak);dd=max(dd,peak-cash);near(q["cash_after"],cash)
                                busy=max(l["exit"] for l in expected_.values());assert busy<=t+600 and busy==q["exit"]
                        metrics=m["metrics"];assert len(closed)==metrics["trades"] and metrics["wins"]==sum(v>0 for v in closed.values())
                        for k,val in (("net_usd",gross-fees-drag),("gross_usd",gross),("fees_usd",fees),("drag_usd",drag),("stress_net_usd",gross-D("1.5")*(fees+drag))):
                            if closed:near(metrics[k],val)
                        if mode=="account":
                            near(metrics["closed_drawdown_usd"],dd)
                            if suspended:assert m["terminal_net"] is None and m["terminal_dd"] is None
                            else:near(m["terminal_net"],cash-D("136.8"));near(m["terminal_dd"],dd)
                        fillmaps[label_]=closed
                    for arm,pair in section["paired"].items():
                        a,z=fillmaps["candidate"],fillmaps[arm];common=a.keys()&z.keys()
                        assert len(common)==pair["overlap"] and len(a.keys()-common)==pair["filtered_only"]
                        if common:near(sum(a[t] for t in common),pair["filtered_net"]);near(sum(z[t] for t in common),pair["reference_net"])
        print(dict(counts))


if __name__=="__main__":unittest.main()

