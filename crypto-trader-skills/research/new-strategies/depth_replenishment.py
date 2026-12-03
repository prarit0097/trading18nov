"""Reproduce the three prospective depth decisions from a sealed or still-open public tape."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import zlib

SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
UNITS = dict(zip(SYMBOLS, map(Decimal, (".003", ".03", "3", "3"))))
DECISIONS = [int(datetime(2026, 12, 3, 3, m, tzinfo=timezone.utc).timestamp()) * 1000 for m in (15, 30, 45)]
OFFSETS = {"first": -20000, "middle": -10000, "last": 0, "entry": 0, "exit": 600000}
COST = Decimal(".00089")


def extract(folder):
    raw = (folder / "tape.jsonl.gz").read_bytes()
    inflater = zlib.decompressobj(31)
    lines = inflater.decompress(raw).split(b"\n")[:-1]
    choices = {t: {tag: {} for tag in OFFSETS} for t in DECISIONS}
    previous = None
    for index, line in enumerate(lines):
        row = json.loads(line)
        wall, mono = row["wall_ms"], row["mono_us"]
        if row["sequence"] != index or previous and (wall < previous[0] or mono < previous[1]):
            raise ValueError("Unordered local receipts")
        previous = (wall, mono)
        msg = row["message"]
        symbol = msg.get("sy")
        if msg.get("type") != "ob_l2" or symbol not in SYMBOLS:
            continue
        for t, slots in choices.items():
            for tag, offset in OFFSETS.items():
                relative = wall - (t + offset)
                if tag in ("entry", "exit"):
                    if 0 < relative <= 2000:
                        slots[tag].setdefault(symbol, row)
                elif -2000 <= relative < 0:
                    slots[tag][symbol] = row
    terminal = folder / "terminal.json"
    if terminal.exists():
        stop = json.loads(terminal.read_bytes())
        if not inflater.eof or stop["records"] != len(lines) or not lines or json.loads(lines[-1])["message"].get("reason") != stop["terminal"]:
            raise ValueError("Terminal receipt does not reconcile")
    return dict(compressed_sha256=sha256(raw).hexdigest(), compressed_bytes=len(raw), sealed=terminal.exists(), records=len(lines),
                last_receipt_ms=previous[0] if previous else None, decisions=choices)


def book(row, strict):
    if not row:
        return None
    msg = row["message"]
    try:
        if not 0 <= msg["ts"] - msg["lts"] <= 3000000 or strict and msg["ts"] > row["wall_ms"] * 1000:
            return None
        asks, bids = [[tuple(Decimal(str(x)) for x in level) for level in msg[key]] for key in ("a", "b")]
        if min(len(asks), len(bids)) < 8:
            return None
        for levels, sign in ((asks, 1), (bids, -1)):
            if any(len(level) != 2 or any(not x.is_finite() or x <= 0 for x in level) for level in levels):
                return None
            if levels[0][1] < 3 or any(sign * (right[0] - left[0]) <= 0 for left, right in zip(levels, levels[1:])):
                return None
        bid, ask = bids[0][0], asks[0][0]
        if bid >= ask:
            return None
        def imbalance(start, end):
            b = sum(level[1] for level in bids[start:end])
            a = sum(level[1] for level in asks[start:end])
            return (b-a)/(b+a)
        return dict(bid=bid, ask=ask, mid=(ask+bid)/2, near=imbalance(0,2), deep=imbalance(2,8), updated=msg["lts"])
    except (ValueError, TypeError, KeyError, InvalidOperation):
        return None


def sign(value):
    return int(value > 0) - int(value < 0)


def forecast(slots, strict):
    sides, patterns, gaps = {}, [], {}
    for s in SYMBOLS:
        snapshots = [book(slots[name].get(s), strict) for name in ("first", "middle", "last")]
        if any(value is None for value in snapshots):
            gaps[s] = "missing_or_invalid_snapshot"
            continue
        a, b, c = snapshots
        if not a["updated"] < b["updated"] < c["updated"]:
            gaps[s] = "no_three_distinct_book_updates"
            continue
        shift = c["near"] - a["near"]
        d = sign(shift)
        sides[s] = d
        if (d and abs(shift) >= Decimal(".20") and d*(b["near"]-a["near"]) >= 0
                and d*(c["near"]-b["near"]) >= 0 and d*c["near"] > 0 and d*c["deep"] < 0
                and abs(c["mid"]-a["mid"]) <= a["ask"]-a["bid"]):
            patterns.append(s)
    qualifies = not gaps and all(sides.values()) and len(patterns) >= 2 and bool(set(patterns) & {"SOLUSD", "BTCUSD"})
    return dict(patterns=patterns, gaps=gaps, observed_directions=sides, proposal=sides if qualifies else None)


def score(slots, strict, t, observed_until):
    prediction = forecast(slots, strict)
    if observed_until is None or observed_until < t:
        return dict(status="awaiting_decision")
    entry = {s:book(slots["entry"].get(s), strict) for s in SYMBOLS}
    exit_books = {s:book(slots["exit"].get(s), strict) for s in SYMBOLS}
    result = dict(status="signal" if prediction["proposal"] else "no_signal", **prediction,
                  entry_observed=sum(bool(b) for b in entry.values()),
                  exit_observed=sum(bool(b) for b in exit_books.values()),
                  endpoint_window_finished=observed_until >= t+602000, comparisons=None)
    if not prediction["proposal"] or not all(entry.values()) or not all(exit_books.values()):
        return result
    comparisons = {}
    for rule, directions in (("candidate", prediction["proposal"]), ("reverse", {s:-v for s,v in prediction["proposal"].items()}),
                             ("long", dict.fromkeys(SYMBOLS, 1))):
        gross, costs = Decimal(0), Decimal(0)
        for s, direction in directions.items():
            first = entry[s]["ask" if direction > 0 else "bid"]
            last = exit_books[s]["bid" if direction > 0 else "ask"]
            gross += direction * UNITS[s] * (last-first)
            costs += UNITS[s] * COST * (last+first)
        comparisons[rule] = {"gross_usd":str(gross), "cost_usd":str(costs), "net_usd":str(gross-costs)}
    result["comparisons"] = comparisons
    return result


def results(evidence):
    return {str(t): {name:score(evidence["decisions"][str(t)], strict, t, evidence["last_receipt_ms"])
                     for name, strict in (("relative_clocks",False), ("strict_wall",True))} for t in DECISIONS}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    output = p.add_mutually_exclusive_group()
    output.add_argument("--export", type=Path)
    output.add_argument("--checkpoint", type=Path)
    args = p.parse_args()
    data = json.loads(json.dumps(extract(args.folder)))
    if args.export:
        if not data["sealed"]:
            raise SystemExit("Only a finalized tape may replace the published evidence")
        args.export.write_text(json.dumps(data, separators=(",",":"))+"\n", encoding="utf8")
    if args.checkpoint:
        with args.checkpoint.open("x", encoding="utf8") as stream:
            json.dump(dict(evidence=data, result=results(data)), stream, separators=(",",":"))
            stream.write("\n")
    print(json.dumps(results(data), indent=2))
