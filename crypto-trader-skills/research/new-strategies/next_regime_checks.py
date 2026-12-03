"""Audit each settled basket using only pre-decision inputs and recomputed leg cash flows."""
from collections import Counter
from hashlib import sha256
from math import isclose
import json

from next_regime import ASSETS, CAPTURES, ROOT, engine, signal
from round7_replay import deserialize, index


def verify():
    results = json.loads((ROOT / "next_regime_results.json").read_bytes())
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    assert all(sha256((ROOT / name).read_bytes()).hexdigest() == digest
               for name, digest in results["hashes"].items() if (ROOT / name).exists())
    totals = Counter()
    for stage, filename in CAPTURES.items():
        archive = deserialize(ROOT / filename)
        for month, raw in archive.items():
            tapes = index(raw)
            block = results["blocks"][month]
            assert block["stage"] == stage
            cash = float(engine.CASH)
            latest_exit = 0
            net_sum = comparator = 0.0
            for row, matched in zip(block["baskets"], block["settled_candidate_same_clock_long"], strict=True):
                entry = row["entry"]
                prior = {symbol: {t: bar for t, bar in tape.items() if t < entry} for symbol, tape in tapes.items()}
                label, (sides, _) = signal(prior, entry, products)
                assert label == "signal" and latest_exit <= entry
                assert matched["clock"] == entry
                if matched["status"] == "settled":
                    totals["paired"] += 1
                    comparator += matched["net_usd"]
                latest_exit = row["exit"]
                assert len(row["legs"]) == 4 and {leg["symbol"] for leg in row["legs"]} == set(ASSETS)
                assert row["opening_reserve"]["margin"] <= cash * 0.8 + 1e-8
                assert row["pretrade_reserve"]["margin"] <= cash * 0.8 + 1e-8
                for leg in row["legs"]:
                    symbol = leg["symbol"]
                    quantity = 3 * float(products[symbol]["contract_value"])
                    assert leg["entry"] == entry and sides[symbol] == leg["side"] and leg["quantity"] == quantity
                    assert leg["entry_price"] == tapes[symbol][entry]["open"]
                    assert entry <= leg["exit"] <= entry + 600 and entry // 3600 == leg["exit"] // 3600
                    gross = (leg["exit_price"] - leg["entry_price"]) * sides[symbol] * quantity
                    turnover = (leg["exit_price"] + leg["entry_price"]) * quantity
                    for key, val in (("gross", gross), ("fee", turnover * .00059), ("drag", turnover * .0003)):
                        assert isclose(val, leg[key], abs_tol=1e-8)
                    net = gross - turnover * .00089
                    net_sum += net
                    cash += net
                    totals["legs"] += 1
                totals["settled"] += 1
            assert isclose(net_sum, block["metrics"]["net_usd"], abs_tol=1e-8)
            assert len(block["baskets"]) == block["metrics"]["trades"]
            if block["unresolved"]:
                for unknown in block["unresolved"]:
                    if unknown["status"] == "exit_unobservable":
                        assert all(row["entry"] < unknown["clock"] for row in block["baskets"])
            print(month, "same-clock long net", round(comparator, 8), "known paired", sum(
                x["status"] == "settled" for x in block["settled_candidate_same_clock_long"]))
            totals["signals"] += block["counts"].get("signal", 0)
            totals["unresolved"] += len(block["unresolved"])
    print("audited", dict(totals))


if __name__ == "__main__":
    verify()
