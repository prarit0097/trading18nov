"""Rebuild the grid with rational arithmetic and check every signed portfolio independently."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import sys

from r6_session_transport_checks import inspect, matched
from seasonal_room_checks import SYMS, grid, raw_table, read
from vol_native_history_checks import PERIODS

ROOT = Path(__file__).resolve().parent


def levels(row, shift):
    opening, high, low, close = map(lambda x: F(str(x)), row[1:5])
    available = {}
    for side, left, right in ((1, low, min(close, opening)), (-1, max(close, opening), high)):
        floor = (left - shift) // 1000
        ceil = -((shift - right) // 1000)
        for index in range(floor + 1, ceil):
            available[(shift + 1000 * index, side)] = True
    return available.keys()


def expected(t, rows, shift):
    a = rows["BTCUSD"].get(t - 600)
    b = rows["MARK:BTCUSD"].get(t - 600)
    if not a or not b or a[-1] < 3 or any(not (0 < r[3] <= r[1] <= r[2] and r[3] <= r[4] <= r[2]) for r in (a,b)):
        return dict(t=t, state="insufficient_input")
    found = levels(a, shift) & levels(b, shift)
    if len(found) == 1:
        level, side = next(iter(found))
        return dict(t=t, state="selected", side=side, level=level)
    return dict(t=t, state="ambiguous" if found else "no_rejection")


def verify(originals):
    result = read("round_price_results.json.gz")
    assert result["orders"] == 0 and set(result["blocks"]) == {x[0] for x in PERIODS}
    assert sha256((ROOT/"round_price_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == result["protocol"]
    meta = ROOT/"shock_recovery_inputs.json.gz"
    assert sha256(meta.read_bytes()).hexdigest() == result["products_sha256"]
    products = read(meta.name)
    for name, prefix, date in PERIODS:
        block = result["blocks"][name]
        for kind, digest in block["sources"].items():
            assert sha256((ROOT/f"seasonal_room_{prefix}{kind}.json.gz").read_bytes()).hexdigest() == digest
        times = grid(date)
        assert len(times) == len(set(times)) == 720
        stamps = {u for t in times for u in range(t-3900, t, 300)}
        minutes = {u for t in times for u in range(t-60, t+601, 60)}
        bars = raw_table(prefix + "features", "demo", "5m", stamps, originals)
        demo = read(f"seasonal_room_{prefix}demo.json.gz")["series"]
        tapes = {"demo": {s:{r[0]:r for r in rows} for s,rows in demo.items()},
                 "production": raw_table(prefix + "production", "production", "1m", minutes, originals)}
        assert all(len(rows) == len(tapes["demo"][s]) for s,rows in demo.items())
        assert set(block["grids"]) == {"whole", "shifted"}
        for key, shift in (("whole", 0), ("shifted", 500)):
            data = block["grids"][key]
            decisions = [expected(t,bars,shift) for t in times]
            assert decisions == data["decisions"]
            events = [dict(t=d["t"],sides=dict.fromkeys(SYMS,d["side"])) for d in decisions if d["state"]=="selected"]
            for venue,tape in tapes.items():
                report = data["venues"][venue]
                for account in (False, True):
                    scope = "chronological" if account else "standalone"
                    found = {k:inspect(events,tape,products[venue+"_products"],report["policies"][k],k,account)
                             for k in ("candidate","long","reverse")}
                    for k in ("long","reverse"):
                        matched(found["candidate"], found[k], report["matched"][scope][k])
            print(name, key, dict(Counter(d["state"] for d in decisions)), flush=True)


if __name__ == "__main__":
    verify("--raw" in sys.argv)
