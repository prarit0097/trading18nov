"""Single finite collector, hard-bound to one preregistered residual clock; public reads only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import time

from observer_clock import sample
from residual_forward import RUN,REG,filehash

ROOT=Path(__file__).resolve().parent;SCRATCH=Path("F:/Trade-research-scratch/aligned-pair-0535")
SLOT=1796276100

def wait_until(epoch):
    while time.time()<epoch:time.sleep(min(1,max(0,epoch-time.time())))

def stamp():
    return [time.time_ns(),time.monotonic_ns()]

def save(name,value):
    dest=SCRATCH/name;temp=dest.with_suffix(".tmp")
    temp.write_text(json.dumps(value,sort_keys=True,allow_nan=False),encoding="utf8");temp.replace(dest)

def probe():
    begin=stamp()
    with ThreadPoolExecutor(2) as p:rows=list(p.map(sample,("time.google.com","time.windows.com")))
    return dict(begin=begin,finish=stamp(),samples=rows)

def receipt():
    with closing(sqlite3.connect((RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        assert db.execute("SELECT hash FROM registration").fetchall()==[(filehash(REG),)]
        row=db.execute("SELECT payload FROM receipt WHERE slot=? AND phase='decision'",(SLOT,)).fetchone()
        if row is not None:
            raw=row[0];item=json.loads(raw)
            if item["status"]!="in_progress":
                return dict(payload=raw,sha256=sha256(raw.encode()).hexdigest(),observed=stamp())
    return dict(payload=None,observed=stamp())

def main():
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with (SCRATCH/"once.lock").open("x") as out:out.write(str(time.time()))
    t0=stamp();assert t0[0]/1e9<SLOT-35
    registration=json.loads((ROOT/"repricing_forward_registration.json").read_bytes())
    assert SLOT in registration["clocks"]
    cap=dict(slot=SLOT,registered=t0,protocol=filehash(ROOT/"aligned_pair_protocol.md"),
             recorder_sha256=sha256((ROOT/"passive_microtape.mjs").read_bytes()).hexdigest(),pid=os.getpid(),
             nominal_worker_end=SLOT+650,phases={})
    save("checkpoint.json",cap)
    wait_until(SLOT-35)
    assert time.time()<SLOT-30
    with (SCRATCH/"recorder_stdout.log").open("x") as logfile:
        recorder=subprocess.Popen(["node",str(ROOT/"passive_microtape.mjs"),str(SCRATCH),"680","40"],
                                  stdout=logfile,stderr=subprocess.STDOUT)
        cap["recorder_pid"]=recorder.pid;cap["start"]=stamp();save("checkpoint.json",cap)
        for name,epoch in (("entry",SLOT+30),("exit",SLOT+630)):
            wait_until(epoch-10)
            before=probe()
            cap["phases"][name]=dict(utc=epoch,before=before);save("checkpoint.json",cap)
            if name=="entry":
                wait_until(epoch-1);cap["decision"]=receipt();save("checkpoint.json",cap)
            wait_until(epoch+3);cap["phases"][name]["after"]=probe();save("checkpoint.json",cap)
        rc=recorder.wait(timeout=30)
        cap.update(returncode=rc,finish=stamp());save("checkpoint.json",cap)
        assert rc==0

if __name__=="__main__":main()
