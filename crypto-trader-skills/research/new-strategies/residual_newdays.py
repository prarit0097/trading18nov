"""Prospectively specified retrospective Delta residual transmission test."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import median
import json

from collect import collect, utc
from next_regime import ASSETS, DAY, ROOT, engine, simulate
from replay import day, summarize
from round7_replay import deserialize, index

MONTHS = (("february", "2026-02-16", "2026-03-01"), ("march", "2026-03-16", "2026-04-01"))
PRIOR = ("delta-round1.json.gz", "delta-round2.json.gz", "delta-round3.json.gz",
         "delta-r3-extension.json.gz", "delta-basket-repeat.json.gz", "round6-delta.json.gz",
         "round7-delta.json.gz", "round9-delta.json.gz")
EARLY_STUDY = "round6-early-manifest.json"
REGISTERED = ROOT / "residual_newdays_enrollment.json"
DEFAULT = ROOT / "residual_newdays_capture.json.gz"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def register():
    excluded = defaultdict(set)
    for filename in PRIOR:
        for block in deserialize(ROOT / filename).values():
            for rows in block.values():
                for date in {day(row["time"]) for row in rows}:
                    excluded[date].add(filename)
    # The R6 early archive is locally cached; its three windows and warmup are
    # known even when a date had no returns. Exclude all their scheduled dates.
    for _, start, end in (("jan", "2026-01-01", "2026-01-16"), ("feb", "2026-02-01", "2026-02-16"),
                          ("mar", "2026-03-01", "2026-03-16")):
        for t in range(utc(start) - DAY, utc(end), DAY):
            excluded[day(t)].add(EARLY_STUDY)
    paths = [ROOT / n for n in (*PRIOR, EARLY_STUDY, "residual_newdays.py", "residual_newdays_protocol.md",
                                 "collect.py", "round7_replay.py", "next_regime.py", "basket_replay.py", "replay.py")]
    paths.extend((engine.PRODUCTS, engine.PROJECT / "crypto_skills/delta_plan.py"))
    dates = {}
    for name, start, end in MONTHS:
        dates[name] = {day(t): sorted(excluded[day(t)]) for t in range(utc(start), utc(end), DAY)}
    payload = dict(hashes={p.name: digest(p) for p in paths}, previous_sources_by_planned_date=dates)
    encoded = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if REGISTERED.exists() and REGISTERED.read_text(encoding="utf8") != encoded:
        raise ValueError("Registration changed; retain original registration")
    REGISTERED.write_text(encoded, encoding="utf8")


def propose(tapes, t, products):
    residual, history, notionals = {}, {}, {}
    for s in ASSETS:
        bars = [tapes[s].get(u) for u in range(t - 3900, t, 300)]
        marks = [tapes["MARK:" + s].get(u) for u in range(t - 3900, t, 300)]
        if any(b is None for b in (*bars, *marks)):
            return "missing_history", None
        active_basis = [log(b["close"] / m["close"]) for b, m in zip(bars[:-1], marks[:-1]) if b["volume"] > 0]
        if len(active_basis) < 8 or bars[-1]["volume"] <= 0:
            return "inactive_history", None
        residual[s] = log(bars[-1]["close"] / marks[-1]["close"]) - median(active_basis)
        history[s] = bars
        notionals[s] = bars[-1]["close"] * 3 * float(products[s]["contract_value"])
    if residual["BTCUSD"] * residual["ETHUSD"] <= 0:
        return "opposing_anchors", None
    common = (residual["BTCUSD"] + residual["ETHUSD"]) / 2
    forecast = {s: common - residual[s] for s in ASSETS}
    if any(v == 0 for v in forecast.values()):
        return "zero_forecast", None
    if sum(notionals[s] * abs(forecast[s]) for s in ASSETS) <= sum(notionals.values()) * .00267:
        return "below_cost", None
    return "signal", ({s: 1 if forecast[s] > 0 else -1 for s in ASSETS}, history)


def markout(tapes, t, signs, products):
    gross = defaultdict(float)
    costs = 0
    for s in ASSETS:
        first, last = [tapes["MARK:" + s].get(u) for u in (t, t + 600)]
        if first is None or last is None:
            return None
        units = float(products[s]["contract_value"]) * 3
        change = (last["open"] - first["open"]) * units
        gross["candidate"] += signs[s] * change
        gross["long"] += change
        costs += units * (first["open"] + last["open"]) * .00089
    return {k: v - costs for k, v in gross.items()}


def evaluate(raw, first, end, excluded, products):
    tapes, counts, cohorts = index(raw), Counter(), defaultdict(Counter)
    cash, busy, daily = engine.CASH, first, defaultdict(Decimal)
    settled, unknown, control, observed = [], [], [], []
    for t in range(first, end - 600, 300):
        if t % 3600 not in (300, 1200, 2100):
            continue
        counts["scheduled"] += 1
        if excluded.get(day(t)):
            counts["used_date_excluded"] += 1
            continue
        label, proposal = propose(tapes, t, products)
        counts[label] += 1
        partition = "first" if datetime.fromtimestamp(t, timezone.utc).day <= 23 else "second"
        cohorts[partition][label] += 1
        if proposal is None:
            continue
        sides, history = proposal
        observed.append(dict(t=t, sides=sides, mark=markout(tapes, t, sides, products)))
        if t < busy:
            counts["suspended"] += 1
            continue
        loss = max(Decimal(0), -daily[day(t + 19800)])
        status, row = simulate(tapes, t, products, history, sides, cash, loss)
        counts[status] += 1
        cohorts[partition][status] += 1
        if status in ("exit_unobservable", "entry_unobservable"):
            unknown.append(dict(status=status, entry=t, evidence=row))
            if status == "exit_unobservable":
                busy = end
        if status != "settled":
            continue
        alt, other = simulate(tapes, t, products, history, dict.fromkeys(ASSETS, 1), cash, loss)
        control.append(dict(t=t, status=alt, net=(other["gross"] - other["fee"] - other["drag"])
                            if alt == "settled" else None))
        for leg in row["legs"]:
            net = sum(Decimal(str(leg[k])) * m for k, m in (("gross", 1), ("fee", -1), ("drag", -1)))
            daily[day(leg["exit"] + 19800)] += net
            cash += net
        settled.append(row)
        busy = row["exit"]
    metrics = summarize(settled, first, end, attempts=24)
    paired = [r["net"] for r in control if r["status"] == "settled"]
    passes = (metrics["trades"] >= 30 and metrics["trading_days"] >= 10 and metrics["net_usd"] > 0
              and metrics["stress_net_usd"] > 0 and metrics["lower_day_bootstrap_mean_usd"] > 0
              and not unknown and len(paired) == len(settled) and metrics["net_usd"] > sum(paired))
    assert abs(float(cash - engine.CASH) - metrics["net_usd"]) < 1e-8
    complete_dates = sorted(set.intersection(*[{day(clock) for clock in tape if first <= clock < end
                                              and not excluded.get(day(clock))} for tape in tapes.values()]))
    return dict(counters=counts, chronological_parts=cohorts, metrics=metrics, passed=passes, observations=observed,
                baskets=settled, same_clock_long=control, unresolved=unknown, dates_with_all_streams=complete_dates)


def run(capture):
    registration = json.loads(REGISTERED.read_bytes())
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    register()
    raw = deserialize(capture)
    blocks = {name: evaluate(raw[name], utc(start), utc(end), registration["previous_sources_by_planned_date"][name],
                             products) for name, start, end in MONTHS}
    if not any(row["dates_with_all_streams"] for row in blocks.values()):
        blocks["reused_august"] = evaluate(deserialize(ROOT / "round7-delta.json.gz")["august"],
                                           utc("2026-08-01"), utc("2026-08-16"), {}, products)
    out = dict(capture_sha256=digest(capture), registration_sha256=digest(REGISTERED), blocks=blocks)
    (ROOT / "residual_newdays_results.json").write_text(json.dumps(out, separators=(",", ":"), allow_nan=False)
                                                       + "\n", encoding="utf8")
    for name, r in blocks.items():
        print(name, len(r["dates_with_all_streams"]), r["counters"], r["metrics"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["register", "collect", "score"])
    ap.add_argument("--capture", type=Path, default=DEFAULT)
    args = ap.parse_args()
    if args.action == "register":
        register()
    elif args.action == "collect":
        if not REGISTERED.exists():
            raise SystemExit("Register before collecting")
        collect(args.capture, MONTHS, (*ASSETS, *("MARK:" + s for s in ASSETS)))
    else:
        run(args.capture)
