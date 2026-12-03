"""Capture an immutable on-time public decision receipt; additional public books only at two slots."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
import time

from aligned_pair_capture import ROOT, stamp, wait_until
from quote_queue_capture import capture
from residual_forward import REG, RUN, filehash

SPEC=ROOT/"vol_queue_protocol.md"
SHA="f3a03b477f89b403231a39131221011d3a7a8061f17574078e80be8452fbe8b5"
SLOTS=(1796278800,1796279700,1796281500)
LOCAL=Path("F:/Trade-research-scratch/vol-queue")


def witness(slot,folder):
    wait_until(slot+12)
    start=stamp()
    evidence=dict(slot=slot,protocol=SHA,registration=filehash(REG),started=start,payload=None)
    if start[0]/1e9 < slot+13:
        with closing(sqlite3.connect((RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("BEGIN")
            assert db.execute("SELECT hash FROM registration").fetchall()==[(filehash(REG),)]
            q=db.execute("SELECT payload FROM receipt WHERE slot=? AND phase='decision'",(slot,)).fetchone()
            if q is not None:
                evidence.update(payload=q[0],sha256=sha256(q[0].encode()).hexdigest())
    evidence["observed"]=stamp()
    with (folder/"witness.json").open("x",encoding="utf8") as out:
        json.dump(evidence,out,allow_nan=False,sort_keys=True)


def run(slot):
    assert slot in SLOTS and filehash(SPEC)==SHA and time.time()<slot-35
    folder=LOCAL/str(slot)
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/"registered.json").open("x",encoding="utf8") as f:
        json.dump(dict(slot=slot,at=stamp(),protocol=SHA),f)
    if slot==SLOTS[0]:
        witness(slot,folder)
        return
    with ThreadPoolExecutor(max_workers=1) as pool:
        task=pool.submit(witness,slot,folder)
        capture(slot,protocol=SPEC)
        task.result()


if __name__=="__main__":
    run(int(sys.argv[1]))
