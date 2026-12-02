"""Replay unchanged round-3 quotes on preassigned second-half month windows.

The first round-3 archive had very sparse February/March history. These
additional windows were assigned before inspecting their 1-minute candles.
Retain the earlier results in round3.json. All fills remain hypothetical.
"""
import argparse
from hashlib import sha256
import gzip
import json
from pathlib import Path
from unittest.mock import patch

import passive_quotes
import passive_replay
import replay
from collect import collect, utc
from round2 import PAIRS, UNITS

BLOCKS = (("april_second", "2026-04-16", "2026-05-01"),
          ("may_second", "2026-05-16", "2026-05-31"),
          ("june_second", "2026-06-16", "2026-07-01"))
FROZEN_RULE = "e52eb1e06213429f1b276b5c9c6c767c0499bdbef4029e24004f6d0dba2b3fdb"


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def coverage(tapes, start, end):
    days = {}
    for t in range(start, end, 86400):
        symbols = {}
        for symbol, rows in tapes.items():
            minutes = [rows.get(u) for u in range(t, t + 86400, 60)]
            symbols[symbol] = dict(expected_minutes=1440,
                                   present=sum(m is not None for m in minutes),
                                   traded=sum(m is not None and m["volume"] > 0 for m in minutes))
        days[replay.day(t)] = symbols
    return days


def audit(name, result, tapes, first, end):
    totals = dict(gross=0., fee=0., drag=0.)
    wins = 0
    occupied = {}
    membership = {}
    for fill in result["fills"]:
        symbol = fill["symbol"]
        decision, entry, exit_time = (fill[k] for k in ("decision", "entry", "exit"))
        side, price, ex = (fill[k] for k in ("side", "entry_price", "exit_price"))
        assert side in (-1, 1) and first <= decision < end and decision % 300 == 0
        assert entry == decision + 60 and entry <= exit_time <= entry + 600
        assert decision >= occupied.get(symbol, 0)
        occupied[symbol] = exit_time
        assert decision % 3600 != 0 and decision // 3600 == (entry + 600) // 3600
        bar = tapes[symbol][entry]
        assert bar["volume"] >= 3 and side * (bar["open"] - price) > 0
        extreme = bar["low"] if side > 0 else bar["high"]
        assert side * (price - extreme) >= passive_replay.TICKS[symbol] * (1 - 1e-6)
        size = UNITS[symbol]
        gross, fee, drag = size * side * (ex - price), size * (ex + price) * 0.00059, size * ex * 0.0003
        for key, val in (("gross", gross), ("fee", fee), ("drag", drag)):
            assert abs(fill[key] - val) < 1e-8, (name, fill)
            totals[key] += val
        wins += gross - fee - drag > 0
        membership.setdefault(decision, set()).add(symbol)
    summary = result["summary"]
    net = totals["gross"] - totals["fee"] - totals["drag"]
    assert abs(net - summary["net_usd"]) < 1e-8 and wins == summary["wins"]
    assert len(result["fills"]) == summary["trades"]
    return sum(len(members) == 4 for members in membership.values())


def score(capture, output):
    if digest(passive_quotes.__file__) != FROZEN_RULE:
        raise ValueError("The quote module differs from the frozen candidate.")
    raw = json.loads(gzip.decompress(capture.read_bytes()))
    if set(raw) != {label for label, _, _ in BLOCKS}:
        raise ValueError("Input has the wrong registered windows.")
    source = {"sha256": digest(capture), "filename": capture.name, "resolution": "1m",
              "venue": "Delta India testnet public candle archive"}
    report = dict(source=source, frozen_quotes_sha256=FROZEN_RULE,
                  fill_engine_sha256=digest(passive_replay.__file__),
                  statistics_engine_sha256=digest(replay.__file__),
                  previous_results="round3.json",
                  methodology="round3-protocol.md, unchanged quotes, costs, size, risk and fill model.",
                  blocks={})
    original_outcome = passive_replay.outcome
    for label, left, right in BLOCKS:
        first, end = utc(left), utc(right)
        tapes = {s: {r["time"]: r for r in raw[label][s]} for s in PAIRS}
        for symbol, tape in tapes.items():
            if len(tape) != len(raw[label][symbol]) or any(
                t % 60 or not replay.valid(row) for t, row in tape.items()
            ):
                raise ValueError(f"Invalid archive for {label} {symbol}")
        names = {id(tape): symbol for symbol, tape in tapes.items()}
        unresolved = []

        def record_outcome(tape, entry, side, limit, tick):
            result = original_outcome(tape, entry, side, limit, tick)
            if result is None:
                missing = [u for u in range(entry, entry + 601, 60) if u not in tape]
                deadline = tape.get(entry + 600)
                unresolved.append(dict(symbol=names[id(tape)], entry=entry, side=side, limit=limit,
                                       missing_minutes=missing,
                                       deadline_volume=deadline.get("volume") if deadline else None))
            return result

        # Observe all unresolved calls without altering one decision or return.
        with patch.object(passive_replay, "outcome", record_outcome):
            rules = passive_replay.screen(tapes, first, end)
        assert len(unresolved) == sum(r["counters"].get("unresolved_exit", 0) for r in rules.values())
        for name, result in rules.items():
            result["four_resolved_fills_same_decision"] = audit(name, result, tapes, first, end)
        report["blocks"][label] = dict(first_utc=left, end_exclusive_utc=right,
                                      coverage_by_utc_day=coverage(tapes, first, end),
                                      unresolved_exit_observations=unresolved, rules=rules)
    encoded = json.dumps(report, allow_nan=False, separators=(",", ":")) + "\n"
    output.write_bytes(encoded.encode("utf8"))
    for key, block in report["blocks"].items():
        for name, record in block["rules"].items():
            m = record["summary"]
            print(key, name, m["trades"], m["wins"], round(m["net_usd"], 8), record["passes"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "score"))
    parser.add_argument("capture", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_suffix(".json"))
    args = parser.parse_args()
    if args.action == "collect":
        collect(args.capture, BLOCKS, tuple(PAIRS), "1m")
    else:
        score(args.capture, args.output)
