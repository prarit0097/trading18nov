"""Fit entry-time protected exit lengths without using any evaluation outcomes."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import mean
import argparse
import gzip
import json

from leader_basket_surplus import DEVELOPMENT, HOLDOUT, SYMBOLS, observation, windows
from market_runs import CASH
from ridge_forecast import source, protect, agg
from round7_replay import index

ROOT = Path(__file__).resolve().parent
INPUTS = ("delta-round2.json.gz", "delta-basket-repeat.json.gz", "shock_recovery_inputs.json.gz")
REG = ROOT / "deadline_leader_protocol.md"
OUTPUT = ROOT / "deadline_leader_results.json.gz"
HORIZONS = (300, 600)


def examples(month, raw, products):
    tape = index(raw)
    for t in windows(month):
        signal = observation(t,tape)
        if signal["status"]!="direction":
            yield t, signal, {}
            continue
        symbols = dict.fromkeys(SYMBOLS,signal["side"])
        result = {h:protect(t,tape,products,symbols,CASH,D(0),hold_seconds=h) for h in HORIZONS}
        yield t, signal, result


def develop(history, products):
    by_leader = defaultdict(lambda: defaultdict(list))
    counts = {}
    for month in DEVELOPMENT:
        c = Counter()
        for t, signal, paths in examples(month,history[month],products):
            c[signal["status"]] += 1
            if paths and all(q["status"]=="settled" for q in paths.values()):
                c["matched"] += 1
                by_leader[signal["leader"]][t//86400].append([paths[h]["stress"] for h in HORIZONS])
        counts[month]=dict(c)
    decisions={}
    for s in SYMBOLS:
        days=by_leader[s]
        matched = {date:list(map(mean,zip(*rows))) for date,rows in sorted(days.items())}
        a = list(matched.values())
        cut = len(a)//2
        use = {}
        if len(a) >= 10:
            for i,h in enumerate(HORIZONS):
                earlier=mean(x[i] for x in a[:cut])
                later=mean(x[i] for x in a[cut:])
                use[h] = dict(earlier=earlier,later=later,average=mean(x[i] for x in a),
                              admitted=earlier>0 and later>0)
        allowed=[h for h,info in use.items() if info["admitted"]]
        decisions[s] = dict(matched_daily=matched, training_statistics=use,
                            horizon=max(allowed,key=lambda h:(use[h]["average"],h)) if allowed else None)
    return decisions, counts


def summarize(entries):
    states=Counter(x["status"] for x in entries)
    settled=[x for x in entries if x["status"]=="settled"]
    return dict(states=dict(states),**agg(settled))


def evaluate(month,raw,terms,decisions):
    records=[]
    counts=Counter()
    for t, signal, paths in examples(month,raw,terms):
        counts[signal["status"]] += 1
        if paths:
            desired=decisions[signal["leader"]]["horizon"]
            row=dict(t=t,leader=signal["leader"],side=signal["side"],chosen=desired,
                     paths={str(h):{k:v for k,v in q.items() if k!="legs"} for h,q in paths.items()})
            records.append(row)
    matched=[r for r in records if all(p["status"]=="settled" for p in r["paths"].values())]
    selected=[r for r in records if r["chosen"] is not None]
    matched_selected=[r for r in matched if r["chosen"] is not None]
    return dict(events=records,counts=dict(counts),selected_count=len(selected),matched_count=len(matched),
                selected=summarize([r["paths"][str(r["chosen"])] for r in selected]),
                equal_opportunity_controls={h:summarize([r["paths"][str(h)] for r in selected])
                                            for h in HORIZONS},
                selected_matched=summarize([r["paths"][str(r["chosen"])] for r in matched_selected]),
                diagnostic_matched={h:summarize([r["paths"][str(h)] for r in matched])
                                    for h in HORIZONS})


def run():
    dev=json.loads(gzip.decompress((ROOT/INPUTS[0]).read_bytes()))
    later=source(INPUTS[1])
    products=source(INPUTS[2])["demo_products"]
    models,counts=develop(dev,products)
    test={m:evaluate(m,later[m],products,models) for m in HOLDOUT}
    return dict(protocol_sha256=sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                sources={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in INPUTS},
                development_counts=counts,models=models,evaluation=test,
                account_orders=0,account_pnl=None)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--write",action="store_true")
    output=run()
    packed=json.dumps(output,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if cli.parse_args().write:
        OUTPUT.write_bytes(gzip.compress(packed,mtime=0))
    assert gzip.decompress(OUTPUT.read_bytes())==packed
    print({s:(len(x["matched_daily"]),x["horizon"]) for s,x in output["models"].items()})
    for month, block in output["evaluation"].items():
        print(month,block["matched_count"],block["selected_count"],block["diagnostic_matched"])
