"""Capture registered public books and persist a pre-entry convergence witness."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import sys

from aligned_pair import calibrated
from aligned_pair_capture import stamp, wait_until
from mark_book_window import seal as seal_marks
from mark_convergence import FORWARD, PIN, PRODUCTS, ROOT, SCRATCH, SPEC, digest, evaluate, filehash, jsonzip, paths, save_json, snapshot
from quote_queue import seal as seal_books
from quote_queue_capture import capture


def load_prefix(folder):
    market,=folder.glob("run-*")
    rows=[]
    for p in sorted(market.glob("*.jsonl.gz")):
        rows.extend(json.loads(line) for line in gzip.decompress(p.read_bytes()).splitlines())
    active,=market.glob("*.open.jsonl")
    raw=active.read_bytes()
    rows.extend(json.loads(line) for line in raw.split(b"\n")[:-1])
    assert rows and all(r["observation_seq"]==idx for idx,r in enumerate(rows,1))
    assert all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    return rows


def witness(slot):
    folder=SCRATCH/str(slot)
    wait_until(slot+40)
    began=stamp()
    result=dict(slot=slot,protocol=PIN,began=began,before_entry=False)
    try:
        capture_state=json.loads((folder/"capture.json").read_bytes())
        assert capture_state["protocol"]==PIN and capture_state["slot"]==slot
        rows=load_prefix(folder)
        tape=dict(run=capture_state,products=json.loads(PRODUCTS.read_bytes())["products"],
                  books_and_controls=[r for r in rows if r["kind"] in ("book","control")])
        verdict,_=snapshot(slot+35,"entry",tape,[r for r in rows if r["kind"]=="mark"])
        decision=folder/"convergence-decision.json"
        with decision.open("x",encoding="utf8",newline="\n") as out:
            json.dump(verdict,out,sort_keys=True,allow_nan=False)
            out.flush();os.fsync(out.fileno())
        done=stamp()
        bounds=calibrated(capture_state["probes"]["entry"],capture_state["start"],slot+45,True)["range_ms"]
        known=bounds is not None and all(abs((p[0]-capture_state["start"][0])-(p[1]-capture_state["start"][1]))<=10_000_000 for p in (began,done))
        before=known and began[0]/1e9+bounds[0]/1000>slot+35 and done[0]/1e9+bounds[1]/1000<slot+45
        result.update(before_entry=bool(before),decision=verdict,decision_file_sha256=digest(decision.read_bytes()),
                      completed=done,prefix_end_seq=rows[-1]["observation_seq"],prefix_end_ms=rows[-1]["received_ms"])
    except (ValueError,KeyError,AssertionError,OSError,StopIteration) as exc:
        result.update(reason=type(exc).__name__)
    save_json(ROOT/f"mark_convergence_{slot}_witness.json",result)


def seal(slot):
    b,_=paths(slot)
    seal_books(slot,b,PIN)
    seal_marks(slot,jsonzip(b))
    r=evaluate(slot)
    print(slot,r["confirmed"],r["direction"],r["candidate"])


if __name__=="__main__":
    action,epoch=sys.argv[1:]
    slot=int(epoch)
    assert slot in FORWARD and filehash(SPEC)==PIN
    if action=="capture":
        with ThreadPoolExecutor(2) as pool:
            recording=pool.submit(capture,slot,SPEC)
            observing=pool.submit(witness,slot)
            recording.result()
            observing.result()
    elif action=="seal":
        seal(slot)
    else:
        raise SystemExit("Use capture or seal")
