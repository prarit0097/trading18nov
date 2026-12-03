"""Audit the range of net quote outcomes on three previously enrolled ten-minute windows."""
import argparse
import gzip
import json
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
from pathlib import Path

from basket_replay import CASH, PRODUCTS, reserve
from depth_replenishment import COST, DECISIONS, SYMBOLS, UNITS, book

ROOT = Path(__file__).resolve().parent
DEFAULT = Path("F:/Trade-research-scratch/depth-replenishment-dec03")
EVIDENCE = ROOT / "quote_path_inputs.json.gz"
RESULT = ROOT / "quote_path_results.json"
CONFIGS = list(product((1, -1), repeat=4))
ORDERS = [dict(symbol=s, quantity=str(UNITS[s]), leverage=5) for s in SYMBOLS]


def extract(folder):
    tape = folder / "tape.jsonl.gz"
    terminal = json.loads((folder / "terminal.json").read_bytes())
    assert terminal["terminal"] == "scheduled_deadline"
    clocks = {str(t): [{} for _ in range(601)] for t in DECISIONS}
    prior = None
    with gzip.open(tape, "rt", encoding="utf8") as stream:
        for sequence, line in enumerate(stream):
            row = json.loads(line)
            local = row["wall_ms"], row["mono_us"]
            assert row["sequence"] == sequence and (not prior or all(a >= b for a,b in zip(local, prior)))
            prior = local
            msg = row["message"]
            if msg["type"] != "ob_l2" or msg.get("sy") not in SYMBOLS:
                continue
            for clock in DECISIONS:
                second = (local[0] - clock - 1) // 1000
                if not 0 <= second <= 600:
                    continue
                bucket = clocks[str(clock)][second]
                if msg["sy"] in bucket:
                    break
                valid = book(row, False)
                bucket[msg["sy"]] = dict(seq=sequence, received=local[0], exchange=msg["ts"],
                                          updated=msg["lts"], strict=book(row, True) is not None,
                                          prices=[str(valid["bid"]),str(valid["ask"])] if valid else None)
                break
    assert sequence + 1 == terminal["records"] and prior[0] > max(DECISIONS) + 601000
    return dict(clocks=clocks, source_sha256=sha256(tape.read_bytes()).hexdigest(),
                rows=terminal["records"], protocol_sha256=sha256((ROOT/"quote_path_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest())


def prices(bucket, strict):
    if set(bucket) != set(SYMBOLS) or any(not b["prices"] or strict and not b["strict"] for b in bucket.values()):
        return None
    return {s: tuple(map(D, bucket[s]["prices"])) for s in SYMBOLS}


def score(slots, strict, products):
    entry = prices(slots[0], strict)
    exits = {i:p for i,b in enumerate(slots[1:],1) if (p := prices(b,strict))}
    report = dict(entry_available=bool(entry), observably_priced_exit_seconds=len(exits),
                  missing_exit_seconds=600-len(exits), configurations={})
    if not entry:
        return report
    peak_per_second = {}
    for config in CONFIGS:
        sides = dict(zip(SYMBOLS,config))
        opening = {s:entry[s][int(side > 0)] for s,side in sides.items()}
        if reserve(ORDERS,opening,sides,products,CASH,D(0)) is None:
            continue
        points = {}
        for second, close in exits.items():
            gross = cost = D(0)
            for s, side in sides.items():
                p = close[s][int(side < 0)]
                gross += side * UNITS[s] * (p-opening[s])
                cost += COST * UNITS[s] * (p+opening[s])
            points[second] = (gross-cost, gross-D("1.5")*cost)
            peak_per_second[second] = max(peak_per_second.get(second,D("-Infinity")),gross-cost)
        tag = "".join("L" if x>0 else "S" for x in config)
        wins = [i for i,v in points.items() if v[0]>0]
        report["configurations"][tag] = dict(best=max((x[0] for x in points.values()),default=None),
            worst=min((x[0] for x in points.values()),default=None),
            best_stressed=max((x[1] for x in points.values()),default=None),
            deadline=points.get(600), profitable_seconds=len(wins),
            consecutive_profitable_pairs=sum(i+1 in points and points[i+1][0]>0 for i in wins),
            missing_followup=sum(i<600 and i+1 not in points for i in wins))
    if len(report["configurations"])==16:
        for second,q in exits.items():
            # Independent bound: select the better side separately on each leg.
            best = sum(UNITS[s]*max(q[s][0]*(1-COST)-entry[s][1]*(1+COST),
                                    entry[s][0]*(1-COST)-q[s][1]*(1+COST)) for s in SYMBOLS)
            assert best==peak_per_second[second]
    return report


def evaluate(data):
    products = json.loads(PRODUCTS.read_bytes())["products"]
    return {clock:{name:score(slots,strict,products) for name,strict in (("relative",False),("strict",True))}
            for clock,slots in data["clocks"].items()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("export","verify"))
    p.add_argument("--source",type=Path,default=DEFAULT)
    args=p.parse_args()
    if args.action=="export":
        EVIDENCE.write_bytes(gzip.compress(json.dumps(extract(args.source),separators=(",",":")).encode(),mtime=0))
    packed=EVIDENCE.read_bytes()
    report=dict(evidence_sha256=sha256(packed).hexdigest(),windows=evaluate(json.loads(gzip.decompress(packed))))
    encoded=json.dumps(report,indent=2,default=str)+"\n"
    if args.action=="export":
        RESULT.write_text(encoded,encoding="utf8")
    assert json.loads(RESULT.read_bytes())==json.loads(encoded)
    for clock,window in report["windows"].items():
        for mode,row in window.items():
            cases=list(row["configurations"].values())
            print(clock,mode,row["observably_priced_exit_seconds"],len(cases),
                  sum(v["profitable_seconds"]>0 for v in cases),max((x["best"] for x in cases if x["best"] is not None),default=None))

if __name__=="__main__":
    main()
