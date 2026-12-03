"""Off-grid 14:06 roster and protected-path execution for release/placebo groups."""
from collections import defaultdict,Counter
from decimal import Decimal as D
from concurrent.futures import ThreadPoolExecutor
from basket_replay import CASH,DRAG
from jump_roster import ARMS,simulate,stats,series
from fomc_post_signals import ROOT,CACHE,SPEC,SIGNALS,digest,read,save
import jump_roster_capture as cap
import sys

TERMS=ROOT/"jump_roster_delta.json.gz"
MKT=ROOT/"fomc_post_market.json.gz"
OUT=ROOT/"fomc_post_results.json.gz"


def stored(t,s):
    latest=t//300*300
    return (("5m",s,range(latest-7200,latest,300)),("1m",s,range(t-60,t+601,60)),("1m","MARK:"+s,range(t,t+600,60)))


def capture(rows):
    cap.CACHE=CACHE/"delta";cap.CACHE.mkdir(exist_ok=True,parents=True)
    times=defaultdict(set)
    for t in {r["t"] for r in rows if r["side"]}:
        for s in cap.SYMS:
            for k,coin,minutes in stored(t,s):
                for m in minutes:times[k,coin,m//86400].add(m)
    jobs=[(v,s,f,z) for v in cap.j.VENDORS for (f,s,_),z in sorted(times.items())]
    with ThreadPoolExecutor(8) as pool:docs=[dict(receipt=ref,rows=rr) for ref,rr in pool.map(cap.job,jobs)]
    save(MKT,dict(protocol=SPEC,signals_sha256=digest(SIGNALS),terms_sha256=digest(TERMS),pages=docs))


def market_inputs(t,tape,meta):
    end=t//300*300;eligible=[];coverage={}
    assert end==t-60
    for s in cap.SYMS:
        prod=meta[s];bars=[tape["5m"][s].get(u) for u in range(end-7200,end,300)]
        latest=tape["1m"][s].get(t-60);previous_vol=None if latest is None else latest["volume"]
        vals=[v for v in bars if v is not None];turn=sum((D(str(v["close"]))*D(v["volume"])*D(prod["contract_value"]) for v in vals),D(0))
        why=[]
        if prod["state"]!="live" or prod["trading_status"]!="operational":why.append("metadata_inactive_at_capture")
        if len(vals)!=24:why.append("missing_five_minute_row")
        if len(vals)==24 and not turn:why.append("zero_turnover")
        if previous_vol is None:why.append("missing_prior_minute")
        elif not previous_vol:why.append("zero_prior_volume")
        coverage[s]=dict(reasons=why,five_rows=len(vals),zero_five_rows=sum(v["volume"]==0 for v in vals),
                         prior_volume=previous_vol,turnover_usd=str(turn) if len(vals)==24 else None)
        if why:continue
        p=D(str(latest["close"]));ticker=dict(product_id=prod["id"],timestamp=t*10**6,turnover_usd=str(turn),
                                             quotes=dict(best_bid=str(p*(1-DRAG)),best_ask=str(p*(1+DRAG))))
        eligible.append((prod,ticker,{}))
    return coverage,eligible


def replay(calls,tape,meta):
    cash={k:[CASH,CASH,D(0),defaultdict(D),False] for k in ARMS}
    entries=[]
    for r in calls:
        t=r["t"];d=r["side"];cov,markets=market_inputs(t,tape,meta);current=dict(t=t,event=r["event"],side=d,coverage=cov,standalone={},accounts={})
        for arm,(scope,policy) in ARMS.items():
            standalone=simulate(t,d,scope,policy,markets,tape,meta,CASH,D(0));current["standalone"][arm]=standalone
            state=cash[arm];loss=state[3][(t+19800)//86400]
            walk=dict(status="suspended") if state[4] else standalone if state[0]==CASH and not loss else simulate(t,d,scope,policy,markets,tape,meta,state[0],loss)
            current["accounts"][arm]=walk
            if walk["status"]=="unknown_exit":state[4]=True
            elif walk["status"]=="settled":
                state[0]+=D(str(walk["net"]));state[1]=max(state[:2]);state[2]=max(state[2],state[1]-state[0])
                for leg in walk["legs"].values():state[3][(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
        entries.append(current)
    out=dict(events=entries,standalone={},accounts={},paired={})
    for arm,state in cash.items():
        for m in ("standalone","accounts"):out[m][arm]=stats([e[m][arm] for e in entries])
        out["accounts"][arm].update(terminal_net=None if state[4] else float(state[0]-CASH),terminal_drawdown=None if state[4] else float(state[2]))
        common=[e for e in entries if e["standalone"]["five_candidate"]["status"]==e["standalone"][arm]["status"]=="settled"]
        out["paired"][arm]=dict(n=len(common),candidate=stats([e["standalone"]["five_candidate"] for e in common]),control=stats([e["standalone"][arm] for e in common]))
    return out


def run(fetch):
    rows=read(SIGNALS)["rows"]
    if fetch and not MKT.exists():capture(rows)
    pack=read(MKT);assert pack["protocol"]==SPEC and pack["terms_sha256"]==digest(TERMS) and pack["signals_sha256"]==digest(SIGNALS)
    docs=read(TERMS)["products"];out=dict(protocol=SPEC,signals_sha256=digest(SIGNALS),market_sha256=digest(MKT),years={},orders=0)
    for year in ("2024","2025","2026"):
        out["years"][year]={}
        for venue,terms in docs.items():
            meta={s:{**p,**{k:dict(symbol=p[k]) for k in ("underlying_asset","quoting_asset","settling_asset")}} for s,p in terms.items()}
            source={k:defaultdict(list) for k in ("5m","1m")}
            for page in pack["pages"]:
                v=page["receipt"]
                if v["venue"]==venue:source[v["resolution"]][v["symbol"]].extend(page["rows"])
            for s in cap.SYMS:
                source["5m"].setdefault(s,[]);source["1m"].setdefault(s,[]);source["1m"].setdefault("MARK:"+s,[])
            tape={k:series(v) for k,v in source.items()}
            for group in ("post","placebo"):
                schedule=[r for r in rows if r["event"].startswith(year) and r["group"]==group]
                calls=[r for r in schedule if r["side"]]
                a=replay(calls,tape,meta);a.update(scheduled=len(schedule),classifications=Counter(r["status"] for r in schedule))
                out["years"][year].setdefault(group,{})[venue]=a
                print(year,group,venue,a["classifications"],a["standalone"]["five_candidate"],flush=True)
    save(OUT,out)


if __name__=="__main__":run("--capture" in sys.argv)
