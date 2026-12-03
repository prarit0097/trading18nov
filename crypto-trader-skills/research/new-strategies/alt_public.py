"""Reprice an immutable list of demo signal clocks using Delta India public candles."""
from collections import defaultdict
from decimal import Decimal as D
import gzip
import json

from alt_anchor import CASH, COINS, ROOT, date, index_tapes, stats, trial
from alt_public_capture import PACK, PROTOCOL, SIGNALS, digest, freeze


def fixed_horizon(t, side, tapes, products):
    total = 0
    for s in COINS:
        series = tapes["MARK:"+s]
        if t not in series or t+600 not in series:
            return None
        start, end = series[t]["open"], series[t+600]["open"]
        units = 3*float(products[s]["contract_value"])
        total += units*(side*(end-start)-.00089*(end+start))
    return total


def evaluate(demo, dep, products, mismatches):
    tapes = index_tapes({"delta":dep})
    equity=peak=CASH
    dd=D(0)
    losses=defaultdict(D)
    suspended=False
    rows=[]
    for old in demo["events"]:
        t,side=old["t"],old["catch_up"]["side"]
        day=date(t+19800)
        standalone=trial(t,tapes,side,products,CASH,D(0)) if not any(mismatches.values()) else dict(status="product_mismatch")
        if suspended:
            account=dict(status="suspended")
        elif (equity==CASH and not losses[day]) or any(mismatches.values()):
            account=standalone
        else:
            account=trial(t,tapes,side,products,equity,losses[day])
        if account["status"]=="unresolved_exit":
            suspended=True
        elif account["status"]=="modeled":
            q=account["models"]["candidate"]
            equity+=D(str(q["net"]))
            peak=max(peak,equity)
            dd=max(dd,peak-equity)
            for leg in q["legs"].values():
                losses[date(leg["exit_evidence_clock"]+19800)] += max(D(0),-D(str(leg["net"])))
        marks={k:fixed_horizon(t,d,tapes,products) for k,d in (("candidate",side),("long",1),("mirror",-side))}
        rows.append(dict(t=t,side=side,standalone=standalone,account=account,marks=marks,
                         demo_status=old["standalone"]["status"],demo_mark=old["mark"]["candidate"],
                         demo_net=old["standalone"].get("models",{}).get("candidate",{}).get("net")))
    account=stats(rows,"account")
    account.update(observed_close_drawdown=float(dd) if account["modeled"] else None,
                   terminal_net=None if suspended else float(equity-CASH),terminal_drawdown=None if suspended else float(dd))
    marks={}
    for k in ("candidate","long","mirror"):
        obs=[e["marks"][k] for e in rows if e["marks"][k] is not None]
        marks[k]=dict(n=len(obs),wins=sum(x>0 for x in obs),net=sum(obs) if obs else None)
    overlap=[]
    for r in rows:
        if r["demo_net"] is not None and r["standalone"]["status"]=="modeled":
            overlap.append(dict(t=r["t"],demo=r["demo_net"],production=r["standalone"]["models"]["candidate"]["net"]))
    return dict(n=len(rows),account=account,standalone=stats(rows,"standalone"),marks=marks,overlap=overlap,events=rows)


def run():
    demo=freeze()
    packed=PACK.read_bytes()
    source=json.loads(gzip.decompress(packed))
    assert source["protocol"]==PROTOCOL and source["signals"]==SIGNALS
    result=dict(protocol=PROTOCOL,signal_sha256=SIGNALS,market_sha256=digest(packed),blocks={},orders=0)
    for n,v in demo.items():
        score=evaluate(v,source["series"][n],source["products"],source["mismatches"])
        result["blocks"][n]=score
        print(n,{k:x for k,x in score.items() if k!="events"})
    (ROOT/"alt_public_results.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":
    run()
