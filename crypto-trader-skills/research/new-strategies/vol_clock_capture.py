"""Finite, two-window public NTP evidence collection; no account or market socket."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import sys
import time
import uuid

from aligned_pair_capture import probe, stamp
from observer_clock import classify

ROOT = Path(__file__).resolve().parent
SCRATCH = Path("F:/Trade-research-scratch/vol-clock-0635-0705")
REG = ROOT/"vol_clock_registration.json"
STATE = SCRATCH/"private_state.json"
LOCK = SCRATCH/"once.lock"
STOP = SCRATCH/"stop.request"
SLOTS = (1796279700, 1796281500)
SCHEDULE = {s: list(range(s+15,s+616,60)) for s in SLOTS}
PROTOCOL = "8dd21c4c2ecb6eed40e7068cbc1dab4ef9681d5f2f6191905cd4bb6e37293711"


def normalized(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def identity():
    files = ("vol_clock_protocol.md","vol_clock_capture.py","aligned_pair_capture.py","observer_clock.py")
    hashes = {name:normalized(ROOT/name) for name in files}
    assert hashes["vol_clock_protocol.md"] == PROTOCOL
    return dict(files=hashes,schedule={str(s):v for s,v in SCHEDULE.items()},providers=["time.google.com","time.windows.com"])


def write(path, value, exclusive=False):
    text = json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
    if exclusive:
        with path.open("x",encoding="utf8",newline="\n") as out:
            out.write(text+"\n")
    else:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(text+"\n",encoding="utf8")
        tmp.replace(path)


def registration(create=False):
    if create:
        assert time.time() < SLOTS[0]
        write(REG, dict(identity=identity(), registered=stamp()), exclusive=True)
    record = json.loads(REG.read_bytes())
    assert record["identity"] == identity() and record["registered"][0] < SLOTS[0]*10**9
    return record


def measure():
    record = probe()
    record["per_provider"] = [classify(s) for s in record["samples"]]
    return record


def run():
    reg=registration()
    assert time.time() < SLOTS[0]+15
    SCRATCH.mkdir(exist_ok=True,parents=True)
    token=uuid.uuid4().hex
    with LOCK.open("x",encoding="ascii") as out:out.write(token)
    state=dict(token=token,pid=os.getpid(),created=stamp(),source=normalized(Path(__file__)),stage="waiting",slot=None)
    write(STATE,state)
    book={}
    def stopped():
        return STOP.exists() and STOP.read_text(encoding="ascii")==token
    try:
        with ThreadPoolExecutor(1) as pool:
            for slot in SLOTS:
                state.update(slot=slot,stage="waiting");write(STATE,state)
                while time.time()<slot+5 and not stopped():time.sleep(min(.25,slot+5-time.time()) if time.time()<slot+5 else .001)
                if stopped():break
                state["stage"]="collecting";write(STATE,state)
                book=dict(slot=slot,source=reg["identity"],registered=reg["registered"],begin=stamp(),rounds={},heartbeats=[],terminal=None)
                path=SCRATCH/f"{slot}.json";next_beat=0;pending=None;target=None;grid=iter(SCHEDULE[slot]);next_due=next(grid,None)
                while time.time()<slot+647 and not stopped():
                    now=time.time()
                    if time.monotonic()>=next_beat:
                        book["heartbeats"].append(stamp());next_beat=time.monotonic()+.8;write(path,book)
                    if pending is not None and pending.done():
                        book["rounds"][str(target)]=pending.result();pending=None;write(path,book)
                    if next_due is not None and now>=next_due:
                        if now>next_due+2 or pending is not None:
                            book["rounds"][str(next_due)]=dict(error="missed_fixed_start",finish=stamp())
                        else:
                            target=next_due;pending=pool.submit(measure)
                        next_due=next(grid,None)
                    time.sleep(.08)
                if pending is not None:book["rounds"][str(target)]=pending.result()
                book.update(finish=stamp(),terminal="quota_or_owner_stop" if stopped() else "fixed_deadline")
                write(path,book)
                if stopped():break
    finally:
        state.update(stage="terminal",finish=stamp(),terminal="quota_or_owner_stop" if stopped() else
                     "error" if sys.exc_info()[0] else "fixed_deadline")
        write(STATE,state)


def stop(pid):
    state=json.loads(STATE.read_bytes())
    assert state["pid"]==pid and state["source"]==normalized(Path(__file__)) and LOCK.read_text(encoding="ascii")==state["token"]
    if state["stage"]!="terminal" and not STOP.exists():
        with STOP.open("x",encoding="ascii") as out:out.write(state["token"])


def seal(slot):
    registration()
    assert slot in SLOTS
    row=json.loads((SCRATCH/f"{slot}.json").read_bytes())
    assert row["slot"]==slot and row["terminal"] in ("fixed_deadline","quota_or_owner_stop")
    assert set(row["rounds"])<={str(t) for t in SCHEDULE[slot]}
    if row["terminal"]=="fixed_deadline":assert len(row["rounds"])==11
    assert row["source"]==identity()
    public=ROOT/f"vol_clock_{slot}_probes.json"
    if public.exists():assert json.loads(public.read_bytes())==row
    else:write(public,row,exclusive=True)
    return public


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("register","check","run","seal","stop"))
    parser.add_argument("value",nargs="?",type=int)
    args=parser.parse_args()
    if args.action in ("register","check"):
        print(registration(args.action=="register"))
    elif args.action=="run":run()
    elif args.action=="stop":stop(args.value)
    else:print(seal(args.value))
