"""Audit four-coin operational reachability on the original depth stream."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations, product
from hashlib import sha256
import gzip
import json

from aligned_pair_checks import provider_bounds
from roster_books_ioc import cap_budget
from sweep_depletion import F, T, ROOT, FIVE, FIX, at, public_checks, read

OUT = ROOT / "sweep_depth_operational_room.json.gz"


def replay_segments(segments, stop):
    source = read(F / "source.json")
    listing = read(F / "products.json")["products"]
    raw = (F / "native.jsonl").read_bytes()
    # Limit replay to a fixed receipt cutoff and pin the exact bytes read up to it.
    rows = []
    fingerprint = sha256()
    crossed = False
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n"):
            break
        row = json.loads(line)
        if row["wall_ms"] > stop:
            crossed = True
            break
        rows.append(row)
        fingerprint.update(line)
    assert crossed and [q["sequence"] for q in rows] == list(range(len(rows)))
    assert all(a["wall_ms"] <= b["wall_ms"] and a["mono_us"] <= b["mono_us"]
               for a, b in zip(rows, rows[1:]))

    result = {}
    for key, start, end, probes in segments:
        counts = Counter()
        scores = []
        for second in range(start, end):
            bounds = None
            for obs in reversed(probes):
                try:
                    bounds = [float(v) for v in provider_bounds(obs, source["reference"], second, True)]
                except AssertionError:
                    continue
                if bounds:
                    break
            if not bounds:
                counts["no_prior_calibration"] += 1
                continue
            phase = at(second, rows, FIVE, bounds)
            books = [s for s in FIVE if not phase[s]["books_errors"]]
            marks = [s for s in books if not phase[s]["marks_errors"]]
            checked = public_checks(phase, listing)
            by_direction = {
                s: [sign for sign in (-1, 1) if not checked[s][str(sign)]["reasons"]] for s in marks
            }
            available = [s for s, signs in by_direction.items() if signs]
            fixed, any_roster = False, False
            for ss in combinations(available, 4):
                possible = any(cap_budget(ss, dict(zip(ss, signs)), checked, listing)
                               for signs in product(*(by_direction[s] for s in ss)))
                any_roster |= possible
                fixed |= possible and set(ss) == set(FIX)
            counts["calibrated"] += 1
            counts["four_books"] += len(books) >= 4
            counts["four_books_and_marks"] += len(marks) >= 4
            counts["four_ioc_legs"] += len(available) >= 4
            counts["flexible_risk_feasible"] += any_roster
            counts["fixed_risk_feasible"] += fixed
            scores.append(dict(second=second, books=books, marks=marks, admissible_directions=by_direction,
                               fixed=fixed, any_roster=any_roster, bounds=bounds))
        assert counts["calibrated"] + counts["no_prior_calibration"] == end - start
        result[str(key)] = dict(counts=dict(counts), snapshots=scores)
    return dict(protocol=source["protocol"], source_records=len(rows), source_last_wall_ms=rows[-1]["wall_ms"],
                cutoff_ms=stop, source_prefix_sha256=fingerprint.hexdigest(), windows=result, orders=0,
                limitation="Quote and modeled risk feasibility, before a strategy signal and without an entry fill")


def collect():
    segments = [(t, t - 75, t + 31, [read(F / f"probe-{t + dx}.json") for dx in (-70, -10, 0)])
                for t in T]
    return replay_segments(segments, (T[-1] + 35) * 1000)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    data = collect()
    content = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if args.write:
        OUT.write_bytes(gzip.compress(content, mtime=0))
    assert json.loads(gzip.decompress(OUT.read_bytes())) == data
    print(sha256(OUT.read_bytes()).hexdigest())
    for slot, report in data["windows"].items():
        print(slot, report["counts"])
