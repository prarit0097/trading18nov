"""Describe fixed passive extension outcomes; use only the saved public evidence."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median

HORIZONS = (1, 5, 10)


def last_print(tape, time):
    bar = tape.get(time)
    return bar["close"] if bar and bar["volume"] > 0 else None


def markouts(tape, entry, side, price):
    pre = last_print(tape, entry - 60)
    # At the +1m boundary the completed candle starts at the assumed fill
    # minute. The true time within the minute and the quote depth are unknown.
    return {
        "improvement": side * (pre / price - 1) * 10000 if pre else None,
        **{str(h): side * (p / price - 1) * 10000 if p else None
           for h in HORIZONS for p in (last_print(tape, entry + (h - 1) * 60),)}
    }


def drift(tape, entry, side):
    one, ten = (last_print(tape, entry + h * 60) for h in (0, 9))
    return side * (ten / one - 1) * 10000 if one and ten else None


def stats(values):
    observations = [v for v in values if v is not None]
    return {"n": len(observations), "mean": round(mean(observations), 3),
            "median": round(median(observations), 3),
            "positive": sum(x > 0 for x in observations)} if observations else {"n": 0}


def account(rows):
    gross, fee, drag = (sum(r[k] for r in rows) for k in ("gross", "fee", "drag"))
    return {"count": len(rows), "gross": round(gross, 6), "fees": round(fee, 6),
            "exit_drag": round(drag, 6), "net": round(gross - fee - drag, 6),
            "gross_wins": sum(r["gross"] > 0 for r in rows),
            "net_wins": sum(r["gross"] > r["fee"] + r["drag"] for r in rows),
            "hold_minutes": stats((r["exit"] - r["entry"]) / 60 for r in rows)}


def summarize(rows):
    common = [r for r in rows if all(v is not None for v in r["marks"].values())]
    matched = [r for r in rows if r["neighbor_drift"] is not None]
    return dict(pnl=account(rows), horizons={h: stats(r["marks"][h] for r in rows)
                                             for h in ("improvement", "1", "5", "10")},
                common={h: stats(r["marks"][h] for r in common)
                        for h in ("improvement", "1", "5", "10")},
                neighbors=dict(actual=stats(r["drift"] for r in matched),
                               control=stats(r["neighbor_drift"] for r in matched),
                               difference=stats(r["drift"] - r["neighbor_drift"] for r in matched)))


def calculate(tape_path, results_path):
    evidence = json.loads(results_path.read_bytes())
    raw = tape_path.read_bytes()
    if sha256(raw).hexdigest() != evidence["source"]["sha256"]:
        raise ValueError("Tape hash differs from the recorded extension.")
    source = json.loads(gzip.decompress(raw))
    rows, unresolved = [], []
    for label, block in evidence["blocks"].items():
        tapes = {s: {r["time"]: r for r in series} for s, series in source[label].items()}
        for trade in block["unresolved_exit_observations"]:
            unresolved.append(markouts(tapes[trade["symbol"]], trade["entry"], trade["side"], trade["limit"]))
        for name, rule in block["rules"].items():
            expected = account(rule["fills"])
            assert (expected["count"] == rule["summary"]["trades"]
                    and expected["net_wins"] == rule["summary"]["wins"]
                    and abs(expected["net"] - rule["summary"]["net_usd"]) < 0.000001)
            for f in rule["fills"]:
                tape, t, side = tapes[f["symbol"]], f["entry"], f["side"]
                m = markouts(tape, t, side, f["entry_price"])
                actual = drift(tape, t, side)
                # Same instrument, side and UTC minute on both adjacent dates.
                # Exclude warm-up controls. Both neighbors must be observable.
                day = datetime.fromtimestamp(t, timezone.utc).date()
                valid = (day - timedelta(days=1)).isoformat() in block["coverage_by_utc_day"]
                valid &= (day + timedelta(days=1)).isoformat() in block["coverage_by_utc_day"]
                controls = [drift(tape, t + d * 86400, side) for d in (-1, 1)]
                control = mean(controls) if valid and actual is not None and None not in controls else None
                fill_bar = tape[t]
                rows.append(dict(f, name=name, period=label, marks=m, drift=actual,
                                 neighbor_drift=control,
                                 fill_range=(fill_bar["high"] - fill_bar["low"]) / f["entry_price"]))
    combined = summarize(rows)
    largest = max((r for r in rows if r["marks"]["10"] is not None),
                  key=lambda r: abs(r["marks"]["10"]))
    h10 = [r["marks"]["10"] for r in rows if r["marks"]["10"] is not None]
    extremes = {"abs_markout_gt_100_percent": sum(abs(x) > 10000 for x in h10),
                "largest_event": {k: largest[k] for k in ("period", "name", "symbol", "entry",
                                                          "entry_price", "exit_price", "side")},
                "largest_10m_bps": largest["marks"]["10"],
                "fill_minute_range_over_10pct": account([r for r in rows if r["fill_range"] > .1]),
                "fill_minute_range_at_most_10pct": account([r for r in rows if r["fill_range"] <= .1]),
                "wide_by_period_and_rule": {}}
    for name in sorted({r["name"] for r in rows}):
        extremes["wide_by_period_and_rule"][name] = {
            period: account([r for r in rows if r["name"] == name and
                             r["period"] == period and r["fill_range"] > .1])
            for period in sorted({r["period"] for r in rows})
            if any(r["name"] == name and r["period"] == period and r["fill_range"] > .1 for r in rows)
        }
    # Absolute level markouts on shared decisions can vary with the quote
    # algorithm. The after-fill-minute drift depends only on event time/side.
    unique = {(r["symbol"], r["side"], r["entry"]): r for r in rows}
    by = {}
    for field in ("period", "name", "symbol", "reason"):
        batches = defaultdict(list)
        for r in rows:
            batches[r[field]].append(r)
        by[field] = {k: summarize(x) for k, x in batches.items()}
    return {"all": combined, "by": by, "unique_events": len(unique), "tail": extremes,
            "unique_neighbors": summarize(list(unique.values()))["neighbors"],
            "unresolved": {h: stats(m[h] for m in unresolved) for h in ("improvement", "1", "5", "10")},
            "hold_minutes": dict(sorted(Counter((r["exit"]-r["entry"])//60 for r in rows).items()))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tape", type=Path)
    parser.add_argument("--results", type=Path, default=Path(__file__).with_name("passive_extension.json"))
    args = parser.parse_args()
    print(json.dumps(calculate(args.tape, args.results), indent=2, allow_nan=False))
