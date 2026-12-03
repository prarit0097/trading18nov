"""Summarize original public NY receipts and the contemporary read-only handoff checks."""
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

from ioc_pilot import RULE
from round6_enrollment import registered_directory
from round6_live import digest
from round6_rules import propose

ROOT=Path(__file__).resolve().parent
FIRST=1796307900
RESUMED_SLOTS=tuple(range(1796310600,1796313001,300))
PACK=ROOT/"r6_ny_tail_source.json.gz"
RESULT=ROOT/"r6_ny_tail_results.json"
LOCAL=Path("F:/Trade-research-scratch/r6-ny-tail-20261203")


def surface():
    folder=registered_directory(FIRST)
    receipts={};reads={}
    for t in range(FIRST,FIRST+5400,300):
        source=folder/f"{t}.json"
        if source.exists():receipts[str(t)]=source.read_bytes().decode()
        path=LOCAL/f"attendance-{t}.json"
        if path.exists():reads[str(t)]=json.loads(path.read_bytes())
    return dict(schedule=(folder/"schedule.json").read_bytes().decode(),receipts=receipts,reads=reads)


def calculate(p):
    assert sha256(p["schedule"].encode()).hexdigest()=="41abaf800216ac8dd547cfd1871d43091fcd82cc0c2f00648dccba15931a47f9"
    schedule=json.loads(p["schedule"])
    assert schedule["first"]==FIRST and schedule["last"]==RESUMED_SLOTS[-1] and schedule["slots"]==18
    entries={}
    for t in range(FIRST,FIRST+5400,300):
        key=str(t)
        eligible=t%3600!=0 and t//3600==(t+600)//3600
        row=dict(time_eligible=eligible,slot_utc=datetime.fromtimestamp(t,timezone.utc).isoformat())
        entries[key]=row
        if key not in p["receipts"]:
            row["status"]="unobserved_during_pause" if t<RESUMED_SLOTS[0] else "not_yet_observed"
            continue
        assert t in RESUMED_SLOTS
        raw=p["receipts"][key]
        data=json.loads(raw)
        assert data["slot"]==t and data["orders"]==data["real_fills"]==0 and t<=data["observed_at"]<=t+60
        f=data["external"]["features"]
        assert digest([f,data["history"],data["products"],data["books"]])==data["market_input_sha256"]
        latest={s:bars[-1]["close"] for s,bars in data["history"].items() if bars and bars[-1]["time"]==t-300}
        sides=propose(f,latest)[RULE] if len(f)==len(latest)==4 else None
        finding=data["findings"][RULE]
        assert finding["sides"]==sides
        receipt_sha=sha256(raw.encode()).hexdigest()
        row.update(status=finding["status"],sides=sides,receipt_sha256=receipt_sha,
                   observed_at=data["observed_at"],reasons=data["reasons"],source_errors=data["errors"],
                   book_age_seconds={s:round(data["observed_at"]-q["exchange_at"],6) for s,q in data["books"].items()},
                   stale_books=[s for s,q in data["books"].items() if not q["fresh"]])
        audit=p["reads"].get(key)
        if not audit:row["handoff"]="not_witnessed";continue
        assert audit["receipt_sha256"]==receipt_sha and audit["original_observed"]==row["observed_at"] and audit["sides"]==sides
        row.update(handoff=audit["handoff"]["status"],read_at=audit["read_at"],read_before_expiry=row["observed_at"]<=audit["read_at"]<t+60)
        if row["handoff"]=="public_signal_verified":
            assert row["read_before_expiry"] and eligible and sides and not row["reasons"] and not any(data["errors"].values())
        elif not eligible:assert row["handoff"]=="funding_boundary_excluded"
    return dict(status_counts=Counter(q["status"] for q in entries.values()),slots=entries,orders_by_observer=0)


if __name__=="__main__":
    if "--seal" in sys.argv:
        p=surface()
        assert set(p["receipts"])==set(p["reads"])==set(map(str,RESUMED_SLOTS))
        raw=json.dumps(p,separators=(",",":"),sort_keys=True).encode()
        if PACK.exists():assert gzip.decompress(PACK.read_bytes())==raw
        else:PACK.write_bytes(gzip.compress(raw,mtime=0))
    else:p=json.loads(gzip.decompress(PACK.read_bytes()))
    out=calculate(p)
    out["source_sha256"]=sha256(PACK.read_bytes()).hexdigest()
    if "--seal" in sys.argv and not RESULT.exists():
        RESULT.write_text(json.dumps(out,sort_keys=True,indent=2,allow_nan=False)+"\n",encoding="utf8")
    assert json.loads(RESULT.read_bytes())==out
    print(out["status_counts"])
