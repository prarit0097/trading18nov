"""Prospectively witness the first eligible four-book mark signal before simulated entry."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gzip
import json
import os
import sys

from aligned_pair_capture import stamp, wait_until
from mark_convergence import PRODUCTS, ROOT, SCRATCH, filehash
from mark_convergence_capture import load_prefix
from mark_frontier import Tape, enterable
from quote_queue_capture import capture

REG = ROOT / "mark_frontier_forward_protocol.md"
PIN = "45dd4d6deb48013445451399f09c0d35a657e271b34242f97160d730e2190c6a"
SLOTS = (1796311500, 1796312400)


def persist(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, sort_keys=True, allow_nan=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())


def split(rows, run):
    return dict(run=run, products=json.loads(PRODUCTS.read_bytes())["products"],
                books_and_controls=[r for r in rows if r["kind"] in ("control", "book")]), [
                    r for r in rows if r["kind"] == "mark"]


def observe(slot):
    folder = SCRATCH / str(slot)
    for t in range(slot + 25, slot + 45):
        assert enterable(t, slot + 655)
        wait_until(t + 2)
        begin = stamp()
        decision = dict(t=t, begin=begin, protocol=PIN)
        try:
            run = json.loads((folder / "capture.json").read_bytes())
            assert run["slot"] == slot and run["protocol"] == PIN
            rows = load_prefix(folder)
            tape = Tape(*split(rows, run))
            row, _ = tape.second(t)
            _, bounds = tape.clock(t)
            decision.update(row=row, seq=rows[-1]["observation_seq"],
                            prefix_ms=rows[-1]["received_ms"], bounds=bounds)
        except (OSError, ValueError, KeyError, AssertionError, TypeError) as exc:
            decision.update(error=type(exc).__name__)
        persist(folder / f"frontier-decision-{t}.json", decision)
        persist(folder / f"frontier-saved-{t}.json", dict(t=t, saved=stamp()))


def main(slot):
    assert slot in SLOTS and filehash(REG) == PIN
    with ThreadPoolExecutor(2) as pool:
        rec = pool.submit(capture, slot, REG)
        live = pool.submit(observe, slot)
        rec.result()
        live.result()


if __name__ == "__main__":
    main(int(sys.argv[1]))
