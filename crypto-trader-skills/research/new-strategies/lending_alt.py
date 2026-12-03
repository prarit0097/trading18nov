"""Original Aave event times repriced with the ledger's fixed, lower-notional four-coin roster."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path
import sys

from alt_anchor import COINS, date, trial
import alt_public_capture as fetch
from basket_replay import CASH
from event_lending_model import MARKET, REGISTRY, ROOT, VENUES, clusters, digest, document_hash, minutes, registry
from peer_public_capture import source_job
from r6_session_transport import load, write
from shock_recovery import indexed

RULE=ROOT/"lending_alt_protocol.md"
PIN="73adf29aef6b0bf4c3c7bb0453e854c3b2a3f5fc402150fe90f1fb9620c5cfc3"
DOGE=ROOT/"lending_alt_doge.json.gz"
META=ROOT/"jump_roster_delta.json.gz"
OUT=ROOT/"lending_alt_results.json.gz"
COST_FIELDS=("gross","fee","drag","net","stress")


def capture():
    jobs=[(s,"1m",set(g)) for g in clusters(minutes(registry())) for s in ("DOGEUSD","MARK:DOGEUSD")]
    pack=dict(protocol=PIN,registry_sha256=digest(REGISTRY),venues={})
    for name,base in VENUES.items():
        fetch.API=base
        fetch.CACHE=Path("F:/Trade-research-scratch/lending-alt")/name
        fetch.CACHE.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(3) as pool:
            pack["venues"][name]=list(pool.map(source_job,jobs))
    write(DOGE,pack)


def simulate(times,tape,meta,side,standalone):
    cash=peak=CASH
    used=defaultdict(D)
    dd=D(0);suspended=False;rows=[]
    for t in times:
        if standalone:
            available,prior=CASH,D(0)
        else:
            available,prior=cash,used[date(t+19800)]
        r=dict(status="suspended") if suspended else trial(t,tape,side,meta,available,prior)
        rec=dict(t=t,status=r["status"])
        if "models" in r:
            rec["model"]=r["models"]["candidate"]
            rec["reserve"]=r["reserve"]
        rows.append(rec)
        if standalone:
            continue
        if r["status"]=="unresolved_exit":
            suspended=True
        elif r["status"]=="modeled":
            value=rec["model"]
            cash+=D(str(value["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for leg in value["legs"].values():
                used[date(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
    known=[r["model"] for r in rows if r["status"]=="modeled"]
    return dict(rows=rows,settled=len(known),wins=sum(r["net"]>0 for r in known),
                totals={k:sum(r[k] for r in known) if known else None for k in COST_FIELDS},
                terminal_dd=None if standalone or suspended else str(dd),
                terminal_net=None if standalone or suspended else str(cash-CASH))


def run():
    assert document_hash(RULE)==PIN
    reg=registry();base=load(MARKET);add=load(DOGE);source_meta=load(META)
    assert base["registry_sha256"]==add["registry_sha256"]==digest(REGISTRY) and add["protocol"]==PIN
    out=dict(protocol=PIN,inputs={p.name:digest(p) for p in (REGISTRY,MARKET,DOGE,META)},blocks={},orders=0)
    for month,r in reg["blocks"].items():
        times=r["tradable"];assert r["state"]=="verified" and all(b-a>660 for a,b in zip(times,times[1:]))
        block={};out["blocks"][month]=block
        for v in VENUES:
            data=defaultdict(list)
            for p in base["venues"][v]+add["venues"][v]:
                data[p["symbol"]].extend(p["rows"])
            assert all(len(rows)==len({row[0] for row in rows}) for rows in data.values())
            tape=indexed(data)
            meta={s:{**p,**{k:{"symbol":p[k]} for k in ("underlying_asset","quoting_asset","settling_asset")}}
                  for s,p in source_meta["products"][v].items()}
            block[v]={side:{k:simulate(times,tape,meta,d,k=="standalone") for k in ("standalone","chronological")}
                      for side,d in (("short",-1),("long",1))}
            s=block[v]["short"]["standalone"]
            print(month,v,s["settled"],s["wins"],s["totals"]["net"],[r["status"] for r in s["rows"]])
    write(OUT,out)


if __name__=="__main__":
    assert document_hash(RULE)==PIN
    if "--capture" in sys.argv:
        capture()
    run()
