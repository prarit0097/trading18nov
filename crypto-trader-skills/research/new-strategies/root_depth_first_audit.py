"""Seal and independently verify a depth decision before its endpoint exists."""
from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
from itertools import product
from pathlib import Path
import gzip
import json

from aligned_pair_checks import provider_bounds
from sweep_depletion_checks import F, T, fixtures, independent_projection

ROOT = Path(__file__).resolve().parent
PROTOCOL = ROOT / "sweep_depletion_protocol.md"


def gather(entry):
    def read(name):
        return json.loads((F / name).read_bytes())

    witness = (F / f"witness-{entry}.json").read_bytes()
    source = read("source.json")
    phases = (entry - 70, entry - 10)
    return {
        "witness_hex": witness.hex(),
        "seal": read(f"seal-{entry}.json"),
        "reference": source["reference"],
        "protocol": source["protocol"],
        "products": read("products.json")["products"],
        "protocol_hex": PROTOCOL.read_bytes().hex(),
        "phases": {str(u): read(f"phase-{u}.json") for u in phases},
        "probes": {str(u): read(f"probe-{u}.json") for u in phases},
    }


def verify(data, entry):
    registered = bytes.fromhex(data["protocol_hex"])
    assert sha256(registered).hexdigest() == data["protocol"]
    assert PROTOCOL.read_bytes().replace(b"\r\n", b"\n") == registered.replace(b"\r\n", b"\n")
    raw = bytes.fromhex(data["witness_hex"])
    assert data["seal"]["sha256"] == sha256(raw).hexdigest()
    witness = json.loads(raw)
    assert witness["t"] == entry
    _, hi = provider_bounds(data["probes"][str(entry - 10)], data["reference"], entry - 10, True)
    wall, mono = data["seal"]["done"]
    original_wall, original_mono = data["reference"]
    assert abs((wall - original_wall) - (mono - original_mono)) < 10_000_000
    lead = entry - wall / 1e9 - float(hi) / 1000
    assert lead > 0

    old, new = (data["phases"][str(u)] for u in (entry - 70, entry - 10))
    decision = witness["decision"]
    positive = 0
    for symbol, leg in decision["legs"].items():
        a, b = old[symbol], new[symbol]
        if a["books_errors"] or b["books_errors"]:
            assert leg["reason"] == "missing_book"
            continue
        pairs = list(product(a["books"], b["books"]))
        if any(x["message"]["lts"] >= y["message"]["lts"] for x, y in pairs):
            assert leg["reason"] == "unchanged_or_reversed_time"
            continue
        estimates = [independent_projection(x["message"], y["message"], data["products"][symbol])
                     for x, y in pairs]
        directions = {side for side, _ in estimates}
        if len(directions) != 1 or 0 in directions:
            assert leg["reason"] == "no_consistent_direction"
            continue
        if any(room is None for _, room in estimates):
            assert leg["reason"] == "outside_displayed_ladder"
            continue
        room = min(room for _, room in estimates)
        assert directions == {leg["side"]} and room == Decimal(leg["room"])
        if room <= 0:
            assert leg["reason"] == "fee_or_spread"
        else:
            positive += 1
    assert positive < 4 and decision["selected"] is None and decision["fixed"] is None
    print(f"Slot {entry}: original seal {lead:.6f}s early, {positive} positive projections, no basket.")


if __name__ == "__main__":
    assert fixtures()
    cli = ArgumentParser()
    cli.add_argument("entry", type=int, choices=T, nargs="?", default=T[0])
    cli.add_argument("--save", action="store_true")
    args = cli.parse_args()
    suffix = "first" if args.entry == T[0] else "second"
    output = ROOT / f"sweep_depletion_{suffix}_witness.json.gz"
    if args.save:
        result = gather(args.entry)
        verify(result, args.entry)
        raw = json.dumps(result, separators=(",", ":"), sort_keys=True).encode()
        with output.open("xb") as file:
            file.write(gzip.compress(raw, mtime=0))
    verify(json.loads(gzip.decompress(output.read_bytes())), args.entry)
