"""Capture only the two public market slots registered in quote_queue_protocol.md."""
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess
import sys
import time

from aligned_pair_capture import ROOT, probe, stamp, wait_until
from residual_forward import filehash

SLOTS = tuple(int(datetime(2026, 12, 3, 6, m, tzinfo=timezone.utc).timestamp()) for m in (5,20))
SCRATCH = Path("F:/Trade-research-scratch/quote-queue")
PROTOCOL = ROOT / "quote_queue_protocol.md"


def capture(slot, protocol=PROTOCOL):
    folder = SCRATCH / str(slot)
    folder.mkdir(parents=True, exist_ok=True)
    if time.time() >= slot-35:
        raise ValueError("Recording registration is late")
    status = dict(slot=slot, protocol=filehash(protocol), registered=stamp(), probes={})
    with (folder/"registration.json").open("x", encoding="utf8") as out:
        json.dump(status, out)
    wait_until(slot-35)
    if time.time() > slot-30:
        raise ValueError("Missed capture start")
    with (folder/"recorder.log").open("x") as log:
        proc = subprocess.Popen(["node", str(ROOT/"passive_microtape.mjs"), str(folder), "690","48"],
                                stdout=log, stderr=subprocess.STDOUT)
        def save():
            temp = folder/"capture.tmp"
            temp.write_text(json.dumps(status), encoding="utf8")
            temp.replace(folder/"capture.json")
        status.update(start=stamp(), recorder_pid=proc.pid)
        save()
        try:
            for name, delta in (("entry",15),("exit",615)):
                wait_until(slot+delta)
                status["probes"][name] = probe()
                save()
            status["returncode"] = proc.wait(timeout=65)
            status["finish"] = stamp()
            save()
            if status["returncode"]:
                raise RuntimeError("Market recorder failed")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=8)


if __name__ == "__main__":
    if len(sys.argv)!=2 or int(sys.argv[1]) not in SLOTS:
        raise SystemExit("Use one registered UTC epoch")
    capture(int(sys.argv[1]))
