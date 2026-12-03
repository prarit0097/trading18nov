"""Recompute signal chronology, fill economics, quantities, cash and markouts."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from math import isclose
from pathlib import Path
import json

from residual_newdays import ASSETS, DEFAULT, ROOT, digest, engine, propose
from round7_replay import deserialize, index


def close(x, y):
    assert isclose(x, y, rel_tol=1e-9, abs_tol=1e-8), (x, y)


def run(capture):
    results = json.loads((ROOT / "residual_newdays_results.json").read_bytes())
    registered = json.loads((ROOT / "residual_newdays_enrollment.json").read_bytes())
    assert digest(capture) == results["capture_sha256"]
    assert digest(ROOT / "residual_newdays_enrollment.json") == results["registration_sha256"]
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    raw = deserialize(capture)
    for name, block in results["blocks"].items():
        rows = (deserialize(ROOT / "round7-delta.json.gz")["august"] if name == "reused_august" else raw[name])
        tapes = index(rows)
        # Recompute minimum required history, deliberately omit all forward bars.
        marks_above = Counter()
        for obs in block["observations"]:
            t = obs["t"]
            dated = datetime.fromtimestamp(t, timezone.utc).date().isoformat()
            assert not registered["previous_sources_by_planned_date"].get(name, {}).get(dated)
            lagged = {s: {stamp: tape[stamp] for stamp in range(t - 3900, t, 300) if stamp in tape}
                      for s, tape in tapes.items()}
            label, (sides, _) = propose(lagged, t, products)
            assert label == "signal" and sides == obs["sides"]
            prices = {s: [tapes["MARK:" + s].get(stamp) for stamp in (t, t + 600)] for s in ASSETS}
            if any(a is None or b is None for a, b in prices.values()):
                assert obs["mark"] is None
                continue
            for action in ("candidate", "long"):
                net = Decimal(0)
                for s, (a, b) in prices.items():
                    first, last = Decimal(str(a["open"])), Decimal(str(b["open"]))
                    direction = sides[s] if action == "candidate" else 1
                    net += ((last - first) * direction - (first + last) * Decimal(".00089")) * 3 * Decimal(
                        products[s]["contract_value"])
                close(float(net), obs["mark"][action])
                marks_above[action] += net > 0
        cash = 136.80
        gross = fees = drag = 0.
        latest = 0
        wins = 0
        for row, control in zip(block["baskets"], block["same_clock_long"], strict=True):
            assert row["entry"] >= latest and control["t"] == row["entry"]
            assert row["pretrade_reserve"]["margin"] <= cash * .8 + 1e-8
            assert row["opening_reserve"]["margin"] <= cash * .8 + 1e-8
            assert len(row["legs"]) == 4 and set(leg["symbol"] for leg in row["legs"]) == set(ASSETS)
            latest = row["exit"]
            basket = 0.
            for leg in row["legs"]:
                t, s = leg["entry"], leg["symbol"]
                assert t == row["entry"] and leg["exit"] <= t + 600 and t // 3600 == leg["exit"] // 3600
                first, last = leg["entry_price"], leg["exit_price"]
                close(first, tapes[s][t]["open"])
                size = 3 * float(products[s]["contract_value"])
                close(size, leg["quantity"])
                gain, turn = (last - first) * size * leg["side"], (last + first) * size
                for k, expected in (("gross", gain), ("fee", turn * .00059), ("drag", turn * .00030)):
                    close(expected, leg[k])
                gross += gain
                fees += turn * .00059
                drag += turn * .00030
                basket += gain - turn * .00089
            cash += basket
            wins += basket > 0
        m = block["metrics"]
        close(gross, m["gross_usd"])
        close(fees, m["fees_usd"])
        close(drag, m["drag_usd"])
        close(cash - 136.8, m["net_usd"])
        close(gross - 1.5 * (fees + drag), m["stress_net_usd"])
        assert wins == m["wins"] and len(block["baskets"]) == m["trades"]
        for unknown in block["unresolved"]:
            if unknown["status"] == "exit_unobservable":
                assert all(b["entry"] < unknown["entry"] for b in block["baskets"])
        print(name, "forecast checks", len(block["observations"]), "fully priced", m["trades"],
              "mark endpoint candidate/long above cost", dict(marks_above))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", type=Path, default=DEFAULT)
    run(parser.parse_args().capture)
