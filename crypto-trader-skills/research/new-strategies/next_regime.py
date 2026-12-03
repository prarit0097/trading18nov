"""Replay a four-market, prior-date clock recurrence hypothesis on sealed Delta candles."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import median
import json

import basket_replay as engine
from collect import utc
from replay import day, summarize
from round7_replay import deserialize, index

ROOT = Path(__file__).resolve().parent
DAY = 86400
ASSETS = engine.SYMBOLS
CAPTURES = {"early": "delta-round2.json.gz", "later": "delta-basket-repeat.json.gz"}


def past_return(prices, clock):
    left, right = prices.get(clock), prices.get(clock + 600)
    if left is None or right is None:
        return None
    return log(right["open"] / left["open"])


def signal(tapes, clock, products):
    signs, history = {}, {}
    predicted_gross = notional = 0.0
    for symbol in ASSETS:
        trade = tapes[symbol].get(clock - 300)
        if not trade or trade["volume"] <= 0:
            return "inactive_prior_trade", None
        prices = tapes["MARK:" + symbol]
        samples = []
        for lag in range(1, 5):
            prior = clock - lag * DAY
            center, early, late = [past_return(prices, prior + offset) for offset in (0, -1200, 1200)]
            if None in (center, early, late):
                return "incomplete_prior_mark_history", None
            samples.append(center - (early + late) / 2)
        expected = median(samples)
        side = 1 if expected > 0 else -1
        if sum(side * r > 0 for r in samples) < 3:
            return "insufficient_sign_agreement", None
        size = trade["close"] * 3 * float(products[symbol]["contract_value"])
        predicted_gross += size * abs(expected)
        notional += size
        signs[symbol], history[symbol] = side, [trade]
    if predicted_gross <= notional * 0.00267:
        return "below_stressed_cost", None
    return "signal", (signs, history)


def simulate(tapes, clock, products, history, signs, cash, loss):
    result = engine.plan(history, signs, clock, products, cash, loss)
    if result is None:
        return "planning_veto", {}
    orders, planned = result
    status, row = engine.close_basket(tapes, clock, orders, signs, products, cash, loss)
    if status == "settled":
        row["pretrade_reserve"] = planned
    return status, row


def run_block(raw, first, end, products):
    tapes = index(raw)
    counts, outcomes, missing, comparisons = Counter(), [], [], []
    cash, busy, daily = engine.CASH, first, defaultdict(Decimal)
    for clock in range(first, end - 600, 300):
        if clock % 3600 not in (300, 1200, 2100):
            continue
        counts["scheduled"] += 1
        label, proposal = signal(tapes, clock, products)
        counts[label] += 1
        if proposal is None:
            continue
        if clock < busy:
            counts["busy_or_suspended"] += 1
            continue
        signs, history = proposal
        loss = max(Decimal(0), -daily[day(clock + 19800)])
        status, row = simulate(tapes, clock, products, history, signs, cash, loss)
        counts[status] += 1
        if status in ("exit_unobservable", "entry_unobservable"):
            missing.append(dict(clock=clock, status=status, details=row))
            if status == "exit_unobservable":
                busy = end
        if status != "settled":
            continue
        benchmark, control = simulate(tapes, clock, products, history, dict.fromkeys(ASSETS, 1), cash, loss)
        comparisons.append(dict(clock=clock, status=benchmark, net_usd=(control["gross"] - control["fee"] -
                            control["drag"]) if benchmark == "settled" else None))
        for leg in row["legs"]:
            net = sum(Decimal(str(leg[k])) * m for k, m in (("gross", 1), ("fee", -1), ("drag", -1)))
            cash += net
            daily[day(leg["exit"] + 19800)] += net
        outcomes.append(row)
        busy = row["exit"]
    metrics = summarize(outcomes, first, end, attempts=23)
    assert abs(float(cash - engine.CASH) - metrics["net_usd"]) < 1e-8
    passed = (metrics["trades"] >= 30 and metrics["trading_days"] >= 10 and metrics["net_usd"] > 0
              and metrics["stress_net_usd"] > 0 and metrics["lower_day_bootstrap_mean_usd"] > 0 and not missing)
    return dict(counts=dict(counts), metrics=metrics, passed=passed, unresolved=missing,
                settled_candidate_same_clock_long=comparisons, baskets=outcomes)


def main():
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    paths = [ROOT / name for name in (*CAPTURES.values(), "next_regime_protocol.md", "next_regime.py",
             "basket_replay.py", "round7_replay.py", "replay.py", "collect.py")]
    paths.extend((engine.PRODUCTS, engine.PROJECT / "crypto_skills/delta_plan.py"))
    result = dict(hashes={p.name: sha256(p.read_bytes()).hexdigest() for p in paths}, blocks={})
    for stage, name in CAPTURES.items():
        raw = deserialize(ROOT / name)
        for month in sorted(raw, key=engine.PERIODS.get):
            first = utc(f"2026-{engine.PERIODS[month]:02}-01")
            result["blocks"][month] = dict(stage=stage, **run_block(raw[month], first, first + 15 * DAY, products))
    (ROOT / "next_regime_results.json").write_text(json.dumps(result, separators=(",", ":"), allow_nan=False)
                                                   + "\n", encoding="utf8")
    for name, block in result["blocks"].items():
        print(name, block["counts"], block["metrics"])


if __name__ == "__main__":
    main()
