"""Check one existing public R6 receipt locally, without a broker or account session."""
import argparse
from hashlib import sha256
import json
import time

from ioc_pilot import RULE, registration
from positioning_session_observer import sessions
from round6_enrollment import registered_directory, unpack


def review(slot, clock=time.time):
    windows=[(first,folder) for first,folder,_ in sessions() if slot in range(first,first+5400,300)]
    if len(windows)!=1:
        return {"status":"outside_these_two_registered_schedules"}
    if not slot%3600 or slot//3600!=(slot+600)//3600:
        return {"status":"funding_boundary_excluded"}
    now=clock()
    if now<slot or now>=slot+60:
        return {"status":"before_slot" if now<slot else "slot_expired"}
    try:
        folder=registered_directory(slot)
        path=folder/f"{slot}.json"
        if not path.is_file():
            return {"status":"public_receipt_pending"}
        raw=path.read_bytes()
        row=json.loads(raw)
        if row.get("status")=="missed_prefetch":
            return {"status":"missed_prefetch"}
        # This label permits local receipt verification only. The controller obtains the real account independently.
        evidence=unpack(registration("delta-demo-public-inspection",slot),clock())
        if clock()>=slot+60 or raw!=path.read_bytes():
            return {"status":"receipt_changed_or_expired_during_check"}
        return dict(status="public_signal_verified",family=RULE,slot=slot,expires_at=slot+60,
                    market_input_sha256=evidence["digest"],receipt_sha256=sha256(raw).hexdigest(),
                    requires_fresh_private_admission=True)
    except (OSError,KeyError,TypeError,ValueError):
        return {"status":"public_evidence_incomplete_or_vetoed"}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot",type=int,required=True)
    args=parser.parse_args()
    print(json.dumps(review(args.slot),sort_keys=True))
