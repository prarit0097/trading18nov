"""Test a pre-registered cash-market close displacement around the London fixing clock."""
from calendar import monthrange
from datetime import datetime
from decimal import Decimal as D
from zoneinfo import ZoneInfo
import argparse

from burst_absorption import PAIRS
from flow_learning import ROOT, CACHE, hashfile
from residual_forward import filehash
from seasonal_room import read, save
from spot_futures_flow import archive, evaluate

PREFIX = "london_fix"
SPEC = "7936cdbfb1e3131ea5db881a24a104aff421950e0401e8d17d0e638601369ace"
MONTHS = (5, 9, 10)
LONDON = ZoneInfo("Europe/London")
HURDLE = D(".00178")
RAW = CACHE.parent / "london-fix"


def displacement(bars, close):
    window = [bars.get(t) for t in range(close - 3600, close, 300)]
    if any(row is None or row[2] <= 0 for row in window):
        return None
    return 12 * window[-1][1] / sum(row[1] for row in window) - 1


def scan(month):
    venues = [("spot", pair) for pair in PAIRS[:2]] + [("um", pair) for pair in PAIRS]
    sources = {key: archive(*key, month) for key in venues}
    rows, offers = [], []
    for day in range(1, monthrange(2026, month)[1] + 1):
        for hour, group in ((15, "placebo"), (16, "fix")):
            close = int(datetime(2026, month, day, hour, tzinfo=LONDON).timestamp())
            entry = close + 300
            values = [displacement(sources["spot", pair][1], close) for pair in PAIRS[:2]]
            eligible = all(v is not None for v in values)
            side = 0
            if eligible and min(values) >= HURDLE:
                side = -1
            if eligible and max(values) <= -HURDLE:
                side = 1
            prices = []
            if side:
                if group == "fix":
                    offers.append((entry, side))
                for pair in PAIRS:
                    bars = sources["um", pair][1]
                    endpoints = [bars.get(t) for t in (entry, entry + 600)]
                    if all(row and row[2] > 0 for row in endpoints):
                        prices.append([str(row[0]) for row in endpoints])
            rows.append(dict(day=day, group=group, entry=entry, inputs_available=eligible,
                             displacement=[str(x) if x is not None else None for x in values],
                             side=side, prices=prices if len(prices) == 4 else None))
    path = ROOT / f"{PREFIX}_signals_{month:02}.json.gz"
    save(path, dict(protocol=SPEC, sources=[s[0] for s in sources.values()], rows=rows))
    return offers, hashfile(path)


def proxy(rows):
    groups = {}
    for group in ("fix", "placebo"):
        sample = [r for r in rows if r["group"] == group]
        arms = {}
        for name in ("candidate", "reverse", "long"):
            values = []
            for r in sample:
                if not r["prices"]:
                    continue
                side = {"candidate": r["side"], "reverse": -r["side"], "long": 1}[name]
                ratios = [D(b) / D(a) for a, b in r["prices"]]
                gross = sum(side * (k - 1) for k in ratios) * 2500
                cost = sum(1 + k for k in ratios) * D(".00089") * 2500
                values.append((r["day"], gross, gross-cost, gross-D("1.5")*cost))
            n = len(values)
            arms[name] = dict(n=n, base_wins=sum(x[2]>0 for x in values),
                              stress_wins=sum(x[3]>0 for x in values),
                              mean_bp=[str(sum(x[k] for x in values)/n) for k in (1,2,3)] if n else None,
                              extremes_base_days=[min(values,key=lambda x:x[2])[0],max(values,key=lambda x:x[2])[0]] if n else [])
        groups[group] = dict(dates=len(sample), available=sum(r["inputs_available"] for r in sample),
                             signals=sum(bool(r["side"]) for r in sample), arms=arms)
    return groups


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--signals-only", action="store_true")
    args = cli.parse_args()
    assert filehash(ROOT/"london_fix_protocol.md") == SPEC
    for month in MONTHS:
        offers, digest = scan(month)
        rows = read(ROOT / f"{PREFIX}_signals_{month:02}.json.gz")["rows"]
        result = proxy(rows)
        save(ROOT / f"{PREFIX}_proxy_{month:02}.json.gz",dict(source=digest, groups=result))
        print(month, {k: (v["signals"], v["arms"]["candidate"]) for k,v in result.items()},flush=True)
        if not args.signals_only:
            evaluate(month,offers,digest,prefix=PREFIX,protocol=SPEC,cache=RAW)
