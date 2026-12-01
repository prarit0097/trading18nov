"""Stage a named public quote sample for a no-order-path VM replay."""
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
import gzip
import json
from screen39 import fetch, snapshots, source

ROOT = Path(__file__).parent
DAY = "2021-09-01"
ROUTE = (("huobi", "ETHBTC"), ("binance", "ETHUSDT"), ("binance", "BTCUSDT"))

def main():
    proof = source()
    doc = (ROOT / "39.md").read_bytes().decode()
    code = doc.split("\x60\x60\x60 javascript\n", 1)[1].split("\n\x60\x60\x60", 1)[0]
    collected, tape = [], []
    for venue, pair in ROUTE:
        entry = (DAY, venue, pair)
        _, raw, details = snapshots((entry, fetch(entry)))
        assert raw is not None
        collected.append(details)
        tape.append([None if q is None else [q[0], q[2], q[3]] for q in raw])
    first_index = next(i for i, values in enumerate(zip(*tape, strict=True)) if all(values))
    assert all(all(values) for values in zip(*(feed[first_index:] for feed in tape), strict=True))
    step_us = 500000
    start_us = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * 1_000_000
    job = {"source": code, "source_provenance": proof, "symbols": ("ETH_BTC", "ETH_USDT", "BTC_USDT"),
           "venue_route": ROUTE, "raw_inputs": collected, "first_index": first_index,
           "start_us": start_us, "step_us": step_us, "scans": 172800, "tape": tape}
    body = json.dumps(job, ensure_ascii=True, separators=(",", ":")).encode()
    (ROOT / "native39_job.json.gz").write_bytes(gzip.compress(body, compresslevel=3, mtime=0))
    print("staged", 172800 - first_index, "500ms polls", sha256(body).hexdigest())

if __name__ == "__main__":
    main()
