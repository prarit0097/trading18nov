"""Compare frozen adverse price floors on seven previously priced native shorts."""
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
import argparse

from grid_release import load, seal
from printed_floor_replay import outcome


ROOT = Path(__file__).resolve().parent
BENCHMARKS = tuple(map(D, ("0", "3", "4.5", "30")))


def between(leg, event):
    o, high, low, _ = leg["trade"][str(event)]
    tick = Fraction(leg["tick"])
    prior = Fraction(str(leg["prior"]))
    ranges = [Fraction(str(p)) for p in (o, high, low)]
    greatest_legal = [floor(p/tick)*tick for p in ranges]
    return prior, tick, ranges, greatest_legal


def decimal(fraction):
    return str(D(fraction.numerator) / D(fraction.denominator))


def run():
    input_file = ROOT / "printed_floor_inputs.json.gz"
    original_result = ROOT / "printed_floor_results.json.gz"
    original = load(original_result)
    packed = load(input_file)
    assert sha256(input_file.read_bytes()).hexdigest() == original["source_sha256"]
    benchmarks = {str(bp): outcome(packed, concession_bp=bp) for bp in BENCHMARKS}
    assert benchmarks["0"] == original["blocks"]

    report = {}
    rows = 0
    for block, data in packed.items():
        cases = []
        for i, e in enumerate(data["data"]):
            clock = e["t"]
            thresholds = []
            for symbol, leg in e["assets"].items():
                prior, tick, prices, allowed = between(leg, clock)
                needed = [max(0, (prior - price) / prior * 10000) for price in allowed[:2]]
                thresholds.append(needed)
                last_count = 0
                for bp in BENCHMARKS:
                    maintained = prior * (1 - Fraction(bp) / 10000)
                    expected_tick = ceil(maintained / tick)
                    outcome_row = benchmarks[str(bp)][block]["events"][i]["legs"][symbol]
                    assert Fraction(outcome_row["floor_price"]) == expected_tick*tick
                    assert tuple(outcome_row[k] for k in ("open_pass", "any_print", "all_prints")) == tuple(price >= expected_tick*tick for price in allowed)
                    legal_count = max(0, floor(prices[1]/tick) - max(ceil(prices[2]/tick), expected_tick) + 1)
                    assert outcome_row["floor"]["ticks"] == legal_count >= last_count
                    last_count = legal_count
                rows += 1
            caps = {}
            for bp in BENCHMARKS:
                v = benchmarks[str(bp)][block]["events"][i]
                caps[str(bp)] = dict(open_match=v["open_pass"], minute_range_match=v["any_print"], conditional=v["floor"])
            cases.append(dict(t=clock, old_stress=e["old_stress"], tests=caps,
                              minimum_open_bp=decimal(max(values[0] for values in thresholds)),
                              minimum_minute_bp=decimal(max(values[1] for values in thresholds))))
        report[block] = cases
    assert rows == 28
    return dict(source_sha256=original["source_sha256"],
                original_result_sha256=sha256(original_result.read_bytes()).hexdigest(),
                protocol_lf_sha256=sha256((ROOT / "printed_concession_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                verified_symbol_thresholds=rows, blocks=report, orders=0, account_pnl=None)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--write", action="store_true")
    result = run()
    path = ROOT / "printed_concession_results.json.gz"
    if cli.parse_args().write:
        seal(path,result)
    assert load(path) == result
    for panel, cases in result["blocks"].items():
        for case in cases:
            print(panel,case["t"],case["minimum_open_bp"],case["minimum_minute_bp"],case["tests"])
