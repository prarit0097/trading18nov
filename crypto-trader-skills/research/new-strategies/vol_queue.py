"""Join a separately witnessed volatility direction to the registered first-priced native basket."""
import argparse
from contextlib import closing
import gzip
import json
import sqlite3
from pathlib import Path

import abstention_verified as records
from aligned_pair import calibrated
import quote_queue as queue
from residual_forward import REG, RUN, filehash
import vol_forward
from vol_queue_witness import LOCAL, ROOT, SHA, SLOTS, SPEC

DISCOVERY=1796277900


def publish_json(path,obj):
    if path.exists():
        assert json.loads(path.read_bytes())==obj
        return
    with path.open("x",encoding="utf8") as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write("\n")


def save_witness(slot):
    if slot==DISCOVERY:
        source=json.loads(gzip.decompress(vol_forward.INPUT.read_bytes()))
        original,=[r["decision"] for r in source["rows"] if r["t"]==slot]
        public=dict(slot=slot,role="discovery",payload=original["raw"],sha256=original["sha256"],
                    registration=filehash(REG),observed=None)
    else:
        folder=LOCAL/str(slot)
        observed=json.loads((folder/"witness.json").read_bytes())
        registered=json.loads((folder/"registered.json").read_bytes())
        assert registered["at"][0]/1e9 < slot-35 and registered["slot"]==observed["slot"]==slot
        assert registered["protocol"]==observed["protocol"]==SHA and observed["registration"]==filehash(REG)
        public=dict(observed,registered_at=registered["at"],role="confirmation")
    if public["payload"] is not None:
        assert queue.digest(public["payload"].encode())==public["sha256"]
        if json.loads(public["payload"]).get("status")!="in_progress":
            with closing(sqlite3.connect((RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
                db.execute("BEGIN")
                assert db.execute("SELECT hash FROM registration").fetchall()==[(filehash(REG),)]
                original=db.execute("SELECT payload FROM receipt WHERE slot=? AND phase='decision'",(slot,)).fetchone()
                assert original==(public["payload"],)
    publish_json(ROOT/f"vol_queue_{slot}_witness.json",public)


def evaluate(slot,seal):
    assert filehash(SPEC)==SHA and slot in vol_forward.enroll()[0]
    wpath=ROOT/f"vol_queue_{slot}_witness.json"
    if seal:
        save_witness(slot)
    witness=json.loads(wpath.read_bytes())
    assert witness["slot"]==slot and witness["registration"]==filehash(REG)
    pack=queue.SOURCES[slot] if slot in queue.SOURCES else ROOT/f"vol_queue_{slot}_native.json.gz"
    if seal and slot not in queue.SOURCES:
        queue.seal(slot,pack,SHA)
    tape=json.loads(gzip.decompress(pack.read_bytes()))
    queued=queue.score(tape,slot,pack)
    if slot in queue.SOURCES:
        previous=json.loads((ROOT/f"quote_queue_{slot}_results.json").read_bytes())
        assert all(previous[k]==v for k,v in queued.items())
    else:
        publish_json(ROOT/f"vol_queue_{slot}_books.json",queued)
    ref=records.wrapper(witness["payload"].encode()) if witness["payload"] is not None else None
    raw=records.unpack(ref) if ref else None
    if ref:
        assert ref["sha256"]==witness.get("sha256")
    status="discovery_without_pre_entry_witness" if slot==DISCOVERY else "missing_or_late_witness"
    proven=False
    finish=None
    if raw and raw.get("status")!="in_progress":
        finish=raw["finished"]
        records.decision(slot,ref,finish,tape["products"])
        if slot!=DISCOVERY:
            run=tape["run"]
            bounds=calibrated(run["probes"]["entry"],run["start"],slot+30,True)["range_ms"]
            start=witness["started"][0]/1e9
            read=witness["observed"][0]/1e9
            stamp=witness["observed"]
            anchor=run["start"]
            same_clock=abs((stamp[0]-anchor[0])-(stamp[1]-anchor[1]))<=10_000_000
            proven=(same_clock and bounds is not None and slot+12<=start<slot+13 and finish<=read and start<=read and
                    read+bounds[1]/1000<slot+30 and
                    abs((witness["observed"][0]-witness["started"][0])-
                        (witness["observed"][1]-witness["started"][1]))<=10_000_000)
            if proven:
                status="observed_before_queue"
    feature=vol_forward.feature(slot,raw if raw and raw.get("status")!="in_progress" else None)
    direction=None
    if (proven or slot==DISCOVERY) and feature["state"]=="selected" and all(feature["directions"].values()):
        direction="".join("L" if feature["directions"][s]>0 else "S" for s in queue.SYMBOLS)
    arms=(queued["outcomes"] or {}).get("all_16_retrospective") or {}
    return dict(slot=slot,role=witness["role"],protocol=SHA,source=feature,source_sha256=witness.get("sha256"),
                witness_sha256=queue.digest(wpath.read_bytes()),source_finished=finish,witness_status=status,
                direction=direction,queue_decision=queued["decision"],queue_source_sha256=queued["source_sha256"],
                candidate=arms.get(direction),mirror=arms.get(direction.translate(str.maketrans("LS","SL"))) if direction else None,
                long=arms.get("LLLL"),orders=0,account_pnl=None)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("slots",type=int,nargs="+",choices=(DISCOVERY,*SLOTS))
    cli.add_argument("--seal",action="store_true")
    cli.add_argument("--witness-only",action="store_true")
    args=cli.parse_args()
    for slot in args.slots:
        if args.witness_only:
            save_witness(slot)
            continue
        result=evaluate(slot,args.seal)
        publish_json(ROOT/f"vol_queue_{slot}_results.json",result)
        print(slot,result["role"],result["source"]["state"],result["direction"],result["candidate"],result["witness_status"])
