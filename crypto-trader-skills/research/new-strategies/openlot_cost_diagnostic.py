"""Separate direction, cost and missing quotes on the frozen BTC/ETH census."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json


HERE = Path(__file__).resolve().parent
RESULTS = HERE / "openlot_census_results.json.gz"
PRICES = HERE / "openlot_census_prices.json.gz"
OUTPUT = HERE / "openlot_cost_diagnostic.json"


def read(path):
    raw = path.read_bytes()
    return sha256(raw).hexdigest(), json.loads(gzip.decompress(raw), parse_float=Decimal)


def dollars(entry, exit_, quantity, side):
    up = (exit_ - entry) * quantity
    turnover = (entry + exit_) * quantity
    fee = turnover * Decimal(".00059")
    execution = turnover * Decimal(".00030")
    cost = fee + execution
    gross = side * up
    return {
        "gross": gross, "fees": fee, "execution_allowance": execution,
        "net": gross - cost, "stress_net": gross - cost * Decimal("1.5"),
        "reverse_net": -gross - cost, "all_long_net": up - cost,
    }


def diagnose():
    census_hash, census = read(RESULTS)
    price_hash, inputs = read(PRICES)
    coverage = defaultdict(Counter)
    common = defaultdict(Counter)
    totals = defaultdict(Counter)
    conversion = defaultdict(Counter)
    for source in census["sources"].values():
        for period, block in source["blocks"].items():
            venue_rows = {v: data["rows"] for v, data in block["venues"].items()}
            for event, demo, production in zip(
                block["events"], venue_rows["demo"], venue_rows["production"], strict=True
            ):
                market = event["s"]
                group = (period, market)
                statuses = {"demo": demo, "production": production}
                matched = all(row["status"] == "priced" for row in statuses.values())
                for venue, row in statuses.items():
                    coverage[group, venue][row["status"]] += 1
                    if not matched:
                        continue
                    prices = inputs["prices"][venue][market]
                    size = 3 * Decimal(inputs["products"][venue][market]["contract_value"])
                    a, av = prices[str(event["t"])]
                    b, bv = prices[str(event["t"] + 600)]
                    assert min(av, bv) >= 3 and a == row["a"] and b == row["b"]
                    amounts = dollars(Decimal(a), Decimal(b), size, event["side"])
                    for key, source_key in (("gross", "gross"), ("fees", "fee"),
                                            ("execution_allowance", "drag"), ("net", "net"),
                                            ("stress_net", "stress"), ("reverse_net", "reverse_net")):
                        assert abs(amounts[key] - row[source_key]) < Decimal("0.000000001")
                    totals[group, venue].update(amounts)
                    gross, net = amounts["gross"], amounts["net"]
                    category = "net_positive" if net > 0 else (
                        "positive_gross_erased" if gross > 0 else "nonpositive_gross")
                    conversion[group, venue][category] += 1
                    common[group][venue] += 1

    groups = []
    for group, n in sorted(common.items()):
        assert n["demo"] == n["production"]
        groups.append(dict(period=group[0], market=group[1], matched=n["demo"], venues={
            venue: dict(coverage=dict(coverage[group, venue]),
                        win_counts=dict(conversion[group, venue]),
                        usd={key: format(value, ".8f") for key, value in totals[group, venue].items()})
            for venue in ("demo", "production")
        }))
    assert sum(g["matched"] for g in groups) == 738
    assert sum(sum(coverage[g, "production"].values()) for g in common) == 870
    return dict(source_sha256={RESULTS.name: census_hash, PRICES.name: price_hash}, groups=groups,
                account_fills=0, funding="excluded", execution="fixed allowance, not observed spread")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    rendered = json.dumps(diagnose(), indent=2) + "\n"
    if parser.parse_args().write:
        OUTPUT.write_text(rendered, encoding="utf-8", newline="\n")
    if rendered != OUTPUT.read_text(encoding="utf-8"):
        raise SystemExit("Diagnostic output differs from the frozen evidence")
    print("Verified all matched outcomes across 738 opportunities and two venues.")

