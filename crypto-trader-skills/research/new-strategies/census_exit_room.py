"""Compare prespecified early timeouts and the hindsight exit room on saved prices."""

from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import json

from census_clock_room import ROOT, read
from openlot_cost_diagnostic import dollars


VENUES = ("demo", "production")
OUT = ROOT / "census_exit_room_results.json"


def complete_path(inputs, venue, coin, t, side):
    prices = inputs["prices"][venue][coin]
    values = [prices.get(str(t + 60 * minute)) for minute in range(11)]
    if any(value is None or value[1] < 3 or value[0] <= 0 for value in values):
        return None
    entry, *exits = (D(value[0]) for value in values)
    units = 3 * D(inputs["products"][venue][coin]["contract_value"])
    return [dollars(entry, exit_, units, side) for exit_ in exits]


def add_outcome(group, label, row):
    amounts = group[label]
    for metric in ("gross", "fees", "execution_allowance", "net", "stress_net"):
        amounts[metric] += row[metric]
    amounts["wins"] += row["net"] > 0
    amounts["stress_wins"] += row["stress_net"] > 0


def study():
    census, census_hash = read("openlot_census_results.json.gz")
    inputs, prices_hash = read("openlot_census_prices.json.gz")
    opportunities = {}
    source_entries = 0
    for source in census["sources"].values():
        for period, block in source["blocks"].items():
            for event, demo, production in zip(
                block["events"], block["venues"]["demo"]["rows"],
                block["venues"]["production"]["rows"], strict=True,
            ):
                t = event["t"]
                assert t // 3600 == (t + 600) // 3600
                key = (period, event["s"], t, event["side"])
                matched = demo["status"] == production["status"] == "priced"
                assert opportunities.setdefault(key, matched) == matched
                source_entries += 1

    coverage = defaultdict(Counter)
    economics = defaultdict(lambda: defaultdict(Counter))
    recovery = defaultdict(Counter)
    for (period, coin, t, side), matched in sorted(opportunities.items()):
        group = (period, coin)
        coverage[group]["distinct_signed"] += 1
        if not matched:
            continue
        coverage[group]["matched_deadline"] += 1
        paths = {venue: complete_path(inputs, venue, coin, t, side) for venue in VENUES}
        for venue, path in paths.items():
            coverage[group][f"{venue}_complete"] += path is not None
        if any(path is None for path in paths.values()):
            continue
        coverage[group]["complete_both"] += 1
        for venue, path in paths.items():
            for minute in (5, 10):
                add_outcome(economics[group, venue], f"fixed_{minute}m", path[minute - 1])
            best_earlier = max(path[:9], key=lambda row: row["stress_net"])
            add_outcome(economics[group, venue], "best_earlier_hindsight", best_earlier)
        prior_win = all(path[9]["stress_net"] > 0 for path in paths.values())
        earlier = [all(path[minute]["stress_net"] > 0 for path in paths.values())
                   for minute in range(9)]
        recovery[group]["both_10m_positive"] += prior_win
        recovery[group]["both_5m_positive"] += earlier[4]
        recovery[group]["both_same_earlier_minute_positive"] += any(earlier)
        recovery[group]["both_same_earlier_minute_positive_when_10m_failed"] += any(earlier) and not prior_win

    protocol = (ROOT / "census_exit_room_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    return {
        "sha256": dict(protocol=sha256(protocol).hexdigest(), census=census_hash, prices=prices_hash),
        "original_source_entries": source_entries,
        "groups": [dict(period=key[0], coin=key[1], coverage=dict(counts), recovery=dict(recovery[key]),
                        venues={venue: economics[key, venue] for venue in VENUES})
                   for key, counts in sorted(coverage.items())],
        "account_orders": 0,
        "account_pnl": None,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = json.dumps(study(), default=str, indent=2) + "\n"
    if parser.parse_args().write:
        OUT.write_text(result, encoding="utf-8", newline="\n")
    if OUT.read_text(encoding="utf-8") != result:
        raise SystemExit("Saved exit-time results differ from replay")
    print("Exit-time replay matches saved evidence")
