"""Attribute stale public books to pre-receipt age or elapsed time before the joint decision."""
import json
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from round6_enrollment import WINDOWS

ROOT = Path(__file__).resolve().parent


def audit():
    checkpoint = json.loads((ROOT / "admission_window3_checkpoint.json").read_bytes())
    folder = WINDOWS[1][1]
    evidence = []
    totals = Counter()
    for slot in checkpoint["slots"]:
        from datetime import datetime
        ts = int(datetime.fromisoformat(slot["slot_utc"]).timestamp())
        raw = (folder / f"{ts}.json").read_bytes()
        assert sha256(raw).hexdigest() == slot["receipt_sha256"]
        row = json.loads(raw)
        for symbol, book in sorted(row["books"].items()):
            before = book["received_at"] - book["exchange_at"]
            after = row["observed_at"] - book["received_at"]
            assert before >= 0 and after >= 0 and book["bid"] < book["ask"]
            state = ("stale_on_arrival" if before > 3 else
                     "expired_before_decision" if before + after > 3 else "fresh")
            assert (state == "fresh") == book["fresh"]
            totals[state] += 1
            evidence.append(dict(clock=ts, symbol=symbol, age_at_receipt=before,
                                 wait_for_decision=after, state=state))
    assert len(evidence) == 4 * checkpoint["registered_slots"]
    return dict(totals=totals, books=evidence)


if __name__ == "__main__":
    import sys
    path = ROOT / "positioning_freshness_results.json"
    result = audit()
    if "--save" in sys.argv:
        path.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf8")
    assert json.loads(path.read_bytes()) == result
    print(result["totals"])
