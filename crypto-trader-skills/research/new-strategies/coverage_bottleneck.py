"""Attribute two seconds of four-book eligibility to individual coins and shared clocks."""
from argparse import ArgumentParser
from bisect import bisect_left
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from book_transport_audit import DECEMBER_2, DECEMBER_3, SOURCE, candidate_run
from book_wait import top
from executable_ceiling import SYMBOLS, micros
from passive_print_audit import Archive


HERE = Path(__file__).resolve().parent
MODES = {"strict": 0, "bounded_clock_difference": 100_000}
GRID_MS = list(range(0, 2001, 100))
ALL = (1 << len(SYMBOLS)) - 1


def tally(rows, mode):
    coins = {s: dict(individual_pass=0, shared_without_coin=0, sole_coin_never_passed=0,
                     checks_by_reason=Counter()) for s in SYMBOLS}
    counts = Counter(dict(observed=0, shared=0, all_individually=0, timing_only=0))
    for row in rows:
        if mode not in row:
            continue
        values = [int(v, 16) for v in row[mode]["eligibility"]]
        assert len(values) == len(GRID_MS)
        counts["observed"] += 1
        union = 0
        for value in values:
            union |= value
        shared = ALL in values
        counts["shared"] += shared
        counts["all_individually"] += union == ALL
        counts["timing_only"] += union == ALL and not shared
        for i, symbol in enumerate(SYMBOLS):
            mask = 1 << i
            coin = coins[symbol]
            coin["individual_pass"] += bool(union & mask)
            coin["shared_without_coin"] += any((v | mask) == ALL for v in values)
            coin["sole_coin_never_passed"] += union == ALL ^ mask
            issues = row[mode]["issues"][symbol]
            assert len(values) == sum(bool(v & mask) for v in values) + sum(issues.values())
            coin["checks_by_reason"].update(issues)
    return dict(counts=counts, coins=coins)


def build():
    prior_bytes = (HERE / "book_wait_results.json").read_bytes()
    prior = json.loads(prior_bytes)
    result = dict(reference_sha256=sha256(prior_bytes).hexdigest(), symbol_bit_order=SYMBOLS,
                  grid_ms=GRID_MS, windows={})
    for name, folder in (("original", DECEMBER_2), ("replication", DECEMBER_3)):
        archives, rows = {}, []
        reference = prior[name]
        assert sha256((folder/"schedule.json").read_bytes()).hexdigest() == reference["schedule_hash"]
        for prev in reference["rows"]:
            slot = prev["slot"]
            buf = (folder/f"{slot}.json").read_bytes()
            assert sha256(buf).hexdigest() == prev["receipt_sha256"]
            receipt = json.loads(buf)
            row = dict(slot=slot, receipt_sha256=prev["receipt_sha256"])
            rows.append(row)
            if "clock_us" not in prev:
                row["status"] = prev["status"]
                continue
            clock = micros(receipt["observed_at"])
            assert receipt["slot"] == slot and clock == prev["clock_us"]
            row.update(clock_us=clock, utc=prev["utc"], signal=bool(prev["direction"]))
            directory = candidate_run(folder, slot)
            if directory not in archives:
                status = json.loads((directory/"status.json").read_bytes())
                assert status["source"] == SOURCE and status["terminal"] == "duration_reached"
                archive = Archive(directory)
                assert archive.chunks == reference["native_sources"][directory.name]
                archives[directory] = archive
            for mode, tolerance in MODES.items():
                values = []
                issues = {s: Counter() for s in SYMBOLS}
                signal_timing = {s: [] for s in SYMBOLS}
                for ms in GRID_MS:
                    bits = 0
                    now = clock + ms*1000
                    for i, symbol in enumerate(SYMBOLS):
                        tape = archives[directory]
                        quote, reason = top(tape, symbol, now, tolerance)
                        if quote:
                            bits |= 1 << i
                        else:
                            issues[symbol][reason] += 1
                        if row["signal"] and mode == "strict" and reason == "timestamp_order":
                            index = bisect_left(tape.book_times[symbol], now//1000*1000)-1
                            assert index >= 0
                            received, updated, published = tape.books[symbol][index][:3]
                            signal_timing[symbol].append([ms, received, updated, published])
                    values.append(bits)
                first = GRID_MS[values.index(ALL)] if ALL in values else None
                assert first == prev[mode]["first_delay_ms"]
                row[mode] = dict(eligibility="".join(format(v, "x") for v in values), issues=issues)
                if row["signal"] and mode == "strict":
                    row["timestamp_failures_wait_ms_receipt_update_publish_us"] = signal_timing
                if row["signal"]:
                    # Resolve phase aliasing between 100 ms sampling and new book messages.
                    phases = []
                    for offset in range(2001):
                        when = clock + offset*1000
                        mask = 0
                        for i, symbol in enumerate(SYMBOLS):
                            if top(tape, symbol, when, tolerance)[0]:
                                mask |= 1 << i
                        phases.append(mask)
                    assert phases[::100] == values
                    joint = [i for i, mask in enumerate(phases) if mask == ALL]
                    activation = None
                    if joint:
                        activation = {s:top(tape,s,clock+(joint[0]+250)*1000,tolerance)[1]
                                      for s in SYMBOLS}
                    row[mode]["signal_1ms_sensitivity"] = dict(
                        offsets_checked=len(phases), shared_milliseconds=len(joint),
                        first_shared_delay_ms=min(joint, default=None),
                        last_shared_delay_ms=max(joint, default=None),
                        first_activation_errors=activation,
                        individual_milliseconds={s:sum(bool(mask & (1 << i)) for mask in phases)
                                                 for i,s in enumerate(SYMBOLS)})
        result["windows"][name] = dict(rows=rows, summaries={m:tally(rows, m) for m in MODES})
    return json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n"


if __name__ == "__main__":
    arg = ArgumentParser()
    arg.add_argument("--write", action="store_true")
    args = arg.parse_args()
    target = HERE/"coverage_bottleneck_results.json"
    actual = build()
    if args.write:
        target.write_text(actual, encoding="utf-8")
    elif target.read_text(encoding="utf-8") != actual:
        raise ValueError("Saved bottleneck evidence differs from the reconstructed receipts")
    for window, summary in json.loads(actual)["windows"].items():
        for name, stats in summary["summaries"].items():
            print(window, name, stats)
