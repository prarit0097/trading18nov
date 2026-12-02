"""Verify the dated Binance Futures depth archive without constructing fills across gaps."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


def inspect(db, folder, receipt, cut=None):
    raw = folder / receipt["raw_file"]
    parquet = folder / receipt["decoded_file"]
    assert digest(raw) == receipt["raw_sha256"] and digest(parquet) == receipt["parquet_sha256"]
    path = str(parquet)
    fields = "event_time,transaction_time,received_time,first_update_id,final_update_id,prev_final_update_id"
    stats = db.execute(
        "SELECT count(*), count(*) FILTER(WHERE event_type='snapshot'), count(last_update_id) FROM read_parquet(?)", [path]
    ).fetchone()
    assert stats[0] == receipt["row_stats"][0]
    result = {"day": receipt["day"], "hour": receipt["hour"], "url": receipt["url"],
              "raw_sha256": receipt["raw_sha256"], "parquet_sha256": receipt["parquet_sha256"],
              "rows": stats[0], "snapshot_rows": stats[1], "snapshot_ids": stats[2]}
    if cut is None:
        return result
    scan = f"SELECT {fields},file_row_number FROM read_parquet(?,file_row_number=true)"
    before = db.execute(scan + " WHERE greatest(event_time,transaction_time)<=? ORDER BY file_row_number DESC LIMIT 1", [path, cut]).fetchone()
    after = db.execute(scan + " WHERE greatest(event_time,transaction_time)>? ORDER BY file_row_number LIMIT 1", [path, cut]).fetchone()
    assert before is not None and after is not None and before[-1]+1 == after[-1]
    assert max(before[:2]) <= cut < max(after[:2])
    last_id, next_previous = before[4], after[5]
    result.update({"execution_cutoff_utc": utc(cut), "prior_event_utc": utc(before[0]),
                   "following_event_utc": utc(after[0]), "gap_between_events_ms": after[0]-before[0],
                   "prior_event_age_ms": cut-before[0], "following_event_delay_ms": after[0]-cut,
                   "last_update_id": last_id, "next_previous_update_id": next_previous,
                   "native_sequence_contiguous": last_id == next_previous,
                   "before_message_row": list(before), "after_message_row": list(after)})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--modules", type=Path)
    args = parser.parse_args()
    if args.modules:
        sys.path.insert(0, str(args.modules))
    import duckdb

    base = args.captures
    receipts = json.loads((base / "october-depth-receipts.json").read_bytes())
    triggers = json.loads((base / "october-triggers.json").read_bytes())
    with duckdb.connect() as db:
        cuts = [inspect(db, base, r, t["trade_ms"]+40) for r, t in zip(receipts,triggers,strict=True)]
        exit_dir = base / "exit-anchors"
        exit_anchor_receipts = json.loads((exit_dir / "october-depth-receipts.json").read_bytes())
        exit_anchors = [inspect(db, exit_dir, r) for r in exit_anchor_receipts]
    assert len(cuts)==2 and cuts[0]["native_sequence_contiguous"]
    assert not cuts[1]["native_sequence_contiguous"] and cuts[1]["gap_between_events_ms"]==2920
    assert all(c["snapshot_rows"]==c["snapshot_ids"]==0 for c in cuts)
    audit_files = ("october1-entry-anchor-audit.json", "october1-entry-sequence-audit.json")
    report = {"id": 2954, "results": [],
              "coverage": [[2954, "Pending · October native depth gap spans exit cutoff",
                            "The free Binance Futures archive preserves native price-level updates. The inspected entry hours have no initializing snapshot. Consecutive recorded exit messages are 2.920 seconds apart and their native sequence IDs break across the 40 ms execution cutoff. Full entry and exit fills remain unverified."]],
              "triggers": triggers, "cutoff_checks": cuts, "earlier_exit_hours": exit_anchors,
              "entry_anchor_audits": {n:digest(base / "anchor-entry" / n) for n in audit_files},
              "independent_daily_proof_sha256": digest(base / "round124-2954-october-independent-review.json"),
              "protocol_sha256": digest(base / "october-depth-protocol.md"),
              "sources": {"original": "https://www.fmz.com/strategy/430572",
                          "archive": "https://www.cryptohftdata.com/docs/rest-orderbook",
                          "continuity": "https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly"},
              "scope": "Causal exchange-clock cutoff with received timestamps retained. No initial depth inferred from updates. No fills or scored P&L."}
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(digest(args.output))


if __name__ == "__main__":
    main()
