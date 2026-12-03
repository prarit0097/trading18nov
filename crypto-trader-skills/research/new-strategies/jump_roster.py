"""Four feasible products from five, retaining the original signal and direction controls."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import math

from basket_replay import CASH,DRAG,reserve
from crypto_skills.delta_plan import plan_batch
from jump_roster_capture import MARKET,PERIODS,PROTO,ROOT,SIGNALS,SYMS,freeze,j
from residual_minute import leg

OUT=ROOT/"jump_roster_results.json.gz"
ARMS={f"{univ}_{policy}":(univ,policy) for univ in ("five","four") for policy in ("candidate","reverse","long")}
KEYS=("time","open","high","low","close","volume")
FIELDS=("gross","fee","drag","net","stress")


def series(packed):
    result={}
    for s,rows in packed.items():
        result[s]={r[0]:dict(zip(KEYS,r)) for r in rows}
        assert len(result[s])==len(rows)
    return result


def preflight(t,tape,terms):
    markets=[];coverage={}
    for s in SYMS:
        p=terms[s];five=[tape["5m"][s].get(k) for k in range(t-7200,t,300)]
        last=tape["1m"][s].get(t-60)
        volume=None if last is None else last["volume"]
        rows=[v for v in five if v is not None]
        turn=sum((D(str(v["close"]))*D(v["volume"])*D(p["contract_value"]) for v in rows),D(0))
        why=[]
        if p["state"]!="live" or p["trading_status"]!="operational":why.append("metadata_inactive_at_capture")
        if len(rows)!=24:why.append("missing_five_minute_row")
        if len(rows)==24 and not turn:why.append("zero_turnover")
        if volume is None:why.append("missing_prior_minute")
        elif volume==0:why.append("zero_prior_volume")
        cov=dict(reasons=why,five_rows=len(rows),zero_five_rows=sum(v["volume"]==0 for v in rows),
                 prior_volume=volume,turnover_usd=str(turn) if len(rows)==24 else None)
        coverage[s]=cov
        if why:continue
        close=D(str(last["close"]))
        ticker=dict(product_id=p["id"],timestamp=t*10**6,turnover_usd=str(turn),quotes=dict(best_bid=close*(1-DRAG),best_ask=close*(1+DRAG)))
        markets.append((p,ticker,{}))
    return coverage,markets


def simulate(t,side,universe,policy,markets,tape,terms,cash,loss):
    universe=SYMS if universe=="five" else SYMS[:4]
    d={"candidate":side,"reverse":-side,"long":1}[policy]
    candidates=[(p,tick,dict(side=d)) for p,tick,_ in markets if p["symbol"] in universe]
    chosen=plan_batch(candidates,t,cash,loss,contracts=3)
    base=dict(planner=chosen["status"],ranked=chosen["eligible_symbols"],rejected=chosen["rejected"],
              margin_floor=chosen.get("minimum_margin_at_5x"))
    if chosen["status"]!="planned":return dict(base,status=chosen["status"])
    orders=chosen["entries"];roster=[o["symbol"] for o in orders]
    assert len(set(roster))==4
    sides=dict.fromkeys(roster,d)
    base.update(roster=roster,direction=d,leverages={o["symbol"]:o["leverage"] for o in orders})
    orders_by={o["symbol"]:o for o in orders}
    padded={s:max(D(str(tape["1m"][s][t-60]["close"])),D(orders_by[s]["limit"])) for s in roster}
    prior=reserve(orders,padded,sides,terms,cash,loss)
    if prior is None:return dict(base,status="signed_plan_veto")
    base["pre_reserve"]=prior
    ob={s:tape["1m"][s].get(t) for s in roster}
    bad={s:("missing_entry_minute" if r is None else "zero_entry_volume" if not r["volume"] else "less_than_three_entry_contracts")
         for s,r in ob.items() if r is None or r["volume"]<3}
    if bad:return dict(base,status="entry_insufficient",entry_problems=bad)
    check=reserve(orders,{s:D(str(r["open"])) for s,r in ob.items()},sides,terms,cash,loss)
    if check is None:return dict(base,status="opening_reserve_veto")
    legs={}
    for s in roster:
        trade=tape["1m"][s]
        r=leg(t,trade,tape["1m"]["MARK:"+s],d,terms[s],True)
        if r["status"]=="modeled" and trade[r["exit_evidence_clock"]]["volume"]<3:
            r=dict(status="less_than_three_exit_contracts",clock=r["exit_evidence_clock"])
        legs[s]=r
    base.update(opening_reserve=check,legs=legs)
    if any(r["status"]!="modeled" for r in legs.values()):return dict(base,status="unknown_exit")
    vals={k:math.fsum(v[k] for v in legs.values()) for k in ("gross","fee","drag","net")}
    vals["stress"]=vals["gross"]-1.5*(vals["fee"]+vals["drag"])
    return dict(base,status="settled",**vals)


def stats(rows):
    closed=[r for r in rows if r["status"]=="settled"]
    return dict(offers=len(rows),counts=Counter(r["status"] for r in rows),n=len(closed),wins=sum(r["net"]>0 for r in closed),
                **{k:math.fsum(r[k] for r in closed) if closed else None for k in FIELDS})


def replay(offers,tape,terms):
    events=[];accounts={k:dict(cash=CASH,peak=CASH,dd=D(0),used=defaultdict(D),active=True) for k in ARMS}
    for t,side in offers:
        cov,markets=preflight(t,tape,terms)
        fixed={};walk={};day=(t+19800)//86400
        for name,(univ,policy) in ARMS.items():
            fixed[name]=simulate(t,side,univ,policy,markets,tape,terms,CASH,D(0))
            acc=accounts[name];loss=acc["used"][day]
            if not acc["active"]:w=dict(status="suspended")
            elif acc["cash"]==CASH and not loss:w=fixed[name]
            else:w=simulate(t,side,univ,policy,markets,tape,terms,acc["cash"],loss)
            if w["status"]=="unknown_exit":acc["active"]=False
            if w["status"]=="settled":
                acc["cash"]+=D(str(w["net"]));acc["peak"]=max(acc["peak"],acc["cash"]);acc["dd"]=max(acc["dd"],acc["peak"]-acc["cash"])
                for r in w["legs"].values():acc["used"][(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
            walk[name]=w
        for prefix in ("five","four"):
            vals=[fixed[prefix+"_"+a].get("roster") for a in ("candidate","reverse","long")]
            assert vals[0]==vals[1]==vals[2]
        events.append(dict(t=t,side=side,coverage=cov,standalone=fixed,accounts=walk))
    solo={k:stats([r["standalone"][k] for r in events]) for k in ARMS}
    account={}
    for k,a in accounts.items():
        p=stats([r["accounts"][k] for r in events])
        account[k]=dict(p,terminal_net=float(a["cash"]-CASH) if a["active"] else None,
                        terminal_drawdown=float(a["dd"]) if a["active"] else None,known_drawdown=float(a["dd"]) if p["n"] else None)
    comparison={}
    for key in ARMS:
        common=[r for r in events if all(r["standalone"][a]["status"]=="settled" for a in ("five_candidate",key))]
        comparison[key]=dict(n=len(common),dates=len({r["t"]//86400 for r in common}),
                             candidate=stats([r["standalone"]["five_candidate"] for r in common]),
                             control=stats([r["standalone"][key] for r in common]))
    return dict(events=events,standalone=solo,accounts=account,matched=comparison)


def run():
    freeze();m=j.read(MARKET);signals=j.read(SIGNALS)
    assert m["protocol"]==signals["protocol"]==PROTO and m["signals_sha256"]==j.digest(SIGNALS.read_bytes())
    out=dict(protocol=PROTO,source_sha256=j.digest(SIGNALS.read_bytes()),market_sha256=j.digest(MARKET.read_bytes()),blocks={},orders=0,verified_actual_net=None)
    tapes={v:{freq:series(bars) for freq,bars in raw.items()} for v,raw in m["series"].items()}
    products={v:{s:{**p,**{k:{"symbol":p[k]} for k in ("underlying_asset","quoting_asset","settling_asset")}} for s,p in pp.items()} for v,pp in m["products"].items()}
    for label in PERIODS:
        states=signals["blocks"][label]["rows"]
        b=dict(clocks=len(states),counts=Counter(r["status"] for r in states),venues={});out["blocks"][label]=b
        calls=[(r["t"],r["side"]) for r in states if r["side"]]
        for venue in j.VENDORS:
            score=replay(calls,tapes[venue],products[venue]);b["venues"][venue]=score
            print(label,venue,score["standalone"]["five_candidate"],"fixed",score["standalone"]["four_candidate"]["n"],flush=True)
    out["qualifies"]=all(
        (p:=out["blocks"][block]["venues"][venue]["matched"])["five_candidate"]["n"]>=10
        and p["five_candidate"]["dates"]>=3 and p["five_candidate"]["candidate"]["net"]>0 and p["five_candidate"]["candidate"]["stress"]>0
        and all(p[control]["n"] and p[control]["candidate"]["net"]>p[control]["control"]["net"] for control in ("five_reverse","five_long"))
        for block in ("nov11_20","nov22_dec01") for venue in j.VENDORS)
    j.write(OUT,out)


if __name__=="__main__":run()

