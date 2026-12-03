"""Seal and verify the first two depth snapshots and pre-entry decision."""
from hashlib import sha256
from pathlib import Path
import gzip
import json
from aligned_pair_checks import provider_bounds
from sweep_depletion_checks import F, T, fixtures

OUT = Path(__file__).resolve().with_name("sweep_depletion_first_witness.json.gz")
ENTRY = T[0]


def gather():
    def read(name):
        return json.loads((F / name).read_bytes())
    witness_file = F / f"witness-{ENTRY}.json"
    witness = witness_file.read_bytes()
    source = read("source.json")
    return {
        "witness_hex": witness.hex(),
        "seal": read(f"seal-{ENTRY}.json"), "reference": source["reference"],
        "protocol": source["protocol"], "products": read("products.json")["products"],
        "protocol_hex": OUT.with_name("sweep_depletion_protocol.md").read_bytes().hex(),
        "phases": {str(u): read(f"phase-{u}.json") for u in (ENTRY - 70, ENTRY - 10)},
        "probes": {str(u): read(f"probe-{u}.json") for u in (ENTRY - 70, ENTRY - 10)},
    }


def verify(data):
    protocol = OUT.with_name("sweep_depletion_protocol.md").read_bytes()
    registered = bytes.fromhex(data["protocol_hex"])
    assert sha256(registered).hexdigest() == data["protocol"]
    assert protocol.replace(b"\r\n", b"\n") == registered.replace(b"\r\n", b"\n")
    raw = bytes.fromhex(data["witness_hex"])
    assert data["seal"]["sha256"] == sha256(raw).hexdigest()
    w = json.loads(raw)
    assert w["t"] == ENTRY
    _, hi = provider_bounds(data["probes"][str(ENTRY - 10)], data["reference"], ENTRY - 10, True)
    wall, mono = data["seal"]["done"]
    original_wall, original_mono = data["reference"]
    assert abs((wall - original_wall) - (mono - original_mono)) < 10_000_000
    lead = ENTRY - wall / 1e9 - float(hi) / 1000
    assert lead > 0
    # Reconstruct only the book evidence available at the decision.
    from itertools import product
    from decimal import Decimal
    from sweep_depletion_checks import independent_projection

    assert fixtures()
    old, new = (data["phases"][str(u)] for u in (ENTRY - 70, ENTRY - 10))
    d = w["decision"]
    for symbol, leg in d["legs"].items():
        a, b = old[symbol], new[symbol]
        if a["books_errors"] or b["books_errors"]:
            assert leg["reason"] == "missing_book"
            continue
        pairs = list(product(a["books"], b["books"]))
        assert all(x["message"]["lts"] < y["message"]["lts"] for x, y in pairs)
        estimates = [independent_projection(x["message"], y["message"], data["products"][symbol])
                     for x, y in pairs]
        assert {side for side, _ in estimates} == {leg["side"]}
        assert min(room for _, room in estimates) == Decimal(leg["room"]) < 0
        assert leg["reason"] == "fee_or_spread"
    assert d["selected"] is None and d["fixed"] is None
    print(f"Original pre-entry seal verified {lead:.6f}s early; no selected basket.")


if __name__ == "__main__":
    import sys

    if "--save" in sys.argv:
        result = gather()
        verify(result)
        raw = json.dumps(result, separators=(",", ":"), sort_keys=True).encode()
        with OUT.open("xb") as file:
            file.write(gzip.compress(raw, mtime=0))
    verify(json.loads(gzip.decompress(OUT.read_bytes())))
