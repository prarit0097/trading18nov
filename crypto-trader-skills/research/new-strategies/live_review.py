"""Continuously reconcile finalized public evidence during one bounded Delta capture.

The review has no order interface. Running it again safely rebuilds the score
from immutable compressed segments and the named observer ledgers. Keep output
under a local research directory and publish reviewed checkpoints separately.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time

from book_inputs import evaluate
from passive_print_audit import audit


def saved(path, obj):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf8")
    temp.replace(path)


def fingerprint(run, dbs):
    status = json.loads((run/"status.json").read_bytes())
    sizes = {}
    for db in dbs:
        with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True)) as connection:
            sizes[db.name] = [connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                              for table in ("observations", "placements", "outcomes")]
    return (tuple(r["sha256"] for r in status["chunks"]), tuple((k,tuple(v)) for k,v in sizes.items()),
            status["terminal"]), status, sizes


def snapshot(run, dbs, status, sizes):
    books = evaluate(run,"prospective")
    placements = {db.name:audit(db,run) for db in dbs}
    return dict(as_of_utc=datetime.now(timezone.utc).isoformat(), source="india_testnet public market",
                window_start_ms=status["start_ms"], planned_end_ms=status["nominal_end_ms"],
                book_results=books, placements=placements, decision_placement_outcome_counts=sizes,
                fill_origin="public observations only; no demo account orders or realized account P&L in this report")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--db",type=Path,action="append",required=True)
    p.add_argument("--watch",action="store_true")
    args=p.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    previous=None
    while True:
        key,status,sizes=fingerprint(args.run,args.db)
        if key!=previous and status["chunks"]:
            record=snapshot(args.run,args.db,status,sizes)
            saved(args.output,record)
            print(json.dumps(dict(capture_chunks=len(key[0]), terminal=status["terminal"], observers=sizes,
                                  eligible={k:v["eligible_proposals"] for k,v in record["placements"].items()},
                                  fully_observed={k:v["fully_observed_windows"] for k,v in record["placements"].items()})),
                  flush=True)
            previous=key
        if not args.watch or status["terminal"] is not None:
            return
        if time.time()*1000>status["nominal_end_ms"]+120000:
            raise SystemExit("Capture deadline passed without a finalized terminal record")
        time.sleep(20)


if __name__=="__main__":
    main()
