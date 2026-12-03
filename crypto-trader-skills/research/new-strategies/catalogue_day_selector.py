"""Join six registered catalogue transfers by clock and local decision date."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
INPUTS = {
    "2931": "tfo_release",
    "4181": "wick_return",
    "4530": "divergent_add",
    "4828": "reversal_price",
    "4994": "stack_reclaim",
    "5710": "band_excess",
}
VENUES = ("demo", "production")


def day(t):
    return datetime.fromtimestamp(t, IST).date().isoformat()


def stress(row):
    if row["status"] != "modeled":
        return None
    gross, fee, drag = (D(str(row[k])) for k in ("gross", "fee", "drag"))
    original = D(str(row["stress"]))
    assert abs(original - (gross - D("1.5") * (fee + drag))) < D("1e-10")
    return original


def scored_venue(policies):
    events = {}
    for label, arm in policies.items():
        events[label] = {row["t"]: stress(row["standalone"]) for row in arm["events"]}
        assert len(events[label]) == len(arm["events"])
        assert list(events[label]) == sorted(events[label])
    candidate = events["candidate"]
    assert all(candidate.keys() == rows.keys() for rows in events.values())
    matching = [t for t in candidate if all(rows[t] is not None for rows in events.values())]
    by_day = defaultdict(list)
    for t, value in candidate.items():
        by_day[day(t)].append(value)
    daily = {}
    for date, rows in by_day.items():
        priced = [value for value in rows if value is not None]
        daily[date] = dict(offered=len(rows), priced=len(priced), stress=sum(priced) if priced else None)

    known = [value for value in candidate.values() if value is not None]
    positive = {date: trial["stress"] for date, trial in daily.items()
                if trial["stress"] is not None and trial["stress"] > 0}
    total = sum(known) if known else None
    measured_days = sum(trial["priced"] > 0 for trial in daily.values())
    without = total - max(positive.values()) if positive and measured_days > 1 else None

    controls = {k: sum(series[t] for t in matching) if matching else None for k, series in events.items()}
    reasons = []
    if len(positive) < 2:
        reasons.append("fewer_than_two_positive_local_dates")
    if total is None or total <= 0:
        reasons.append("pooled_stress_not_positive")
    if without is None or without <= 0:
        reasons.append("does_not_survive_best_day_removal")
    if not candidate or len(known) != len(candidate):
        reasons.append("candidate_outcomes_incomplete")
    if not matching or len(matching) != len(candidate):
        reasons.append("matched_controls_incomplete")
    if not matching or any(controls["candidate"] <= value
                           for k, value in controls.items() if k != "candidate"):
        reasons.append("does_not_outperform_every_matched_control")

    s = policies["candidate"]["account"]
    return (dict(dates=daily, offers=len(candidate), priced=len(known),
                 positive_local_dates=sorted(positive), stress=total, stress_without_best_day=without,
                 matched_control_clocks=len(matching), matched_stress=controls,
                 chronological_terminal_net=s["terminal_net"], chronological_terminal_drawdown=s["terminal_dd"],
                 fails=reasons), candidate)


def build():
    families = {}
    wins = defaultdict(list)
    for family, name in INPUTS.items():
        path = ROOT / f"{name}_results.json.gz"
        source = json.loads(gzip.decompress(path.read_bytes()), parse_float=D)
        blocks = {}
        for label, block in source["blocks"].items():
            stats = {}
            raw = {}
            for venue in VENUES:
                policies = block["venues"][venue]["arms"] if family == "4828" else block["models"]["gated"][venue]
                stats[venue], raw[venue] = scored_venue(policies)
            assert raw["demo"].keys() == raw["production"].keys()
            shared = [t for t in raw["demo"] if all(raw[v][t] is not None for v in VENUES)]
            stats["paired"] = dict(
                priced=len(shared),
                stressed={v: sum(raw[v][t] for t in shared) if shared else None for v in VENUES},
                both_positive=[t for t in shared if all(raw[v][t] > 0 for v in VENUES)],
            )
            for t, value in raw["demo"].items():
                if value is not None and value > 0:
                    wins[t].append(family)
            blocks[label] = stats
        assert set(blocks) == {"july", "november"}
        families[family] = dict(file=path.name, sha256=sha256(path.read_bytes()).hexdigest(), blocks=blocks)

    ranked = []
    for family, values in families.items():
        july = values["blocks"]["july"]["demo"]
        if not july["fails"]:
            ranked.append((family, july["stress"]))
    ranked.sort(key=lambda item: (-item[1], item[0]))
    chosen = ranked[0][0] if ranked else None
    result = dict(
        families=families, native_positive_clocks=dict(sorted(wins.items())),
        native_positive_ist_dates=sorted({day(t) for t in wins}), july_nominee=chosen,
        november_match=None if chosen is None else not families[chosen]["blocks"]["november"]["demo"]["fails"],
        protocol_lf_sha256=sha256((ROOT / "catalogue_day_selector_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        actual_demo_orders=0, actual_account_pnl=None,
    )
    return json.dumps(result, indent=2, sort_keys=True, default=str).encode() + b"\n"


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    out = build()
    path = ROOT / "catalogue_day_selector_results.json.gz"
    if args.write:
        path.write_bytes(gzip.compress(out, mtime=0))
    assert gzip.decompress(path.read_bytes()) == out
    z = json.loads(out)
    print(f"Selected July family: {z['july_nominee']}, November result: {z['november_match']}")
    print(f"Native winning clocks: {len(z['native_positive_clocks'])}; dates: {z['native_positive_ist_dates']}")
