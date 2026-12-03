"""One-shot successor for the unstarted 07:05 clock cohort. All journal entries are exclusive."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import time
import uuid

from vol_clock_capture import ROOT,SCHEDULE,SLOTS,identity,measure,normalized,registration,stamp,write

SLOT=SLOTS[-1]
DIR=Path("F:/Trade-research-scratch/vol-clock-0705-replacement")
REG=ROOT/"vol_clock_replacement_registration.json"


def load(path):
    return json.loads(path.read_bytes())


def registry(create=False):
    original=registration()
    metadata=dict(original=original,slot=SLOT,schedule=SCHEDULE[SLOT],program=normalized(Path(__file__)),
                  supplement=normalized(ROOT/"vol_clock_replacement_protocol.md"))
    if create:
        assert time.time()<SLOT
        write(REG,dict(metadata=metadata,registered=stamp()),exclusive=True)
    row=load(REG)
    assert row["metadata"]==metadata and row["registered"][0]<SLOT*10**9
    return row


def copy_once(path,value):
    # Keep partials after any failure; expose each complete pathname only once.
    temp=path.with_suffix(".partial")
    with temp.open("x",encoding="utf8",newline="\n") as f:
        json.dump(value,f,sort_keys=True,separators=(",",":"),allow_nan=False)
        f.write("\n");f.flush();os.fsync(f.fileno())
    # The target must not already exist; Windows rename fails on an existing destination.
    assert not path.exists()
    os.link(temp,path)
    # This temporary path is private and unique. Nothing opens it for monitoring.
    temp.unlink()


def run():
    registry()
    assert time.time()<SLOT
    DIR.mkdir(exist_ok=True,parents=True)
    token=uuid.uuid4().hex
    copy_once(DIR/"lease.json",dict(pid=os.getpid(),token=token,program=normalized(Path(__file__)),started=stamp(),slot=SLOT))
    def stopped():
        try:return load(DIR/"stop.json")==dict(token=token)
        except FileNotFoundError:return False
    terminal="error"
    try:
        while time.time()<SLOT+5 and not stopped():time.sleep(.2)
        if stopped():terminal="quota_or_owner_stop";return
        copy_once(DIR/"start.json",dict(start=stamp()))
        index=0;due=iter(SCHEDULE[SLOT]);target=next(due,None);current=None;work=None;heartbeat=0
        with ThreadPoolExecutor(1) as pool:
            while time.time()<SLOT+647 and not stopped():
                now=time.time()
                if time.monotonic()>=heartbeat:
                    copy_once(DIR/f"beat-{index:04}.json",stamp())
                    index+=1;heartbeat=time.monotonic()+.78
                if work is not None and work.done():
                    copy_once(DIR/f"round-{current}.json",work.result());work=None
                if target is not None and now>=target:
                    if now>target+2 or work is not None:
                        copy_once(DIR/f"round-{target}.json",dict(error="missed_fixed_start",finish=stamp()))
                    else:current=target;work=pool.submit(measure)
                    target=next(due,None)
                time.sleep(.08)
            if work is not None:copy_once(DIR/f"round-{current}.json",work.result())
        terminal="quota_or_owner_stop" if stopped() else "fixed_deadline"
    finally:copy_once(DIR/"terminal.json",dict(terminal=terminal,finish=stamp()))


def stop(pid):
    lease=load(DIR/"lease.json")
    assert lease["pid"]==pid and lease["slot"]==SLOT and lease["program"]==normalized(Path(__file__))
    if not (DIR/"terminal.json").exists() and not (DIR/"stop.json").exists():
        copy_once(DIR/"stop.json",dict(token=lease["token"]))


def seal():
    reg=registry();term=load(DIR/"terminal.json")
    start=load(DIR/"start.json") if (DIR/"start.json").exists() else {}
    beats=[load(f) for f in sorted(DIR.glob("beat-*.json"))]
    rounds={str(t):load(DIR/f"round-{t}.json") for t in SCHEDULE[SLOT] if (DIR/f"round-{t}.json").exists()}
    if term["terminal"]=="fixed_deadline":assert len(rounds)==11 and beats and start
    obj=dict(slot=SLOT,source=identity(),registered=reg["registered"],replacement_registration=sha256(REG.read_bytes()).hexdigest(),
             begin=start.get("start"),heartbeats=beats,rounds=rounds,**term)
    if term["terminal"]=="error":
        obj["terminal"]="interrupted_collector";obj["worker_finish"]=obj["finish"];obj["finish"]=beats[-1] if beats else reg["registered"]
    public=ROOT/f"vol_clock_replacement_{SLOT}_probes.json"
    if public.exists():assert load(public)==obj
    else:write(public,obj,exclusive=True)
    print(public)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("register","check","run","stop","seal"));parser.add_argument("pid",type=int,nargs="?")
    a=parser.parse_args()
    if a.action in ("register","check"):print(registry(a.action=="register")["registered"])
    elif a.action=="run":run()
    elif a.action=="stop":stop(a.pid)
    else:seal()
