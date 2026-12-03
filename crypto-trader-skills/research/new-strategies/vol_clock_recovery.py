"""Recover an interrupted clock run's committed evidence without replaying missed periods."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import sys

from vol_clock_capture import ROOT, SCRATCH, SLOTS, STATE, identity, registration, write


def recover(slot):
    assert slot in SLOTS
    registration()
    status=json.loads(STATE.read_bytes())
    assert (status["stage"],status["terminal"],status["slot"])==("terminal","error",slot)
    base=SCRATCH/f"{slot}.json"
    source=json.loads(base.read_bytes())
    assert source["terminal"] is None and source["slot"]==slot and source["source"]==identity()
    assert status["finish"][0]>=source["heartbeats"][-1][0]
    evidence=deepcopy(source)
    evidence.update(terminal="interrupted_collector",finish=source["heartbeats"][-1],recovery=dict(
        committed_sha256=sha256(base.read_bytes()).hexdigest(),worker_finish=status["finish"],
        missing_rounds=sorted(set(source["source"]["schedule"][str(slot)])-{int(x) for x in source["rounds"]})))
    temp=base.with_suffix(".tmp")
    if temp.exists():
        evidence["recovery"]["uncommitted_sha256"]=sha256(temp.read_bytes()).hexdigest()
    dest=ROOT/f"vol_clock_{slot}_probes.json"
    if dest.exists():assert json.loads(dest.read_bytes())==evidence
    else:write(dest,evidence,exclusive=True)
    print("Sealed",len(source["rounds"]),"completed rounds,",len(evidence["recovery"]["missing_rounds"]),"unobserved")
    return dest


if __name__=="__main__":recover(int(sys.argv[1]))
