"""Reconstruct the native signal with rational arithmetic and replay each eligible minute path."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

from r6_session_transport_checks import inspect, matched
from seasonal_room_checks import SYMS, grid, raw_table, read, signal

ROOT = Path(__file__).resolve().parent
PERIODS = (("july", "07_", "2026-07-11"), ("august", "08_", "2026-08-11"),
           ("november", "", "2026-11-22"))
UNITS = dict(zip(SYMS, map(Fraction, (".003", ".03", "3", "3"))))


def rebuild(t, data):
    sides = {}
    weighted_moves = Fraction(0)
    traded_notional = Fraction(0)
    for symbol in SYMS:
        bars = [data[symbol].get(t - i * 300) for i in range(13, 0, -1)]
        if None in bars:
            return "unknown", "missing_trade_bars", None
        if min(row[5] for row in bars) < 3:
            return "unknown", "insufficient_trade_volume", None
        points = [Fraction(str(row[1])) for row in bars[::2]]
        changes = [b - a for a, b in zip(points, points[1:])]
        sides[symbol] = (changes[-1] > 0) - (changes[-1] < 0)
        weighted_moves += UNITS[symbol] * sum(map(abs, changes))
        traded_notional += UNITS[symbol] * (sum(points) * 2 - points[0] - points[-1])
    hurdle = weighted_moves - traded_notional * Fraction(89, 100000)
    return "selected" if hurdle > 0 else "declined", hurdle, sides


def verify(originals):
    out = read("vol_native_history_results.json.gz")
    assert out["orders"] == 0
    for file, key in (("vol_native_history_protocol.md", "protocol"), ("vol_forward.py", "feature_source_sha256")):
        assert sha256((ROOT/file).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == out[key]
    meta_file = ROOT/"shock_recovery_inputs.json.gz"
    assert sha256(meta_file.read_bytes()).hexdigest() == out["product_archive_sha256"]
    metadata = read(meta_file.name)
    for period, prefix, date in PERIODS:
        block = out["blocks"][period]
        for field, digest in block["sources"].items():
            assert sha256((ROOT/f"seasonal_room_{prefix}{field}.json.gz").read_bytes()).hexdigest() == digest
        clocks = grid(date)
        assert len(clocks) == len(set(clocks)) == 720
        five = {u for t in clocks for u in range(t-3900, t, 300)}
        one = {u for t in clocks for u in range(t-60, t+601, 60)}
        feature = raw_table(prefix+"features", "demo", "5m", five, originals)
        native_states = read(f"seasonal_room_{prefix}results.json.gz")["states"]
        counts = Counter()
        all_selected = []
        directional = []
        for t, row in zip(clocks, block["decisions"], strict=True):
            assert signal(t, feature, UNITS)[0] == native_states[str(t)]["residual"]
            state, detail, sides = rebuild(t, feature)
            f = row["feature"]
            assert row["t"] == t and f["state"] == state
            counts[state] += 1
            if state == "unknown":
                assert detail == f["reason"]
                counts[detail] += 1
                continue
            assert Fraction(f["trailing_net"]) == detail and f["directions"] == sides
            if state == "selected":
                event = dict(t=t, sides=sides)
                all_selected.append(event)
                if all(sides.values()):
                    directional.append(event)
                else:
                    counts["selected_flat"] += 1
        counts["directional"] = len(directional)
        assert counts == block["counts"]
        native = read(f"seasonal_room_{prefix}demo.json.gz")["series"]
        assert all(len(r) == len({v[0] for v in r}) for r in native.values())
        tapes = {"demo": {s: {v[0]:v for v in r} for s,r in native.items()},
                 "production": raw_table(prefix+"production", "production", "1m", one, originals)}
        for venue, tape in tapes.items():
            venue_out = block["venues"][venue]
            policies = venue_out["policies"]
            assert set(policies) == {"reverse","long","candidate"} | ({"long_all_selected"} if len(all_selected) != len(directional) else set())
            for live in (False, True):
                key = "chronological" if live else "standalone"
                found = {}
                for name, portfolio in policies.items():
                    events = all_selected if name == "long_all_selected" else directional
                    mode = "long" if name == "long_all_selected" else name
                    found[name] = inspect(events, tape, metadata[venue+"_products"], portfolio, mode, live)
                for control in ("reverse","long"):
                    matched(found["candidate"], found[control], venue_out["matched"][key][control])
        print(period, len(clocks), "scheduled;", len(all_selected), "selected;", len(directional), "directional; both venues verified")


if __name__ == "__main__":
    verify("--raw" in sys.argv)
