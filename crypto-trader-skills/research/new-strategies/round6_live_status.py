"""Produce a compact, auditable snapshot from the bounded public observation receipts."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from round6_live import NAMES, SYMBOLS, decode, digest, save, utc
from round6_rules import propose


def check(row):
    ext=row["external"]
    for key,receipt in ext["receipts"].items():
        if digest(receipt["rows"])!=receipt["rows_sha256"]:
            raise ValueError("Changed REST response "+key)
        if key in ext["errors"]:
            continue
        sym,kind=key.split("/")
        decoded=decode(kind,sym,receipt,row["slot"]-2400,7)
        for t,fields in decoded.items():
            if digest(fields)!=ext["fingerprints"][f"{key}/{t}"]:
                raise ValueError("Changed measurement hash")
            if sym in ext["features"] and any(ext["features"][sym][(t-(row["slot"]-2400))//300][k]!=v for k,v in fields.items()):
                raise ValueError("Changed input value")
    h=row["history"]
    if len(ext["features"])==4 and all(h.get(s) and h[s][-1]["time"]==row["slot"]-300 for s in SYMBOLS):
        expected=propose(ext["features"], {s:h[s][-1]["close"] for s in SYMBOLS})
        if any(expected[n]!=row["findings"][n]["sides"] for n in NAMES):
            raise ValueError("Frozen signal differs")
    if digest([ext["features"],h,row["products"],row["books"]])!=row["market_input_sha256"]:
        raise ValueError("Changed market input hash")


def summarize(folder):
    setup=json.loads((folder/"schedule.json").read_bytes())
    slots=[]
    counts={n:Counter() for n in NAMES}
    reasons=Counter()
    for t in range(setup["first"],setup["last"]+1,300):
        path=folder/f"{t}.json"
        if not path.exists():
            continue
        row=json.loads(path.read_bytes())
        if row["slot"]!=t:
            raise ValueError("Slot identity mismatch")
        rec=dict(slot_utc=utc(t),receipt_sha256=sha256(path.read_bytes()).hexdigest())
        if "external" in row:
            check(row)
            for n,r in row["findings"].items():
                counts[n][r["status"]]+=1
            reasons.update(row["reasons"])
            rec.update(reasons=row["reasons"],binance_complete=len(row["external"]["features"]),
                       fresh_books=sum(b["fresh"] for b in row["books"].values()),
                       external_prefetch_finished_seconds_before_slot=t-row["external"]["finished"],
                       seconds_after_slot=row["seconds_after_slot"],findings=row["findings"],
                       errors={k:list(v) for k,v in row["errors"].items()},binance_errors=row["external"]["errors"])
        else:
            rec["status"]=row["status"]
            reasons.update([row["status"]])
        slots.append(rec)
    return dict(registered_slots=setup["slots"],first_utc=utc(setup["first"]),last_utc=utc(setup["last"]),
                source_versions=setup["versions"],receipts=len(slots),reasons=reasons,counts=counts,slots=slots,
                settled_or_filled_baskets=0, win_rate=None, net_pnl=None)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    result=summarize(args.directory)
    if args.output:
        save(args.output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ("slots","source_versions")},indent=2))
