"""Inventory the older quote-only tape; trade-through evidence is required for R8."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path


def audit(root):
    counts = Counter()
    hashes = {}
    complete_trade_stream = True
    for path in sorted(root.rglob("*.jsonl.gz")):
        raw = path.read_bytes()
        hashes[path.name] = sha256(raw).hexdigest()
        with gzip.open(path, "rt") as f:
            header = json.loads(next(f))
            if header["schema"] != 1:
                raise ValueError("Unknown input schema")
            chunk_counts = Counter(json.loads(line)[0] for line in f)
            counts.update(chunk_counts)
            complete_trade_stream &= chunk_counts["trade"] > 0
    return {"chunks": len(hashes), "event_counts": dict(counts),
            "trade_rows_in_every_chunk": bool(hashes) and bool(complete_trade_stream),
            "input_sha256": hashes}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    data = audit(a.archive)
    a.output.write_text(json.dumps(data, indent=2)+"\n")
    print(data["chunks"], data["event_counts"])
