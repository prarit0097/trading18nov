"""Group the signed-sweep classifications by the contemporaneous readiness clock and stage."""
from collections import Counter
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def data(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()))


def compare():
    joint = Counter()
    for slot, block in data("multiday_roster_diagnostic.json.gz")["windows"].items():
        sweeps = {row["t"]: row for row in data(f"aggregate_sweep_nearby_{slot}.json.gz")["rows"]}
        assert len(sweeps) == len(block["cases"]) == 61
        for phase in block["cases"]:
            row = sweeps.pop(phase["clock"])
            joint["total"] += 1
            if row["status"] != "scored":
                joint["no_prior_proof"] += 1
                continue
            joint["clock_proven"] += 1
            stage = phase["stage"], phase["status"]
            if len(row["rooms"]) >= 4:
                joint["four_projections"] += 1
                assert stage == ("entry", "veto")
            if stage == ("exit", "success"):
                joint["complete_paths"] += 1
                assert len(row["rooms"]) == 2 and row["positive_legs"] == 0
            joint["registered_aggregate"] += row["aggregate"] is not None
            joint["registered_strict"] += row["strict"] is not None
        assert not sweeps
    return dict(joint)


if __name__ == "__main__":
    result = compare()
    assert result == dict(total=122, no_prior_proof=46, clock_proven=76, four_projections=4,
                          complete_paths=5, registered_aggregate=0, registered_strict=0)
    print(result)
