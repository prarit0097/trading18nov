"""Collect public evidence for the one new study. This entry point has no private transport."""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction as F
from pathlib import Path
from hashlib import sha256
import gzip
import argparse
import json
import os
import time

from aligned_pair_capture import stamp,wait_until
from mark_convergence_capture import load_prefix
from mark_frontier_forward import persist
from mark_frontier_checks import Oracle
from quote_queue_capture import capture,SCRATCH
from frontier_ioc_evidence import PROTOCOL,ROOT,SLOT,REG_SHA,registration,file_hash,prefix_sha,lineage,evidence,choose,insist,split

FOLDER=SCRATCH/str(SLOT)


def checkpoint_name(phase,t):
    return FOLDER/f"frontier-ioc-{phase}-{t}.json"


def initial_observation():
    run=json.loads((FOLDER/"capture.json").read_bytes())
    manifests=list(FOLDER.glob("run-*/status.json"))
    insist(len(manifests)==1,"No unique native stream")
    rec=json.loads(manifests[0].read_bytes());lineage(SLOT,run,rec)
    if not rec["terminal"]:
        return run,rec,load_prefix(FOLDER)
    root=manifests[0].parent
    chunks=rec["chunks"]
    insist(chunks and [v["file"] for v in chunks]==[p.name for p in sorted(root.glob("*.jsonl.gz"))],
           "Missing or reordered sealed chunks")
    rows=[]
    for chunk in chunks:
        data=(root/chunk["file"]).read_bytes()
        insist(sha256(data).hexdigest()==chunk["sha256"],"Changed compressed recording")
        raw=gzip.decompress(data)
        part=raw.splitlines()
        insist(sha256(raw).hexdigest()==chunk["uncompressed_sha256"] and len(part)==chunk["rows"],
               "Changed decompressed recording")
        rows.extend(json.loads(line) for line in part)
    return run,rec,rows


def witnessed(t,phase,candidate=None):
    began=stamp()
    run,rec,rows=initial_observation()
    row,_,_,_=evidence(rows,run,t)
    if phase=="decision":view={"row":row}
    else:view=choose(rows,run,candidate,t)
    data=dict(study_registration=REG_SHA,slot=SLOT,t=t,phase=phase,began=began,
              seq=len(rows),last_ms=rows[-1]["received_ms"],prefix_sha256=prefix_sha(rows),
              run_start=run["start"],payload=view)
    doc=checkpoint_name(phase,t)
    persist(doc,data)
    saved=stamp()
    persist(checkpoint_name(phase+"-saved",t),dict(t=t,study_registration=REG_SHA,sha256=file_hash(doc),saved=saved))
    return view


def verify_one(t,phase,rows,run,limit,candidate=None):
    if phase=="decision":
        insist(SLOT+25<=t<=SLOT+44 and candidate is None and limit==t+10,"Unexpected decision clock")
    else:
        insist(phase=="attempt" and candidate is not None and SLOT+25<=candidate<=SLOT+44 and
               t==candidate+10 and limit==SLOT+60,"Unexpected attempt clock")
    path=checkpoint_name(phase,t)
    receipt=json.loads(path.read_bytes())
    stampdoc=json.loads(checkpoint_name(phase+"-saved",t).read_bytes())
    insist(receipt["t"]==stampdoc["t"]==t and receipt["slot"]==SLOT and receipt["phase"]==phase and
           receipt["study_registration"]==stampdoc["study_registration"]==REG_SHA and
           receipt["run_start"]==run["start"] and stampdoc["sha256"]==file_hash(path),"Different immutable witness")
    n=receipt["seq"]
    insist(type(n) is int and 0<n<=len(rows),"Invalid immutable prefix length")
    part=rows[:n]
    insist(part[-1]["received_ms"]==receipt["last_ms"] and prefix_sha(part)==receipt["prefix_sha256"],"Prefix digest mismatch")
    base,marks=split(part,run);oracle=Oracle(base,marks)
    bounds=oracle.clock(t)[1];stop=oracle.clock(limit)[1]
    early,late=receipt["began"],stampdoc["saved"];anchor=run["start"]
    consistency=all(abs((p[0]-anchor[0])-(p[1]-anchor[1]))<=10_000_000 for p in (early,late))
    insist(bounds and stop and consistency and early[1]<=late[1] and early[0]<=late[0] and
           F(early[0],10**9)+bounds[0]/1000>t and F(late[0],10**9)+stop[1]/1000<limit and
           part[-1]["received_ms"]<=F(late[0],10**6),"Late or unverifiable source")
    insist(part[-1]["received_ms"]+bounds[0]>t*1000,"Witness tail did not cover latest possible cutoff")
    def reconstruct(packet_rows):
        if phase=="decision":return {"row":evidence(packet_rows,run,t)[0]}
        return choose(packet_rows,run,candidate,t)
    computed=reconstruct(part)
    insist(computed==receipt["payload"]==reconstruct(rows),"Replayed decision differs from original prefix")
    return computed


def observed_candidate(rows,run):
    from decimal import Decimal
    for t in range(SLOT+25,SLOT+45):
        v=verify_one(t,"decision",rows,run,t+10)["row"]
        if v["room"] is not None and Decimal(v["room"])>0:
            insist(v["code"] and v["clock"] and v["books"] and v["marks"],"Incomplete positive signal")
            return t
    return None


def inspect():
    run,rec,rows=initial_observation()
    t=observed_candidate(rows,run)
    if t is None:return dict(status="no_first_positive")
    v=verify_one(t+10,"attempt",rows,run,SLOT+60,candidate=t)
    return dict(study=REG_SHA,first=t,attempt=t+10,deadline=SLOT+60,view=v,
                decision_sha=file_hash(checkpoint_name("decision",t)),attempt_sha=file_hash(checkpoint_name("attempt",t+10)))


def observe():
    from decimal import Decimal
    for t in range(SLOT+25,SLOT+45):
        wait_until(t+2)
        view=witnessed(t,"decision")
        row=view["row"]
        if row["room"] is not None and Decimal(row["room"])>0:
            wait_until(t+12)
            witnessed(t+10,"attempt",candidate=t)
            break
    v=inspect()
    persist(FOLDER/"frontier-ioc-public-review.json",v)


def main():
    ap=argparse.ArgumentParser();ap.add_argument("command",choices=["check","inspect","observe"])
    cmd=ap.parse_args().command
    registration()
    if cmd=="check":print("New public-only schedule verified",SLOT);return
    if cmd=="inspect":print(inspect());return
    insist(time.time()<SLOT-35,"Retired or late observation")
    with ThreadPoolExecutor(2) as pool:
        collect=pool.submit(capture,SLOT,PROTOCOL)
        witness=pool.submit(observe)
        collect.result();witness.result()


if __name__=="__main__":main()
