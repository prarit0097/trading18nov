"""Independently verify the market-runs historical verdict at every registered clock."""
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from statistics import mean
import gzip
import json


ROOT = Path(__file__).resolve().parent
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
CONTRACTS = tuple(map(Fraction, (".003", ".03", "3", "3")))
REGIMES = ("persistent", "alternating")


def read(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()), parse_float=Fraction)


@lru_cache(None)
def paths(up, down, last=0):
    """Count paths by prefixing either sign, holding remaining counts fixed."""
    if up + down == 0:
        return Counter({0: 1})
    counts = Counter()
    for sign, available in ((1, up), (-1, down)):
        if available:
            child = paths(up - (sign == 1), down - (sign == -1), sign)
            for runs, n in child.items():
                counts[runs + (last != sign)] += n
    return counts


def prices(data, timestamp, field):
    candles = [data["MARK:" + c].get(timestamp) for c in SYMBOLS]
    if all(candles):
        return tuple(Fraction(c[field]) for c in candles)
    return None


def label(t, tape):
    history = [prices(tape, tm, "close") for tm in range(t - 7800, t - 599, 300)]
    if not all(history) or min(min(p) for p in history) <= 0:
        return "missing_marks", None, None, None
    returns = [sum(q / p - 1 for p, q in zip(a, b)) for a, b in zip(history, history[1:])]
    signs = [1 if r > 0 else -1 for r in returns if r]
    up, down = signs.count(1), signs.count(-1)
    if min(up, down) < 2:
        return "single_sign", None, None, None
    runs = 1 + sum(a != b for a, b in zip(signs, signs[1:]))
    distribution = paths(up, down)
    mass = sum(distribution.values())
    lower = sum(n for k, n in distribution.items() if k <= runs)
    upper = sum(n for k, n in distribution.items() if k >= runs)
    summary = dict(up=up, down=down, runs=runs, lower=lower, upper=upper, paths=mass, last=signs[-1])
    if 40 * lower <= mass:
        return "persistent", signs[-1], history[-1], summary
    if 40 * upper <= mass:
        return "alternating", -signs[-1], history[-1], summary
    return "ordinary_runs", None, None, summary


def verify():
    outcome = read("market_runs_results.json.gz")
    datasets = {
        "august": read("round7-delta.json.gz")["august"],
        **read("delta-basket-repeat.json.gz"),
    }
    # Recreate the public time index without importing the candidate.
    from round7_replay import index

    previous = {name: {} for name in REGIMES}
    for name in ("august", "october", "november"):
        tape = index(datasets[name])
        records = outcome["blocks"][name]["records"]
        assert len(records) == 1080 and len({r["t"] for r in records}) == 1080
        assert [r["t"] for r in records] == sorted(r["t"] for r in records)
        assert all(r["t"] % 3600 in (300, 1200, 2100) for r in records)
        daily = defaultdict(list)
        day = records[0]["t"] // 86400
        admissions = Counter()
        for row in records:
            t = row["t"]
            if t // 86400 != day:
                for regime, moves in daily.items():
                    previous[regime][day] = tuple(map(mean, zip(*moves)))
                daily.clear()
                day = t // 86400
            stage, sign, last, counts = label(t, tape)
            assert row["stage"] == stage, (t, row["stage"], stage)
            if counts:
                assert all(row[k] == v for k, v in counts.items())
            gate = "no_regime"
            if sign:
                assert row["side"] == sign
                past = previous[stage]
                gate = "insufficient_prior_dates"
                if len(past) >= 3:
                    est = tuple(map(mean, zip(*past.values())))
                    target = [p * (1 + sign * v) for p, v in zip(last, est)]
                    gross = sum(q * p * v for q, p, v in zip(CONTRACTS, last, est))
                    cost = Fraction(".001335") * sum(q * (p + b) for q, p, b in zip(CONTRACTS, last, target))
                    gate = "signal" if min(target) > 0 and gross > cost else "below_cost"
                    assert abs(gross - row["expected_move"]) < Fraction("1e-10")
                    assert abs(cost - row["stressed_turn_cost"]) < Fraction("1e-10")
                a, b = (prices(tape, t + offset, "open") for offset in (0, 600))
                if a and b:
                    turnover = sum(q * (x + y) for q, x, y in zip(CONTRACTS, a, b))
                    delta = sum(q * (y - x) for q, x, y in zip(CONTRACTS, a, b))
                    fee, drag = turnover * Fraction(".00059"), turnover * Fraction(".00030")
                    for arm, direction in (("candidate", sign), ("reverse", -sign), ("long", 1)):
                        gross = delta * direction
                        expected = dict(gross=gross, fee=fee, drag=drag, net=gross-fee-drag,
                                        stress=gross - Fraction("1.5") * (fee + drag))
                        assert all(abs(value - row["markout"][arm][key]) < Fraction("1e-10")
                                   for key, value in expected.items())
                    daily[stage].append(tuple(sign * (y / x - 1) for x, y in zip(a, b)))
            assert row["admission"] == gate, (t, row["admission"], gate)
            admissions[gate] += 1
        for regime, moves in daily.items():
            previous[regime][day] = tuple(map(mean, zip(*moves)))
        print(name, dict(admissions))


if __name__ == "__main__":
    verify()
