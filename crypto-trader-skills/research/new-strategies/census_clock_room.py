"""Ex-post room diagnostic on distinct coin clocks in the frozen 15-source census."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import median
import gzip
import json

ROOT = Path(__file__).resolve().parent
NOMINAL_COST = D(".00089")
STRESS = D("1.5")
BPS = D(10000)


def read(name):
    path = ROOT / name
    return json.loads(gzip.decompress(path.read_bytes()), parse_float=D), sha256(path.read_bytes()).hexdigest()


def stats(rows):
    moves = sorted(x[0] for x in rows)
    return {
        "n": len(rows),
        "nominal_positive_oracle": sum(move > cost for move, cost in rows),
        "stressed_positive_oracle": sum(move > cost * STRESS for move, cost in rows),
        "median_abs_move_bp": str(median(moves).quantize(D(".01"))) if moves else None,
    }


def run():
    census, census_hash = read("openlot_census_results.json.gz")
    prices, price_hash = read("openlot_census_prices.json.gz")
    by_clock = defaultdict(set)
    occurrences = 0
    for source in census["sources"].values():
        for period, data in source["blocks"].items():
            for row in data["events"]:
                by_clock[period, row["s"], row["t"]].add(row["side"])
                occurrences += 1
    priced = defaultdict(list)
    unmatched = Counter()
    clocks = defaultdict(list)
    for period, coin, t in sorted(by_clock):
        key = (period, coin)
        values = {}
        directions = {}
        for venue, data in prices["prices"].items():
            series = data[coin]
            entry, exit_ = (series.get(str(u)) for u in (t, t + 600))
            if entry and exit_ and min(entry[1], exit_[1]) >= 3:
                a, b = D(entry[0]), D(exit_[0])
                directions[venue] = (b > a) - (b < a)
                values[venue] = abs(b / a - 1) * BPS, (1 + b / a) * NOMINAL_COST * BPS
        assert "production" in values
        if "demo" not in values:
            unmatched[key] += 1
            priced[key, "production_before_demo_exclusion"].append(values["production"])
            continue
        priced[key, "production_before_demo_exclusion"].append(values["production"])
        for venue, row in values.items():
            priced[key, venue].append(row)
        clocks[key].append(dict(same_direction=directions["demo"] == directions["production"],
                                above_stressed_both=all(move > cost * STRESS for move, cost in values.values())))
    assert occurrences == 870
    return dict(
        source_hashes={"census_results": census_hash, "census_prices": price_hash},
        source_opportunities=occurrences, distinct_market_clocks=len(by_clock),
        disagreeing_source_directions=sum(len(s) > 1 for s in by_clock.values()),
        groups=[
            dict(period=period, coin=coin, demo_missing=unmatched[period, coin],
                 matched_both_over_stress=sum(r["above_stressed_both"] for r in rows),
                 both_over_stress_and_same_direction=sum(r["above_stressed_both"] and r["same_direction"] for r in rows),
                 demo=stats(priced[(period, coin), "demo"]),
                 production_matched=stats(priced[(period, coin), "production"]),
                 production_all=stats(priced[(period, coin), "production_before_demo_exclusion"]))
            for (period, coin), rows in sorted(clocks.items())
        ],
        mapping="Exact historical candle endpoints, assuming direction already known",
        funding="excluded", account_pnl=None,
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    output = ROOT / "census_clock_room.json"
    rendered = json.dumps(run(), indent=2) + "\n"
    if args.write:
        output.write_text(rendered, encoding="utf-8", newline="\n")
    assert rendered == output.read_text(encoding="utf-8")
    print(rendered)
