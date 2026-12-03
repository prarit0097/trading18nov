"""Conditional four-coin quote opportunity by second; observations overlap within each tape."""
import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
import gzip
import json
from quote_queue import ROOT, SOURCES, calibrated, digest, direction, filehash, quote_snapshot, scenarios

DESIGN="2f294487725eed4ac4a9e12b3722beb5c1694fdadcdc8225656854225b865af0"


def audit(slot):
    tape=SOURCES[slot].read_bytes()
    source=json.loads(gzip.decompress(tape))
    rows=source["books_and_controls"]
    by_seq={r["observation_seq"]:r for r in rows}
    run=source["run"]
    probes=run.get("probes") or {k:v["before"] for k,v in run["phases"].items()}
    assert run["registered"][0] < (slot-35)*10**9
    assert source["recorder"]["terminal"]=="duration_reached"
    @lru_cache(None)
    def snapshot(t,which):
        interval=calibrated(probes[which],run["start"],t,True)["range_ms"]
        if interval is None or not (source["recorder"]["start_ms"]+interval[1] < t*1000 <
                                    source["recorder"]["nominal_end_ms"]+interval[0]):
            return {"usable":False,"reasons":["uncertain_recording_coverage"]}
        return quote_snapshot(t,which,probes,run,rows,by_seq)

    table=[]
    for t in range(slot+26,slot+42):
        decision=snapshot(t,"entry")
        entry=snapshot(t+1,"entry")
        exit_=snapshot(t+601,"exit")
        past=snapshot(t-2,"entry")
        sides=direction(past,decision,by_seq)
        status="priced"
        if not decision["usable"]:
            status="decision_missing"
        elif not entry["usable"]:
            status="attempt_missing"
        elif not exit_["usable"]:
            status="exit_missing"
        record=dict(t=t,status=status,direction=sides,decision=decision["usable"],entry=entry["usable"],exit=exit_["usable"])
        if status=="priced":
            outcomes=scenarios(entry,exit_,source["products"],dict(status="signal",directions=sides) if sides else None)
            arms=outcomes["all_16_retrospective"]
            okay={k:v for k,v in arms.items() if v["status"]=="priced_public_endpoint"}
            if not okay:
                record["status"]="all_directions_vetoed"
            record.update(risk_pass=len(okay),oracle=outcomes["best_hindsight_bound"],long=outcomes["always_long"],
                          candidate=outcomes["candidate"],mirror=outcomes["reverse"],directions=arms)
        table.append(record)
    results=[row for row in table if row["status"]=="priced"]
    counts=dict(status=dict(Counter(row["status"] for row in table)),signals=sum(row["direction"] is not None for row in table),
                decision=sum(row["decision"] for row in table),entry=sum(row["entry"] for row in table),
                exit=sum(row["exit"] for row in table),candidate_priced=sum(isinstance(r["candidate"],dict) and
                r["candidate"]["status"]=="priced_public_endpoint" for r in results))
    for cost in ("net","stress_net"):
        counts[cost]=dict(optimistic_positive=sum(Decimal(r["oracle"][cost][1])>0 for r in results),
                          pessimistic_positive=sum(Decimal(r["oracle"][cost][0])>0 for r in results),
                          highest_optimistic_usd=str(max(Decimal(r["oracle"][cost][1]) for r in results)) if results else None)
    return dict(slot=slot,protocol=DESIGN,source=digest(tape),summary=counts,table=table,orders=0,actual_net=None)


if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("slots",type=int,nargs="+",choices=list(SOURCES))
    assert filehash(ROOT/"quote_opportunity_protocol.md")==DESIGN
    for slot in arg.parse_args().slots:
        result=audit(slot)
        out=ROOT/f"quote_opportunity_{slot}_results.json"
        if out.exists():
            assert json.loads(out.read_bytes())==result
        else:
            out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
        print(slot,result["summary"])
