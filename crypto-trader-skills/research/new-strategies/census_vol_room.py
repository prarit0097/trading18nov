"""Replay the frozen lagged-volatility diagnostic on portable census inputs."""
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from math import ceil
from pathlib import Path
import gzip
import json

ROOT = Path(__file__).resolve().parent
PIN = "cb9d1b0294a8ec554f57661236d8ac4cd638fee7ddb6c956a38dc973df783c5a"
DEVELOPMENT, EVALUATION = "nov12_18", "nov28_dec02"
COST = Q(".00089")
STRESS = Q("1.5")
ARMS = ("continuation", "reverse", "always_long")


def read(name):
    blob = (ROOT / name).read_bytes()
    return json.loads(gzip.decompress(blob), parse_float=Q), sha256(blob).hexdigest()


def feature(series, t):
    history = [series.get(str(tm)) for tm in range(t - 720, t - 119, 60)]
    if not all(c and c[0] > 0 and c[1] > 0 for c in history):
        return None
    starts = [Q(row[0]) for row in history]
    diff = starts[-1] - starts[0]
    return sum((b / a - 1) ** 2 for a, b in zip(starts, starts[1:])), (diff > 0) - (diff < 0)


def outcome(series, t, quantity, side):
    a = series.get(str(t))
    b = series.get(str(t + 600))
    if not a or not b or min(a[0], b[0]) <= 0 or min(a[1], b[1]) < 3:
        return None
    move = (b[0] - a[0]) * quantity
    cost = (a[0] + b[0]) * quantity * COST
    return {
        "room": abs(move) > cost * STRESS,
        "gross": (side * move, -side * move, move),
        "cost": cost,
    }


def tally(prices):
    matched = [v for v in prices if v is not None]
    directed = [v for v in matched if v["sided"]]
    return dict(total=len(prices), priced=len(matched), cost_clearing_moves=sum(q["room"] for q in matched),
                direction_eligible=len(directed), arms={
                    name: dict(net=round(float(sum(q["gross"][i] - q["cost"] for q in directed)), 8),
                               stressed_net=round(float(sum(q["gross"][i] - q["cost"] * STRESS for q in directed)), 8),
                               wins=sum(q["gross"][i] > q["cost"] for q in directed))
                    for i, name in enumerate(ARMS)
                } if directed else {})


def run():
    protocol = (ROOT / "census_vol_room_protocol.md").read_bytes()
    # Preserve the frozen digest across Git checkout line-ending conversion.
    content = protocol.replace(b"\r\n", b"\n")
    assert sha256(content).hexdigest() == PIN
    census, census_hash = read("openlot_census_results.json.gz")
    prices, prices_hash = read("openlot_census_prices.json.gz")
    clocks = defaultdict(set)
    for source in census["sources"].values():
        for period, block in source["blocks"].items():
            for row in block["events"]:
                clocks[period, row["s"]].add(row["t"])
    markets = sorted({market for _, market in clocks})
    result = {}
    for sym in markets:
        prod = prices["prices"]["production"][sym]
        past = [p[0] for t in clocks[DEVELOPMENT, sym] if (p := feature(prod, t)) is not None]
        rank = ceil(Q(3, 4) * len(past))
        assert rank > 0
        cut = sorted(past)[rank - 1]
        all_times = clocks[EVALUATION, sym]
        features = {t: feature(prod, t) for t in all_times}
        evaluated = {t: v for t, v in features.items() if v is not None}
        groups = {"selected": {t: v for t, v in evaluated.items() if v[0] >= cut},
                  "below_threshold": {t: v for t, v in evaluated.items() if v[0] < cut},
                  "all_feature_eligible": evaluated}
        detail = {}
        for name, times in groups.items():
            detail[name] = {}
            for venue, market in prices["prices"].items():
                qty = 3 * Q(prices["products"][venue][sym]["contract_value"])
                rows = [dict(x, sided=bool(side)) if (x := outcome(market[sym], t, qty, side)) else None
                        for t, (_, side) in sorted(times.items())]
                detail[name][venue] = tally(rows)
        result[sym] = dict(training_total=len(clocks[DEVELOPMENT, sym]), training_valid=len(past),
                           squared_return_cutoff=str(cut), evaluation_total=len(all_times),
                           evaluation_missing_feature=len(all_times) - len(evaluated), comparisons=detail)
    return dict(protocol=PIN, census_sha256=census_hash, prices_sha256=prices_hash, markets=result,
                orders=0, account_pnl=None)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    result = json.dumps(run(), indent=2) + "\n"
    out = ROOT / "census_vol_room_results.json"
    if p.parse_args().write:
        out.write_text(result, encoding="utf-8", newline="\n")
    assert result == out.read_text(encoding="utf-8")
    print("Volatility split replay verified.")
