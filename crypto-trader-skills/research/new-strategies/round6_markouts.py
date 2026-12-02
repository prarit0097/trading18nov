"""Descriptive signed changes at the frozen signal times, before trading gates."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from collect import utc
from round6_inputs import inputs
from round6_live import save
from round6_rules import SYMBOLS, UNITS, propose


def summarize(folder):
    data, features, manifest = inputs(folder)
    reports = {}
    for label, start, end in manifest["blocks"]:
        tapes = {s: {b["time"]: b for b in data[label][s]} for s in SYMBOLS}
        counts = Counter()
        evaluated = []
        for t in range(utc(start), utc(end) - 600, 300):
            if t % 3600 == 0 or t // 3600 != (t + 600) // 3600:
                continue
            history = {s: [tapes[s].get(i) for i in range(t-7200,t,300)] for s in SYMBOLS}
            feat = {s: [features[s].get(i) for i in range(t-2400,t-300,300)] for s in SYMBOLS}
            if any(None in seq for seq in (*history.values(), *feat.values())) or any(
                    bars[-1]["volume"] <= 0 for bars in history.values()):
                continue
            sides = propose(feat, {s: history[s][-1]["close"] for s in SYMBOLS})["large_trader_divergence"]
            if not sides:
                continue
            counts["signals"] += 1
            if any(i not in tapes[s] or tapes[s][i]["volume"] <= 0 for s in SYMBOLS for i in (t,t+600)):
                counts["missing_traded_endpoints"] += 1
                continue
            entry = {s: tapes[s][t]["open"] for s in SYMBOLS}
            move = {s: UNITS[s] * (tapes[s][t+600]["open"] - entry[s]) for s in SYMBOLS}
            nr = sum(UNITS[s]*entry[s] for s in SYMBOLS)
            gross = sum(sides[s]*move[s] for s in SYMBOLS)
            # Existing round-trip assumption applied to actual entrance and deadline proxy notionals.
            cost = .00089 * sum(UNITS[s]*(entry[s]+tapes[s][t+600]["open"]) for s in SYMBOLS)
            evaluated.append((t,gross/nr*10000,sum(move.values())/nr*10000,cost/nr*10000))
        m = len(evaluated)
        strategies = {}
        for n, index, sign in (("original",1,1),("reversed",1,-1),("all_long",2,1)):
            bps = [r[index]*sign for r in evaluated]
            strategies[n] = dict(positive=sum(v>0 for v in bps),above_friction=sum(
                v>r[3] for v,r in zip(bps,evaluated)),median_gross_bp=median(bps) if m else None)
        reports[label] = dict(signals=counts["signals"],measurable=m,missing=counts["missing_traded_endpoints"],
                              dates=len({datetime.fromtimestamp(r[0],timezone.utc).date() for r in evaluated}),
                              comparison=strategies)
    return reports


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("caches",nargs="+",type=Path)
    a=p.parse_args()
    result={}
    for cache in a.caches:
        other=summarize(cache)
        if set(result).intersection(other):
            raise ValueError("Duplicate historical period")
        result.update(other)
    save(a.output,dict(scope="Candle-opening price movements at selected times, including untradeable signals. "
         "Overlapping observations; no stops, targets, private fees or account trades.",periods=result))
    print(result)
