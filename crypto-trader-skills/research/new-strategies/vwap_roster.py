"""Score a causally fixed-risk roster before the BTC traded-value crossing is observed."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from itertools import combinations
from statistics import variance

from basket_replay import CASH,DRAG,reserve
from crypto_skills.delta_plan import plan_batch
from jump_roster import series,simulate,stats
import jump_recovery as j
from vwap_roster_capture import BLOCKS,ROOT,SPEC,SYMS,digest,direction,freeze,grid

PRODUCTS=ROOT/"jump_roster_delta.json.gz"
ARMS=("minimum","fixed","maximum","reverse","long")


def products():
    pack=j.read(PRODUCTS)["products"]
    return {venue:{s:{**p,**{k:{"symbol":p[k]} for k in ("underlying_asset","quoting_asset","settling_asset")}}
                   for s,p in coins.items()} for venue,coins in pack.items()}


def market_at(t,bars,term):
    markets=[]
    for s in SYMS:
        row=bars[s].get(t-60);p=term[s]
        if row is None or row["volume"]<=0 or p["state"]!="live" or p["trading_status"]!="operational":continue
        close=D(str(row["close"]))
        turnover=close*D(str(row["volume"]))*D(p["contract_value"])
        ticker=dict(product_id=p["id"],timestamp=t*10**6,turnover_usd=str(turnover),
                    quotes=dict(best_bid=close*(1-DRAG),best_ask=close*(1+DRAG)))
        markets.append((p,ticker,{}))
    return markets


def forecasts(t,spot,terms):
    a=t-360
    hist={s:[spot[s].get(k) for k in range(a-7200,a,300)] for s in SYMS}
    if any(r is None or min(r[1:])<=0 for rs in hist.values() for r in rs):return {}
    changes={}
    for s,rows in hist.items():
        weight=D(str(rows[-1][2]))*3*D(terms[s]["contract_value"])
        changes[s]=[weight*(D(str(r[2]))/D(str(r[1]))-1) for r in rows]
    return {tuple(sorted(combo)):variance([sum(changes[s][i] for s in combo) for i in range(24)])
            for combo in combinations(SYMS,4)}


def select(t,variances,markets,tape,terms,cash,loss):
    a=t-360
    if not variances:return {},{"external_history_missing":1}
    possible={};reasons=Counter()
    for combo,var in variances.items():
        shortlisted=[m for m in markets if m[0]["symbol"] in combo]
        if len(shortlisted)!=4:
            reasons["missing_active_prior"]+=1;continue
        choice=plan_batch(shortlisted,a,cash,loss,contracts=3)
        if choice["status"]!="planned":
            reasons[choice["status"]]+=1;continue
        entries=choice["entries"]
        padded={o["symbol"]:max(D(str(tape[o["symbol"]][a-60]["close"])),D(o["limit"])) for o in entries}
        if any(reserve(entries,padded,dict.fromkeys(combo,d),terms,cash,loss) is None for d in (-1,1)):
            reasons["both_sides_veto"]+=1;continue
        possible[combo]=var
    return possible,dict(reasons)


def lock(possible,arm):
    if not possible:return None
    if arm=="fixed":
        fixed=tuple(sorted(SYMS[:4]))
        return fixed if fixed in possible else None
    if arm=="maximum":return min(possible,key=lambda c:(-possible[c],c))
    return min(possible,key=lambda c:(possible[c],c))


def run(t,arm,d,possible,markets,tape,terms,cash,loss):
    chosen=lock(possible,arm)
    if chosen is None:return dict(status="no_feasible_pre_signal_roster")
    at_entry=[m for m in markets if m[0]["symbol"] in chosen]
    if len(at_entry)!=4:return dict(status="inactive_recheck",locked=chosen)
    policy=arm if arm in ("long","reverse") else "candidate"
    row=simulate(t,d,"five",policy,at_entry,{"1m":tape},terms,cash,loss)
    row["locked"]=chosen
    return row


def paths(first,spot,tape,terms):
    states={a:dict(cash=CASH,peak=CASH,dd=D(0),used=defaultdict(D),suspended=False) for a in ARMS}
    rows=[]
    for t in grid(first):
        var=forecasts(t,spot,terms);prior=market_at(t-360,tape,terms)
        eligible,veto=select(t,var,prior,tape,terms,CASH,D(0))
        d,anchor=direction(t,spot)
        r=dict(t=t,side=d,anchor=anchor,variances={" ".join(k):float(v) for k,v in var.items()},
               feasible=[" ".join(k) for k in eligible],veto=veto)
        rows.append(r)
        if d not in (-1,1):continue
        next_market=market_at(t,tape,terms);r["standalone"]={};r["walk"]={}
        for arm in ARMS:
            solo=run(t,arm,d,eligible,next_market,tape,terms,CASH,D(0));r["standalone"][arm]=solo
            st=states[arm];day=(t+19800)//86400
            if st["suspended"]:w=dict(status="suspended")
            elif st["cash"]==CASH and st["used"][day]==0:w=solo
            else:
                avail,_=select(t,var,prior,tape,terms,st["cash"],st["used"][day])
                w=run(t,arm,d,avail,next_market,tape,terms,st["cash"],st["used"][day])
            if w["status"]=="unknown_exit":st["suspended"]=True
            if w["status"]=="settled":
                st["cash"]+=D(str(w["net"]));st["peak"]=max(st["peak"],st["cash"])
                st["dd"]=max(st["dd"],st["peak"]-st["cash"])
                for leg in w["legs"].values():
                    st["used"][(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
            r["walk"][arm]=w
    signals=[r for r in rows if "standalone" in r]
    summary=dict(clocks=len(rows),signals=len(signals),missing_direction=sum(r["side"] is None for r in rows),
               clocks_with_any_feasible=sum(bool(r["feasible"]) for r in rows),standalone={},walk={},paired={})
    for arm,st in states.items():
        summary["standalone"][arm]=stats([r["standalone"][arm] for r in signals])
        summary["walk"][arm]=dict(stats([r["walk"][arm] for r in signals]),terminal_equity=None if st["suspended"] else float(st["cash"]),
               realized_dd=float(st["dd"]),terminal_dd=None if st["suspended"] else float(st["dd"]))
        paired=[r for r in signals if all(r["standalone"][k]["status"]=="settled" for k in ("minimum",arm))]
        summary["paired"][arm]=dict(n=len(paired),dates=len({r["t"]//86400 for r in paired}),minimum=stats([r["standalone"]["minimum"] for r in paired]),
                                      other=stats([r["standalone"][arm] for r in paired]))
    return dict(rows=rows,summary=summary)


def main():
    freeze();terms=products()
    result=dict(protocol=SPEC,products_sha256=digest(PRODUCTS),sources={},blocks={},orders=0)
    for label,first in BLOCKS.items():
        spot_source=ROOT/f"vwap_roster_{label}_external.json.gz"
        spot={s:{r[0]:r for r in rows} for s,rows in j.read(spot_source)["series"].items()}
        result["sources"][spot_source.name]=digest(spot_source);result["blocks"][label]={}
        for venue in j.VENDORS:
            path=ROOT/f"vwap_roster_{label}_{venue}.json.gz";pack=j.read(path)
            assert pack["protocol"]==SPEC and pack["external_sha256"]==digest(spot_source)
            result["sources"][path.name]=digest(path);out=paths(first,spot,series(pack["series"]),terms[venue])
            result["blocks"][label][venue]=out;print(label,venue,out["summary"]["standalone"]["minimum"],flush=True)
    j.write(ROOT/"vwap_roster_results.json.gz",result)


if __name__=="__main__":main()
