"""Measure how much four-leg upside first requires more than one profitable leg."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import median
import gzip
import json

from move_budget import PERIODS, SYMBOLS, UNITS, utc


ROOT = Path(__file__).resolve().parent
FEE = D(".00059")
DRAG = D(".00030")
WITNESSES = (1, 3)
STRESS = D("1.5")


def dataset(path, counts):
    payload = path.read_bytes()
    tapes = json.loads(gzip.decompress(payload), parse_float=D)
    result = {}
    for name, block in tapes.items():
        month = PERIODS[name]
        first, end = (utc(f"2026-{month:02}-{day:02}") for day in (1, 16))
        book = {s: {r["time"]:r for r in block[s]} for s in SYMBOLS}
        coverage = Counter()
        detail = {qty: Counter() for qty in WITNESSES}
        leaders = Counter()
        distributions = defaultdict(list)
        for t in range(first, end - 600, 600):
            if t % 3600 == 0 or t // 3600 != (t + 600) // 3600:
                continue
            coverage["scheduled"] += 1
            endpoints = [(book[s].get(t), book[s].get(t+600)) for s in SYMBOLS]
            if any(a is None or b is None for a,b in endpoints):
                continue
            least = min(min(a["volume"], b["volume"]) for a,b in endpoints)
            if least <= 0:
                continue
            legs = {s: (D(str(UNITS[s])) * (b["open"]-a["open"]),
                        D(str(UNITS[s])) * (b["open"]+a["open"])*(FEE+DRAG))
                    for s,(a,b) in zip(SYMBOLS,endpoints)}
            for qty in WITNESSES:
                if least < qty:
                    continue
                c = detail[qty]
                c["priced"] += 1
                base = sum(abs(move)-cost for move,cost in legs.values())
                c["base_perfect_direction"] += base > 0
                costs = sum(cost*STRESS for move,cost in legs.values())
                signed = [move for move,cost in legs.values()]
                best_net = sum(map(abs,signed))-costs
                positive = [s for s,(move,cost) in legs.items() if abs(move)>cost*STRESS]
                c[f"positive_legs_{len(positive)}"] += 1
                c["stress_perfect_direction"] += best_net > 0
                c["stress_best_common_direction"] += abs(sum(signed)) > costs
                if best_net > 0 and len(positive) < 4:
                    c["stress_some_legs_net_negative"] += 1
                if best_net > 0 and qty == 3:
                    leaders[max(legs,key=lambda s:abs(legs[s][0])-legs[s][1]*STRESS)] += 1
                    winners = sum(sum(d*x for d,x in zip(side,signed)) > costs
                                  for side in product((-1,1),repeat=4))
                    distributions["positive_direction_assignments"].append(winners)
        old = counts["periods"][name]["counts"]
        assert detail[1]["priced"] == old["observed"]
        assert detail[1]["base_perfect_direction"] == old["positive_with_perfect_foresight"]
        result[name] = dict(scheduled=coverage["scheduled"], requirements=detail,
                            greatest_leg_surplus_on_positive_baskets=leaders,
                            median_profitable_direction_assignments=median(distributions["positive_direction_assignments"])
                            if leaders else None)
    return sha256(payload).hexdigest(), result


def run():
    old = json.loads((ROOT/"move-budget.json").read_bytes())
    files = {}
    periods = {}
    for name in ("delta-round2.json.gz", "delta-basket-repeat.json.gz"):
        fingerprint, part = dataset(ROOT/name, old)
        files[name] = fingerprint
        periods.update(part)
    return dict(inputs=files, periods=periods, account_orders=0,
                scope="fixed ten-minute traded opens, hindsight directions, no intrawindow funding or bracket")


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument("--write", action="store_true")
    text = json.dumps(run(), indent=2) + "\n"
    path = ROOT/"basket_surplus_room.json"
    if cli.parse_args().write:
        path.write_text(text, encoding="utf-8", newline="\n")
    assert text == path.read_text(encoding="utf-8")
    print(text)
