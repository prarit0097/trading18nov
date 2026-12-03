"""Bound a fixed +3-second clock shift using the closed original depth tape."""
from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
import gzip
import json

from aligned_pair_checks import provider_bounds
from sweep_depletion_replay import F, T, FIVE, ROOT, at, decide, evaluate, read, tape

OUT = ROOT / "sweep_depletion_shifted_results.json.gz"


def run():
    source = read(F / "source.json")
    terminal = read(F / "terminal.json")
    raw = F / "native.jsonl"
    rows = tape(raw)
    assert source["code"] == 0 and terminal["reason"] == "deadline"
    assert len(rows) == terminal["records"]
    assert [r["sequence"] for r in rows] == list(range(len(rows)))
    assert all(a["wall_ms"] <= b["wall_ms"] and a["mono_us"] <= b["mono_us"]
               for a, b in zip(rows, rows[1:]))
    products = read(F / "products.json")["products"]
    ref = source["reference"]
    windows = {}
    for slot in T:
        t = slot + 3
        snap = {}
        for u in (t - 70, t - 10, t, t + 600):
            clock = read(F / f"probe-{u - 3}.json")
            bound = provider_bounds(clock, ref, u, True)
            snap[u] = at(u, rows, FIVE, [float(x) for x in bound])
        decision = decide(snap[t - 70], snap[t - 10], products)
        result = evaluate(t, snap, products, decision, False)
        diag = [r["net"]["net"] for r in result["diagnostic"].values() if r["net"]]
        assert not decision["selected"] and not decision["fixed"]
        windows[slot] = {
            "comparison_slot": t, "result": result, "priced_directional_endpoints": len(diag),
            "net_bounds": [str(sum(Decimal(pair[i]) for pair in diag)) for i in (0, 1)],
        }
    return dict(source_sha256=sha256(raw.read_bytes()).hexdigest(),
                original_protocol=source["protocol"], original_slots=T, tested_shift_seconds=3,
                retrospective=True, trades=0, windows=windows)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    data = run()
    rendered = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if args.write:
        OUT.write_bytes(gzip.compress(rendered, mtime=0))
    assert gzip.decompress(OUT.read_bytes()) == rendered
    for slot, window in data["windows"].items():
        print(slot, window["priced_directional_endpoints"], window["net_bounds"])
