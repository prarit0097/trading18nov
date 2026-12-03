"""Assess all preregistered direction forecasts on common mark-price endpoints."""
from collections import Counter
import json
from hashlib import sha256

from collect import utc
from next_regime import ASSETS, CAPTURES, DAY, ROOT, engine, signal
from round7_replay import deserialize, index


def measure():
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    results = json.loads((ROOT / "next_regime_results.json").read_bytes())
    report = {}
    for filename in CAPTURES.values():
        for month, raw in deserialize(ROOT / filename).items():
            tapes = index(raw)
            start = utc(f"2026-{engine.PERIODS[month]:02}-01")
            totals = Counter()
            sums = Counter()
            for clock in range(start, start + 15 * DAY - 600, 300):
                if clock % 3600 not in (300, 1200, 2100):
                    continue
                label, proposal = signal(tapes, clock, products)
                if label != "signal":
                    continue
                totals["signals"] += 1
                signs, _ = proposal
                endpoints = {symbol: [tapes["MARK:" + symbol].get(clock + delay)
                                      for delay in (0, 600)] for symbol in ASSETS}
                if any(a is None or b is None for a, b in endpoints.values()):
                    totals["missing_endpoints"] += 1
                    continue
                totals["complete"] += 1
                gross, turnover = {}, 0
                for symbol, (first, last) in endpoints.items():
                    units = float(products[symbol]["contract_value"]) * 3
                    gross[symbol] = units * (last["open"] - first["open"])
                    turnover += units * (last["open"] + first["open"])
                for name, dirs in (("candidate", signs), ("all_long", dict.fromkeys(ASSETS, 1))):
                    pnl = sum(dirs[s] * gross[s] for s in ASSETS)
                    net = pnl - turnover * .00089
                    totals[name + "_above_cost"] += net > 0
                    sums[name + "_gross"] += pnl
                    sums[name + "_less_cost"] += net
            assert totals["signals"] == results["blocks"][month]["counts"].get("signal", 0)
            report[month] = dict(counts=totals, usd=sums)
    path = ROOT / "next_regime_results.json"
    result = dict(frozen_replay_sha256=sha256(path.read_bytes()).hexdigest(), blocks=report)
    (ROOT / "next_regime_markouts.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    for month, row in report.items():
        print(month, row["counts"], row["usd"])


if __name__ == "__main__":
    measure()
