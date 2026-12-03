"""Recalculate gate, five-minute settlement, costs and chronological terminal outcomes."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from alt_public_verify import mark_levels,near
from basket_replay import PRODUCTS
from positioning_vol import ROOT,RESULT,SYMS,SPEC


def data(p):return json.loads(gzip.decompress(p.read_bytes()))


def px(x):return D(str(x))


def leg_at(series,t,s,sign,q,tick):
    entry=px(series[t]["open"])
    sl,tp=mark_levels(entry,tick,sign)
    for u in (t,t+300):
        bar=series.get(u)
        if not bar:return None
        if not bar["volume"]:continue
        o,h,l=map(px,(bar["open"],bar["high"],bar["low"]))
        if sign*(o-sl)<=0:price,z,why=o,u,"gap_stop"
        elif sign*(o-tp)>=0:price,z,why=tp,u,"gap_target"
        elif (l<=sl if sign==1 else h>=sl):price,z,why=sl,u+300,"stop"
        elif (h>=tp if sign==1 else l<=tp):price,z,why=tp,u+300,"target"
        else:continue
        break
    else:
        z=t+600
        if not series.get(z) or series[z]["volume"]<=0:return None
        price=px(series[z]["open"]);why="deadline"
    g=q*(price-entry)*sign;turn=q*(price+entry)
    return dict(symbol=s,side=sign,quantity=q,entry_price=entry,exit_price=price,exit=z,reason=why,stop=sl,target=tp,gross=g,fee=turn*D(".00059"),drag=turn*D(".0003"))


def verify():
    reg=json.loads((ROOT/"positioning_public_registration.json").read_bytes())
    native=data(ROOT/"round6-delta.json.gz")
    prod={b:{s:{} for s in SYMS} for b in reg["blocks"]}
    products=json.loads(PRODUCTS.read_bytes())["products"]
    units={s:3*D(products[s]["contract_value"]) for s in SYMS}
    compressed=ROOT/"positioning_public_evidence.json.gz"
    for key,rc in data(compressed).items():
        if key.startswith("product_"):continue
        block,s,lo,hi=key.split("_");raw=rc["raw"].encode()
        assert sha256(raw).hexdigest()==rc["sha256"]
        rows=json.loads(raw)["result"]
        for r in rows:
            assert int(lo)<=r["time"]<int(hi) and r["time"] not in prod[block][s]
            prod[block][s][r["time"]]=r
    out=data(RESULT);assert out["protocol"]==SPEC
    count=Counter()
    for b,grid in reg["blocks"].items():
        result=out["blocks"][b];recomputed={}
        for e in grid["events"]:
            t=e["t"];gross=turn=D(0);known=True
            for s in SYMS:
                history=[prod[b][s].get(u) for u in range(t-3900,t,300)]
                if any(not bar or bar["volume"]<3 for bar in history):known=False;break
                p=[px(bar["open"]) for bar in history[::2]]
                gross+=units[s]*sum(abs(a-z) for a,z in zip(p,p[1:]))
                turn+=units[s]*(p[0]+p[-1]+2*sum(p[1:-1]))
            net=gross-turn*D(".00089")
            recomputed[t]=("selected" if net>0 else "rejected",net) if known else ("unknown_history",None)
        assert len(recomputed)==len(grid["events"])
        assert result["states"]==Counter(q[0] for q in recomputed.values())
        for r in result["all_gates"]:
            state,v=recomputed[r["t"]];assert r["state"]==state
            if v is None:assert r["trailing_six_net"] is None
            else:assert D(r["trailing_six_net"])==v
        count["classified"]+=len(recomputed)
        for v in ("production","demo"):
            series=prod[b] if v=="production" else {s:{r["time"]:r for r in raw} for s,raw in native[b].items()}
            fillmaps={}
            for label,m in result[v]["models"].items():
                roster=[e for e in grid["events"] if label=="original" or recomputed[e["t"]][0]=="selected"]
                assert [q["t"] for q in m["events"]]==[e["t"] for e in roster]
                cash=peak=D("136.80");dd=fees=drag=gross=D(0);daily=defaultdict(D)
                count["account_paths"]+=1
                have={};busy=0;suspended=False
                for q,e in zip(m["events"],roster):
                    t=q["t"];status=q["status"]
                    signs={s:(1 if label=="all_long" else -z if label=="reversed" else z) for s,z in e["sides"].items()}
                    assert q["sides"]==signs
                    if suspended or t<busy:
                        assert status=="busy_or_suspended";continue
                    assert status!="busy_or_suspended"
                    if status in ("unavailable_production_history","planning_veto","opening_budget_veto"):continue
                    if status=="entry_unobservable":
                        assert any(not series[s].get(t) or series[s][t]["volume"]<=0 for s in SYMS);continue
                    p=q["outcome"];actual={l["symbol"]:l for l in p.get("legs",p.get("observed_legs",[]))}
                    expected={s:leg_at(series[s],t,s,signs[s],units[s],D(products[s]["tick_size"])) for s in SYMS}
                    assert set(actual)=={s for s,l in expected.items() if l is not None}
                    count["leg_checks"]+=4
                    for s,l in actual.items():
                        for k,est in expected[s].items():
                            if isinstance(est,D):near(est,l[k])
                            else:assert est==l[k]
                    if len(actual)<4:
                        assert status=="exit_unobservable";suspended=True;continue
                    assert status=="settled";near(cash,p["cash_before"]);daily_loss=max(0,-daily[(t+19800)//86400])
                    near(daily_loss,p["daily_loss_before"]);budget=p["opening_reserve"]
                    assert px(budget["margin"])<=cash*D(".8") and px(budget["planned_loss"])+daily_loss<=30
                    delta=D(0)
                    for l in expected.values():
                        gross+=l["gross"];fees+=l["fee"];drag+=l["drag"];net=l["gross"]-l["fee"]-l["drag"]
                        delta+=net;daily[(l["exit"]+19800)//86400]+=net
                    busy=max(l["exit"] for l in expected.values())
                    assert busy==p["exit"]<=t+600
                    cash+=delta;have[t]=delta;near(cash,p["cash_after"]);peak=max(peak,cash);dd=max(dd,peak-cash)
                met=m["metrics"];assert (met["trades"],met["wins"])==(len(have),sum(x>0 for x in have.values()))
                near(met["closed_drawdown_usd"],dd);near(met["net_usd"],gross-fees-drag);near(met["stress_net_usd"],gross-D("1.5")*(fees+drag))
                if suspended:assert m["terminal_net"] is None and m["terminal_dd"] is None
                else:near(cash-D("136.8"),m["terminal_net"]);near(dd,m["terminal_dd"])
                fillmaps[label]=have
            for k,ref in result[v]["paired"].items():
                a=fillmaps["filtered"];z=fillmaps[k];times=set(a)&set(z)
                assert len(times)==ref["overlap"] and len(set(a)-times)==ref["filtered_only"] and len(set(z)-times)==ref["reference_only"]
                if times:near(sum(a[u] for u in times),ref["filtered_net"]);near(sum(z[u] for u in times),ref["reference_net"])
    print(dict(count))


if __name__=="__main__":verify()

