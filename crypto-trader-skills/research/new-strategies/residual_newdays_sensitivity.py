"""Post-replay diagnostic of target touches and paired all-signal markout uncertainty."""
from collections import defaultdict
from pathlib import Path
from random import Random
import argparse
import json

from residual_newdays import ROOT, DEFAULT
from round7_replay import deserialize, index
from replay import day


def run(capture):
    rows = json.loads((ROOT / "residual_newdays_results.json").read_bytes())["blocks"]["march"]
    tapes = index(deserialize(capture)["march"])
    by_day = defaultdict(list)
    for row in rows["observations"]:
        if row["mark"] is None:
            continue
        candidate, long = [row["mark"][s] for s in ("candidate", "long")]
        by_day[day(row["t"])].append((int(candidate > 0) - int(long > 0), candidate - long))
    days = rows["dates_with_all_streams"]
    rng = Random(20261203)
    estimates = []
    for _ in range(10000):
        picked = [p for d in rng.choices(days, k=len(days)) for p in by_day[d]]
        if picked:
            estimates.append(tuple(sum(x) / len(picked) for x in zip(*picked)))
    intervals = {k: [sorted(r[i] for r in estimates)[int(fr * len(estimates))] for fr in (.025, .975)]
                 for i, k in enumerate(("paired_win_fraction", "paired_net_usd_per_signal"))}
    touches = []
    for basket in rows["baskets"]:
        for leg in basket["legs"]:
            if leg["reason"] != "target":
                continue
            # Engine reports end-of-candle time for intrabar touch.
            bar = tapes["MARK:" + leg["symbol"]].get(leg["exit"] - 300)
            yes = None if bar is None else (bar["high"] >= leg["target"] if leg["side"] == 1
                                            else bar["low"] <= leg["target"])
            touches.append(dict(symbol=leg["symbol"], side=leg["side"], entry=leg["entry"],
                                target=leg["target"], mark_bar=bar, mark_confirms_target_touch=yes))
    details = dict(eligible_march_dates=len(days), nonempty_markout_dates=sum(bool(by_day[d]) for d in days),
                   signals=sum(map(len, by_day.values())), bootstrap_draws=len(estimates), paired_day_intervals=intervals,
                   modelled_target_touches=touches)
    (ROOT / "residual_newdays_sensitivity.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf8")
    print(details)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--capture", type=Path, default=DEFAULT)
    run(ap.parse_args().capture)
