"""Rebuild an embargoed, within-symbol cross-venue lead asymmetry replay."""
from collections import Counter, defaultdict
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from math import log
from statistics import mean, median
import argparse
import gzip
import json

from account_edge_replay import alternatives, units_of
from basket_replay import CASH, SYMBOLS
from crosslead_v2 import load
from crosslead_v2_capture import ROOT, listed
from lag_response import KEYS, clocks, trial

SPEC = "4cef4fce8269a792bfc8de68ca19a2311ff8bf31ee7f02c3c156be0d13fdfd29"
LABELS = ("nov11_20", "nov22_dec01")
PACK = ROOT / "lead_asymmetry_inputs.json.gz"
RESULT = ROOT / "lead_asymmetry_results.json.gz"
SUMMARY = ROOT / "lead_asymmetry_summary.json"
MANIFEST = ROOT / "crosslead_v2_manifest.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save_pack(path, obj):
    path.write_bytes(gzip.compress(json.dumps(obj, separators=(",", ":"), allow_nan=False).encode(), mtime=0))


def group(tape, start):
    values = []
    for s in SYMBOLS:
        ext = [tape["BIN:" + s].get(k) for k in range(start, start + 300, 60)]
        native = [tape["MARK:" + s].get(k) for k in range(start, start + 300, 60)]
        if any(x is None or min(x[1:4]) <= 0 for x in ext):
            return None
        if any(y is None or min(y["open"], y["close"]) <= 0 for y in native):
            return None
        values.append([ext[0][1], ext[-1][2], native[0]["open"], native[-1]["close"]])
    return values


def window(t):
    return range(t - 7560, t - 60, 300)


def slope(x, y):
    mx, my = mean(x), mean(y)
    variance = sum((v-mx)**2 for v in x)
    return sum((a-mx)*(b-my) for a,b in zip(x,y)) / variance if variance else None


def forecast(groups, t, units):
    rows = [groups[str(k)] for k in window(t)]
    if any(r is None for r in rows):
        return "missing_history", None, None
    predictions, weighted, notional = {}, 0., 0.
    for i, s in enumerate(SYMBOLS):
        x = [log(r[i][1]/r[i][0]) for r in rows]
        y = [log(r[i][3]/r[i][2]) for r in rows]
        forward = slope(x[:23], y[1:24])
        reverse = slope(x[1:24], y[:23])
        if forward is None or reverse is None:
            return "degenerate", None, None
        value = (forward - reverse) * (x[-1] - mean(x[:24]))
        if not value:
            return "zero_leg", None, None
        weight = float(units[s]) * rows[-1][i][3]
        weighted += abs(value) * weight
        notional += weight
        predictions[s] = value
    bp = weighted / notional * 10000
    return ("signal" if bp>17.8 else "below_cost"), predictions, bp


def capture():
    manifest = json.loads(MANIFEST.read_bytes())
    # This registered public product snapshot was already used in the archive.
    products_source = ROOT / "shock_recovery_inputs.json.gz"
    products = json.loads(gzip.decompress(products_source.read_bytes()))["demo_products"]
    units = units_of(products)
    pack = dict(manifest_sha=digest(MANIFEST), products_source_sha=digest(products_source),
                products=products, blocks={})
    for label in LABELS:
        tape = load(label, manifest)
        times = clocks(label)
        groups = {str(k):group(tape,k) for k in sorted({k for t in times for k in window(t)})}
        signals = [t for t in times if forecast(groups,t,units)[0]=="signal"]
        needed = {k for t in signals for k in range(t-60,t+601,60)}
        endpoints = {k for t in times for k in (t,t+600)}
        prices = {}
        for series in (*SYMBOLS, *("MARK:"+s for s in SYMBOLS)):
            keys = needed | endpoints if series.startswith("MARK:") else needed
            prices[series] = [[tape[series][k][c] for c in KEYS] for k in sorted(keys) if k in tape[series]]
        pack["blocks"][label] = dict(groups=groups, prices=prices)
    save_pack(PACK,pack)


def marks(tape, units, t, sides):
    gross, turn = 0., 0.
    for s in SYMBOLS:
        price = tape["MARK:"+s]
        if t not in price or t+600 not in price:
            return None
        a,b = price[t]["open"],price[t+600]["open"]
        gross += float(units[s]) * sides[s] * (b-a)
        turn += float(units[s])*(a+b)
    return dict(gross=gross, fee=turn*.00059, drag=turn*.0003, net=gross-turn*.00089, stress=gross-turn*.001335)


def stats(values):
    known=[v for v in values if v and v.get("net") is not None]
    sums={k:sum(v[k] for v in known) if known else None for k in ("gross","fee","drag","net","stress")}
    return dict(n=len(known),wins=sum(v["net"]>0 for v in known),stress_wins=sum(v["stress"]>0 for v in known),**sums)


def run(label, block,products):
    tape={k:{r[0]:dict(zip(KEYS,r)) for r in rows} for k,rows in block["prices"].items()}
    units=units_of(products)
    cash=CASH
    loss=defaultdict(Decimal)
    unknown=False
    rows=[]
    for t in clocks(label):
        status, pred, bp = forecast(block["groups"],t,units)
        row=dict(t=t,status=status,pred=pred,bp=bp);rows.append(row)
        if not pred: continue
        sides={s:1 if v>0 else -1 for s,v in pred.items()}
        row["marks"]={k:marks(tape,units,t,ds) for k,ds in alternatives(sides).items()}
        if status!="signal":continue
        row["standalone"]=trial(t,tape,products,sides,CASH,Decimal(0))
        acct={"status":"suspended"} if unknown else trial(t,tape,products,sides,cash,loss[listed(t+19800)])
        row["account"]=acct
        if acct["status"]=="unknown_exit":unknown=True
        if acct["status"]=="settled":
            model=acct["models"]["candidate"]
            cash+=Decimal(str(model["net"]))
            for leg in model["legs"].values():
                loss[listed(leg["exit_evidence_clock"]+19800)]+=max(Decimal(0),-Decimal(str(leg["net"])))
    signals=[r for r in rows if r["status"]=="signal"]
    valid=[r for r in rows if r["pred"]]
    bps=sorted(r["bp"] for r in valid)
    summary=dict(scheduled=len(rows),counts=Counter(r["status"] for r in rows),above_stress=sum(x>26.7 for x in bps),
                 forecast_bp={"median":median(bps),"max":max(bps)},eligible_dates=len({listed(r["t"]) for r in signals}))
    for label,cohort in (("all_sign_marks",valid),("eligible_marks",signals)):
        summary[label]={k:stats([r["marks"][k] for r in cohort]) for k in ("candidate","mirror","long")}
    for label in ("account","standalone"):
        settled=[r[label]["models"] for r in signals if r[label]["status"]=="settled"]
        summary[label]={"counts":Counter(r[label]["status"] for r in signals),
                "matched":{k:{p:stats([v[p] for v in settled if v[k]["net"] is not None])
                              for p in ("candidate",k)} for k in ("long","mirror")},
                "candidate":stats([v["candidate"] for v in settled])}
    return summary,rows


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--capture",action="store_true")
    args=cli.parse_args()
    assert sha256((ROOT/"lead_asymmetry_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if args.capture: capture()
    pack=json.loads(gzip.decompress(PACK.read_bytes()))
    totals,rows={},{}
    for label in LABELS: totals[label],rows[label]=run(label,pack["blocks"][label],pack["products"])
    save_pack(RESULT,rows)
    SUMMARY.write_text(json.dumps(dict(protocol=SPEC,source=digest(PACK),results=digest(RESULT),blocks=totals),indent=2)+"\n",encoding="utf-8")
    print(json.dumps({s:{k:v for k,v in b.items() if k in ("scheduled","counts","forecast_bp","above_stress","eligible_dates","account")} for s,b in totals.items()}))
