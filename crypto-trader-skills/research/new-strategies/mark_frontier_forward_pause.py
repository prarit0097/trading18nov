"""Checkpoint previously recorded public data and durable decisions after an owner pause."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
import gzip
import json

from mark_convergence import save_json
from mark_frontier_forward import PIN,ROOT,SCRATCH
from mark_frontier_forward_checks import digest,pack


def checkpoint():
    slot=1796312400
    folder=SCRATCH/str(slot)
    child,=folder.glob("run-*")
    rows=[];chunks=[]
    files=sorted(child.glob("*.jsonl.gz"))+sorted(child.glob("*.open.jsonl"))
    for f in files:
        body=f.read_bytes()
        raw=gzip.decompress(body) if f.suffix==".gz" else body
        lines=raw.split(b"\n")
        rows.extend(json.loads(line) for line in lines[:-1])
        chunks.append(dict(file=f.name,sha256=digest(body),complete_rows=len(lines)-1,
                           incomplete_trailing_bytes=len(lines[-1])))
    assert rows and all(r["observation_seq"]==i for i,r in enumerate(rows,1))
    assert all(x["received_ms"]<=y["received_ms"] for x,y in zip(rows,rows[1:]))
    run=json.loads((folder/"capture.json").read_bytes());assert run["slot"]==slot and run["protocol"]==PIN
    receipts=[]
    for t in range(slot+25,slot+45):
        paths=[folder/f"frontier-{kind}-{t}.json" for kind in ("decision","saved")]
        receipts.append(dict(t=t,decision=json.loads(paths[0].read_bytes()) if paths[0].exists() else None,
                             saved=json.loads(paths[1].read_bytes()) if paths[1].exists() else None,
                             hashes=[digest(p.read_bytes()) if p.exists() else None for p in paths]))
    payload=dict(slot=slot,protocol=PIN,run=run,source_chunks=chunks,rows=rows,live_receipts=receipts)
    target=ROOT/f"mark_frontier_forward_{slot}_partial.json.gz"
    pack(target,payload)
    retained=json.loads(gzip.decompress(target.read_bytes()));assert retained==payload
    observed=[r["decision"] for r in receipts if r["decision"] and r["saved"]]
    reported=[e for e in observed if e.get("row",{}).get("room") is not None and Decimal(e["row"]["room"])>0]
    report=dict(slot=slot,protocol=PIN,reason="owner_pause",status="interrupted",terminal_capture=False,
                stop_processes_verified_at="2026-12-03T15:40:52.3449221Z",
                last_recorded_utc=datetime.fromtimestamp(rows[-1]["received_ms"]/1000,timezone.utc).isoformat(),
                last_received_ms=rows[-1]["received_ms"],records=len(rows),types=dict(Counter(r["kind"] for r in rows)),
                partial_sha256=digest(target.read_bytes()),raw_chunks=chunks,scheduled_live_decisions=20,
                durable_decisions=len(observed),positive_live_decisions_before_validation=len(reported),
                first_positive_reported=reported[0]["row"] if reported else None,terminal_exit_observed=False,
                endpoint_pnl=None,orders=0,account_pnl=None)
    save_json(ROOT/f"mark_frontier_forward_{slot}_pause.json",report)
    print(json.dumps(report))


if __name__=="__main__":
    checkpoint()
