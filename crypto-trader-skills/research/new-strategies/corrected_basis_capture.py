"""Finite public-market time measurements and durable pre-entry decisions on the shared tape."""
from datetime import datetime,timezone
from pathlib import Path
from time import time
import json
import sys

from aligned_pair_capture import probe,stamp,wait_until
from mark_convergence_capture import load_prefix
from mark_frontier_forward import persist
from residual_forward import filehash

ROOT=Path(__file__).resolve().parent
SPEC=ROOT/"corrected_basis_protocol.md"
PIN="b928b744f04e69c69e43b4569c1e991de0add2a5ab4ee8dceb7eeb244d448bc0"
SHARED=Path("F:/Trade-research-scratch/lead-roster-dec03")
SCRATCH=Path("F:/Trade-research-scratch/corrected-basis-dec03")
SLOTS=tuple(int(datetime(2026,12,3,17,m,tzinfo=timezone.utc).timestamp()) for m in (20,40))


def runstate(slot):
    folder=SCRATCH/str(slot)
    reg=json.loads((folder/"registration.json").read_bytes())
    return dict(start=reg["start"],probes={str(slot+i):json.loads((folder/f"probe-{i}.json").read_bytes())
                for i in (-130,-35,15,595) if (folder/f"probe-{i}.json").exists()})


def observe(slot):
    assert filehash(SPEC)==PIN and slot in SLOTS and time()<slot-130
    folder=SCRATCH/str(slot);folder.mkdir(parents=True,exist_ok=True)
    persist(folder/"registration.json",dict(slot=slot,protocol=PIN,start=stamp()))
    for offset in (-130,-35,15,27,595):
        wait_until(slot+offset)
        if offset!=27:
            persist(folder/f"probe-{offset}.json",probe())
            continue
        begin=stamp()
        try:
            from corrected_basis import assess,context
            rows=load_prefix(SHARED)
            state=runstate(slot)
            saved=assess(slot,context(rows,state))
            record=dict(begin=begin,seq=rows[-1]["observation_seq"],last_ms=rows[-1]["received_ms"],decision=saved)
        except Exception as e:
            record=dict(begin=begin,error=type(e).__name__,detail=str(e))
        persist(folder/"decision.json",record);persist(folder/"saved.json",dict(saved=stamp()))


if __name__=="__main__":
    observe(int(sys.argv[1]))
