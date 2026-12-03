"""Simulate the registered lending-event baskets using independently captured venue observations."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import alt_public_capture as transport
from basket_replay import SYMBOLS
from peer_public_capture import source_job
from r6_session_transport import load, model, pairing, write
from shock_recovery import indexed

ROOT=Path(__file__).resolve().parent
REGISTRY=ROOT/"event_lending_signals.json"
CHAIN=ROOT/"event_lending_chain.json.gz"
SPEC=ROOT/"event_lending_protocol.md"
MARKET=ROOT/"event_lending_market.json.gz"
OUT=ROOT/"event_lending_model_results.json.gz"
PRODUCTS=ROOT/"shock_recovery_inputs.json.gz"
CACHE=Path("F:/Trade-research-scratch/event-lending-market")
VENUES={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
MONTHS=("september","october")
STREAMS=tuple(SYMBOLS)+tuple("MARK:"+s for s in SYMBOLS)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def document_hash(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def utc_day(t):
    return datetime.fromtimestamp(t,timezone.utc).date().isoformat()


def registry():
    r=load(REGISTRY);chain=load(CHAIN)
    assert chain["protocol"]==r["protocol"]==document_hash(SPEC)
    assert r["source_sha256"]==digest(CHAIN) and r["orders"]==0 and set(r["blocks"])==set(MONTHS)
    for name in MONTHS:
        record=r["blocks"][name]
        assert record["state"] in ("verified","unknown")
        if record["state"]!="verified":continue
        times=record["tradable"]
        assert times==sorted(set(times)) and not set(times)&set(record["funding_veto"])
        assert all(t>10**9 and t%60==0 and 0<t%3600<3000 and
                   datetime.fromtimestamp(t,timezone.utc).month=={"september":9,"october":10}[name] for t in times)
    return r


def minutes(reg):
    return {u for block in reg["blocks"].values() if block["state"]=="verified" for t in block["tradable"]
            for u in range(t-60,t+601,60)}


def clusters(stamps):
    groups=[]
    for t in sorted(stamps):
        if not groups or t!=groups[-1][-1]+60 or t-groups[-1][0]>=1440*60:
            groups.append([])
        groups[-1].append(t)
    return groups


def capture():
    reg=registry()
    market=dict(registry_sha256=digest(REGISTRY),chain_sha256=digest(CHAIN),protocol=document_hash(SPEC),
                product_archive_sha256=digest(PRODUCTS),venues={})
    groups=clusters(minutes(reg));jobs=[(s,"1m",set(g)) for g in groups for s in STREAMS]
    for venue,url in VENUES.items():
        transport.CACHE=CACHE/venue;transport.CACHE.mkdir(exist_ok=True,parents=True);transport.API=url
        with ThreadPoolExecutor(4) as pool:market["venues"][venue]=list(pool.map(source_job,jobs))
    write(MARKET,market)


def summarize_times(times,portfolio):
    for mode in ("standalone","chronological"):
        attempts=portfolio[mode]
        totals=portfolio["summary"][mode]
        assert len(attempts)==len(times)
        totals["active_utc_dates"]=sorted({utc_day(t) for t,p in zip(times,attempts) if p["status"]=="settled"})
        entered={utc_day(t) for t,p in zip(times,attempts) if p["status"] in ("settled","unknown_exit")}
        totals["entered_utc_dates"]=sorted(entered)
        totals["win_rate_known"]=totals["wins"]/totals["settled"] if totals["settled"] else None


def run():
    reg=registry();source=load(MARKET);meta=load(PRODUCTS)
    assert source["registry_sha256"]==digest(REGISTRY) and source["protocol"]==document_hash(SPEC)
    assert source["product_archive_sha256"]==digest(PRODUCTS) and source["chain_sha256"]==digest(CHAIN)
    out=dict(registry_sha256=digest(REGISTRY),market_sha256=digest(MARKET),protocol=source["protocol"],blocks={},orders=0)
    for name in MONTHS:
        registered=reg["blocks"][name]
        if registered["state"]!="verified":
            out["blocks"][name]={"source_status":"unknown","venues":None};continue
        times=registered["tradable"];events=[dict(t=t,sides=dict.fromkeys(SYMBOLS,-1)) for t in times]
        events_on_chain=load(CHAIN)["blocks"][name]
        details=dict(source_status="verified",source_events_including_warmup=len(events_on_chain["events"]),
                     confirmations_in_month=sum(events_on_chain["period_start"]<=e["confirmed"]<events_on_chain["period_end"] for e in events_on_chain["events"]),
                     trigger_groups=len(registered["all_triggers"]),funding_veto_count=len(registered["funding_veto"]),
                     tradable=times,offer_utc_dates=sorted({utc_day(t) for t in times}),venues={})
        out["blocks"][name]=details
        for venue in VENUES:
            raw=defaultdict(list)
            for page in source["venues"][venue]:raw[page["symbol"]].extend(page["rows"])
            assert all(len(rows)==len({r[0] for r in rows}) for rows in raw.values())
            history=indexed(raw)
            evidence={};activity={}
            products=meta[venue+"_products"]
            for t in times:
                expected=set(range(t-60,t+601,60))
                evidence[str(t)]={s:sum(u in history[s] for u in expected) for s in STREAMS}
                prev={s:history[s].get(t-60) for s in SYMBOLS};entry={s:history[s].get(t) for s in SYMBOLS}
                low=None
                if all(r and r["volume"]>0 for r in prev.values()):
                    low=sum(3*Decimal(str(products[s]["contract_value"]))*Decimal(str(r["close"]))/5 for s,r in prev.items())
                activity[str(t)]=dict(prior_contract_volume={s:None if r is None else r["volume"] for s,r in prev.items()},
                                      entry_contract_volume={s:None if r is None else r["volume"] for s,r in entry.items()},
                                      minimum_notional_margin_before_fees_at_prior_close=None if low is None else str(low))
            policies={}
            for label,side in (("short","candidate"),("long","long")):
                portfolio=model(events,history,meta[venue+"_products"],side)
                summarize_times(times,portfolio);policies[label]=portfolio
            details["venues"][venue]=dict(policies=policies,observed_minutes_of_12=evidence,offer_activity=activity,
               matched={k:pairing(policies["short"][k],policies["long"][k]) for k in ("standalone","chronological")})
    write(OUT,out)
    for name,block in out["blocks"].items():
        for venue,v in (block["venues"] or {}).items():
            s=v["policies"]["short"]["summary"]["standalone"]
            print(name,venue,s["statuses"],"wins",s["wins"],"net",s["net"])


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--capture",action="store_true")
    if parser.parse_args().capture:capture()
    run()
