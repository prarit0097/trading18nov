"""Read a genuinely contemporaneous original R6 decision and report the public handoff evidence."""
import json
from hashlib import sha256
from pathlib import Path
import sys
import time
from positioning_session_handoff_check import review
from round6_enrollment import registered_directory

def attend(slot,timeout=45):
    p=registered_directory(slot)/f"{slot}.json"
    limit=min(time.monotonic()+timeout,time.monotonic()+max(slot+60-time.time(),0))
    while not p.is_file() and time.monotonic()<limit:time.sleep(.12)
    if not p.is_file():return dict(slot=slot,status="pending" if time.time()<slot+60 else "missed")
    raw=p.read_bytes();row=json.loads(raw);checked=review(slot)
    assert raw==p.read_bytes()
    findings=row.get("findings",{}).get("large_trader_divergence",{})
    return dict(slot=slot,read_at=time.time(),receipt_sha256=sha256(raw).hexdigest(),original_observed=row.get("observed_at"),
                original_status=findings.get("status",row.get("status")),sides=findings.get("sides"),
                reasons=row.get("reasons"),handoff=checked)

def save_checked(receipt):
    if not receipt.get("receipt_sha256"):return
    f=Path("F:/Trade-research-scratch/r6-ny-tail-20261203")/f"attendance-{receipt['slot']}.json"
    if not f.exists():
        with f.open("x",encoding="utf8") as out:json.dump(receipt,out,sort_keys=True)
    else:
        prior=json.loads(f.read_bytes())
        assert prior["receipt_sha256"]==receipt["receipt_sha256"]


if __name__=="__main__":
    numbers=[arg for arg in sys.argv[1:] if arg!="--save"]
    r=attend(int(numbers[0]),float(numbers[1]) if len(numbers)>1 else 45)
    if "--save" in sys.argv:save_checked(r)
    print(json.dumps(r))
