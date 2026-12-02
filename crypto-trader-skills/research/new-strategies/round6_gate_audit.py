"""Attribute observed failures of the frozen divergence rule to its market conditions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import log
from pathlib import Path
from statistics import median

from round6_live import save, utc
from round6_live_status import check
from round6_rules import SYMBOLS, UNITS, propose


def describe(row):
    empty = {"slot_utc": utc(row["slot"]), "evaluable": False}
    if "external" not in row:
        return empty
    check(row)
    features, hist = row["external"]["features"], row["history"]
    if any(len(features.get(s, [])) != 7 or not hist.get(s)
           or hist[s][-1]["time"] != row["slot"] - 300 for s in SYMBOLS):
        return empty
    closes = {s: hist[s][-1]["close"] for s in SYMBOLS}
    weights = {s: UNITS[s] * closes[s] for s in SYMBOLS}
    weighted_move, opposite, gap_count = 0.0, 0, 0
    for symbol in SYMBOLS:
        r = features[symbol]
        moves = [abs(log(r[i + 2]["close"] / r[i]["close"])) for i in (0, 2, 4)]
        weighted_move += weights[symbol] * median(moves)
        top = log(r[-1]["top"] / r[0]["top"])
        crowd = log(r[-1]["crowd"] / r[0]["crowd"])
        opposite += top * crowd < 0
        gap_count += abs(top - crowd) >= .001
    total_weight = sum(weights.values())
    activity = weighted_move > .00267 * total_weight
    directional = gap_count == len(SYMBOLS) and opposite >= 2
    original = propose(features, closes)["large_trader_divergence"]
    if bool(original) != (activity and directional):
        raise ValueError("Decomposition does not reproduce the frozen direction gate")
    return dict(slot_utc=empty["slot_utc"], evaluable=True,
                trailing_activity_bp=weighted_move / total_weight * 10000,
                above_activity_threshold=activity, gap_passing_symbols=gap_count,
                opposite_ratio_changes=opposite, directional_gate=directional,
                frozen_signal=original is not None, public_vetoes=row["reasons"])


def summarize(folder, through):
    schedule = json.loads((folder / "schedule.json").read_bytes())
    rows = []
    for slot in range(schedule["first"], min(through, schedule["last"]) + 1, 300):
        p = folder / f"{slot}.json"
        if not p.is_file():
            rows.append({"slot_utc": utc(slot), "evaluable": False, "missing_receipt": True})
            continue
        data = p.read_bytes()
        receipt = json.loads(data)
        if receipt["slot"] != slot:
            raise ValueError("Wrong decision time")
        rows.append(dict(describe(receipt), receipt_sha256=sha256(data).hexdigest()))
    observed = [r for r in rows if r["evaluable"]]
    counts = Counter((r["above_activity_threshold"], r["directional_gate"]) for r in observed)
    return dict(through=utc(through), registered_slots=schedule["slots"], rows=rows,
                evaluable=len(observed), unavailable=len(rows)-len(observed),
                both_pass=counts[True, True], only_activity_pass=counts[True, False],
                only_direction_pass=counts[False, True], neither_pass=counts[False, False])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("through", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    summary = summarize(args.folder, args.through)
    save(args.output, summary)
    print({k: v for k, v in summary.items() if k != "rows"})
