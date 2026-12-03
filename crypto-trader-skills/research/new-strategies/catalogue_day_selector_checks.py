"""Rebuild the catalogue selector from archive rows with exact fractional costs."""
from collections import Counter
from fractions import Fraction as Q
import gzip
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from time import strftime, gmtime


ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()), parse_float=Q)


def close(a, b):
    if a is None or b is None:
        assert a is b
    else:
        assert abs(Q(a) - Q(b)) < Q("1e-9"), (a, b)


def values(arm):
    return {item["t"]: result(item["standalone"]) for item in arm["events"]}


def result(row):
    return (Q(row["gross"]) - Q(3, 2) * (Q(row["fee"]) + Q(row["drag"]))
            if row["status"] == "modeled" else None)


def local_date(t):
    return strftime("%Y-%m-%d", gmtime(t + 19800))


def check_policy(raw, actual):
    candidate = raw["candidate"]
    dates = {}
    for day, rows in groupby(sorted(candidate), key=local_date):
        events = [candidate[t] for t in rows]
        usable = [v for v in events if v is not None]
        dates[day] = (len(events), len(usable), sum(usable) if usable else None)
    assert dates.keys() == actual["dates"].keys()
    for date, (offered, usable, net) in dates.items():
        d = actual["dates"][date]
        assert (offered, usable) == (d["offered"], d["priced"])
        close(net, d["stress"])
    with_values = {d: net for d, (_, _, net) in dates.items() if net is not None}
    positive = [d for d in with_values if with_values[d] > 0]
    assert positive == actual["positive_local_dates"]
    assert sum(info[0] for info in dates.values()) == actual["offers"]
    assert sum(info[1] for info in dates.values()) == actual["priced"]
    total = sum(with_values.values()) if with_values else None
    close(total, actual["stress"])
    drop = None
    if positive and len(with_values) >= 2:
        drop = total - max(with_values[d] for d in positive)
    close(drop, actual["stress_without_best_day"])

    joined = set.intersection(*[{t for t, v in arm.items() if v is not None} for arm in raw.values()])
    assert len(joined) == actual["matched_control_clocks"]
    control = {mode: sum(rows[t] for t in joined) if joined else None for mode, rows in raw.items()}
    assert control.keys() == actual["matched_stress"].keys()
    for mode, net in control.items():
        close(net, actual["matched_stress"][mode])
    nominated = (
        len(positive) >= 2 and total > 0 and drop is not None and drop > 0
        and len(candidate) == len(joined)
        and all(control["candidate"] > v for mode, v in control.items() if mode != "candidate")
    )
    assert nominated == (not actual["fails"])
    return total if nominated else None


def verify():
    saved = read(ROOT / "catalogue_day_selector_results.json.gz")
    txt = (ROOT / "catalogue_day_selector_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(txt).hexdigest() == saved["protocol_lf_sha256"]
    assert saved["actual_demo_orders"] == 0 and saved["actual_account_pnl"] is None
    assert set(saved["families"]) == {"2931", "4181", "4530", "4828", "4994", "5710"}
    counts = Counter()
    wins = {}
    qualifiers = {}
    for family, entry in saved["families"].items():
        path = ROOT / entry["file"]
        assert sha256(path.read_bytes()).hexdigest() == entry["sha256"] and path.name.encode() in txt
        raw = read(path)
        for block, panel in raw["blocks"].items():
            comparison = entry["blocks"][block]
            native = {}
            for venue in ("demo", "production"):
                arms = (panel["models"]["gated"][venue] if "models" in panel else panel["venues"][venue]["arms"])
                input_rows = {k: values(v) for k, v in arms.items()}
                counts["compared_policy_offers"] += sum(len(v) for v in input_rows.values())
                native[venue] = input_rows["candidate"]
                a = comparison[venue]
                ranking = check_policy(input_rows, a)
                close(a["chronological_terminal_net"], arms["candidate"]["account"]["terminal_net"])
                close(a["chronological_terminal_drawdown"], arms["candidate"]["account"]["terminal_dd"])
                if venue == "demo":
                    qualifiers[family, block] = ranking
                    for t, v in native[venue].items():
                        if v is not None and v > 0:
                            wins.setdefault(str(t), []).append(family)
            jointly = {t for t, v in native["demo"].items() if v is not None}
            jointly &= {t for t, v in native["production"].items() if v is not None}
            both = sorted(t for t in jointly if min(native[v][t] for v in native) > 0)
            assert both == comparison["paired"]["both_positive"]
            assert len(jointly) == comparison["paired"]["priced"]
            counts["jointly_priced_family_clocks"] += len(jointly)
            for venue in native:
                close(sum(native[venue][t] for t in jointly) if jointly else None,
                      comparison["paired"]["stressed"][venue])

    assert wins == saved["native_positive_clocks"]
    assert sorted({local_date(int(t)) for t in wins}) == saved["native_positive_ist_dates"]
    possible = [(score, f) for (f, block), score in qualifiers.items() if block == "july" and score is not None]
    picked = min(possible, key=lambda r: (-r[0], r[1]))[1] if possible else None
    assert picked == saved["july_nominee"]
    assert (None if picked is None else qualifiers[picked, "november"] is not None) == saved["november_match"]
    print(f"Verified six catalogue families: {dict(counts)}, {len(wins)} native positive clocks.")


if __name__ == "__main__":
    verify()
