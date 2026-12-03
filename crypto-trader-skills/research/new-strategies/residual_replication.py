"""Reproduce a frozen Delta replication, with dates registered before requesting prices."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json
import sys

import residual_newdays as frozen
from collect import collect, utc
from replay import day
from round7_replay import deserialize, index

ROOT = frozen.ROOT
DAY = 86400
BLOCKS = (("nov_2025", "2025-11-01", "2025-12-01"), ("dec_2025", "2025-12-01", "2025-12-31"),
          ("jan_2026", "2026-01-16", "2026-01-31"))
REG = ROOT / "residual_replication_enrollment.json"
SUMMARY = ROOT / "residual_replication_results.json"
RAW = Path("F:/Trade-research-scratch/residual_replication_capture.json.gz")
FULL = Path("F:/Trade-research-scratch/residual_replication_full.json.gz")


def calendar(a,b):
    return [day(t) for t in range(utc(a),utc(b),DAY)]


def fingerprint(p):
    return sha256(p.read_bytes()).hexdigest()


def exclusions():
    seen = defaultdict(set)
    for f in (*frozen.PRIOR, "residual_newdays_capture.json.gz"):
        for block,streams in deserialize(ROOT/f).items():
            if f=="round9-delta.json.gz":
                seen[day(int(block))].add(f)
            for samples in streams.values():
                for d in {day(row["time"]) for row in samples}:
                    seen[d].add(f)
    for _, a,b in json.loads((ROOT/frozen.EARLY_STUDY).read_bytes())["blocks"] + list(frozen.MONTHS):
        for t in range(utc(a)-DAY,utc(b),DAY):
            seen[day(t)].add("previously requested early or original residual window")
    for d in calendar("2026-11-16","2026-12-04"):
        seen[d].add("reserved demo and forward validation period")
    return seen


def registration():
    seen=exclusions()
    original=json.loads(frozen.REGISTERED.read_bytes())
    lookup={p.name:p for p in [*(ROOT/n for n in original["hashes"]),frozen.engine.PRODUCTS,
                                frozen.engine.PROJECT/"crypto_skills/delta_plan.py"]}
    for name,digest in original["hashes"].items():
        assert fingerprint(lookup[name])==digest, ("Original research inputs changed",name)
    skipped={m:{d:sorted(seen[d]) for d in calendar(f"2026-{m}-16", f"2026-{m}-30")+[f"2026-{m}-30"]}
             for m in ("06","07","09")}
    if any(not sources for dates in skipped.values() for sources in dates.values()):
        raise ValueError("A preferred later date is still available")
    eligible={k:[d for d in calendar(a,b) if not seen[d]] for k,a,b in BLOCKS}
    expected=dict(blocks=BLOCKS, eligible=eligible, excluded_requested_later_dates=skipped,
                  original_registration_sha256=fingerprint(frozen.REGISTERED), original_code_sha256=fingerprint(ROOT/"residual_newdays.py"),
                  original_dependencies=original["hashes"], replication_code_sha256=fingerprint(Path(__file__)),
                  exclusions={k:{d:sorted(seen[d]) for d in calendar(a,b) if seen[d]} for k,a,b in BLOCKS},
                  dated_source_hashes={n:fingerprint(ROOT/n) for n in (*frozen.PRIOR,frozen.EARLY_STUDY,"residual_newdays_capture.json.gz")})
    return expected


def enroll():
    expected=registration()
    if REG.exists():
        old=json.loads(REG.read_bytes())
        assert old["frozen"]==json.loads(json.dumps(expected)), "Registration differs; stop"
    else:
        payload=dict(registered_utc=datetime.now(timezone.utc).isoformat(),frozen=expected)
        with REG.open("x",encoding="utf8",newline="\n") as f:
            f.write(json.dumps(payload,indent=2,sort_keys=True)+"\n")
    print(fingerprint(REG),[(k,len(v)) for k,v in expected["eligible"].items()])


def check_reg():
    x=json.loads(REG.read_bytes())["frozen"]
    if x!=json.loads(json.dumps(registration())):
        raise ValueError("Registered assumptions or evidence changed")
    return x


def validate(block, rows, products):
    tape=index(rows)
    for o in block["observations"]:
        t=o["t"]
        lag={s:{u:rs[u] for u in range(t-3900,t,300) if u in rs} for s,rs in tape.items()}
        label,proposal=frozen.propose(lag,t,products)
        assert label=="signal" and proposal[0]==o["sides"]
        if o["mark"] is not None:
            total=defaultdict(float)
            for s in frozen.ASSETS:
                a,b=[tape["MARK:"+s][u]["open"] for u in (t,t+600)]
                qty=float(products[s]["contract_value"])*3
                for k,sgn in (("candidate",o["sides"][s]),("long",1)):
                    total[k]+=qty*((b-a)*sgn-(a+b)*.00089)
            assert all(isclose(total[k],o["mark"][k],abs_tol=1e-8) for k in total)
    previous_exit=0; equity=0.;count=0;days=defaultdict(list)
    for b in block["baskets"]:
        assert b["entry"]>=previous_exit and len(b["legs"])==4
        previous_exit=b["exit"]; net=0.
        for leg in b["legs"]:
            a,x=leg["entry_price"],leg["exit_price"]
            qty=3*float(products[leg["symbol"]]["contract_value"])
            assert a==tape[leg["symbol"]][b["entry"]]["open"] and b["entry"]<=leg["exit"]<=b["entry"]+600
            for k,v in (("gross",qty*(x-a)*leg["side"]),("fee",qty*(x+a)*.00059),("drag",qty*(x+a)*.00030)):
                assert isclose(v,leg[k],abs_tol=1e-8)
            net+=leg["gross"]-leg["fee"]-leg["drag"]
        equity+=net;count+=net>0;days[day(b["entry"])].append(net)
    assert isclose(equity,block["metrics"]["net_usd"],abs_tol=1e-8) and count==block["metrics"]["wins"]
    return {d:{"trades":len(z),"wins":sum(v>0 for v in z),"net_usd":sum(z)} for d,z in days.items()}


def evaluate():
    spec=check_reg(); raw=deserialize(RAW)
    full={}; compact={}
    products=json.loads(frozen.engine.PRODUCTS.read_bytes())["products"]
    for name,a,b in BLOCKS:
        excluded=spec["exclusions"][name]
        result=frozen.evaluate(raw[name],utc(a),utc(b),excluded,products)
        daily=validate(result,raw[name],products)
        full[name]=result
        marks=[o["mark"] for o in result["observations"] if o["mark"] is not None]
        days=spec["eligible"][name]
        coverage={k:sum(day(x["time"]) in days for x in v) for k,v in raw[name].items()}
        compact[name]=dict(enrolled_dates=days,dates_with_all_streams=result["dates_with_all_streams"],bars_by_stream=coverage,
                           counters=result["counters"],qualification=result["passed"],closed_metrics=(result["metrics"] if result["baskets"] else None),
                           unresolved=result["unresolved"],settled_by_date=daily,mark_endpoints=len(marks),paired_control_settled=sum(c["status"]=="settled" for c in result["same_clock_long"]),
                           control_net_usd=sum(c["net"] for c in result["same_clock_long"] if c["net"] is not None) if result["same_clock_long"] else None,
                           mark_positive={k:sum(m[k]>0 for m in marks) for k in ("candidate","long")} if marks else None)
    FULL.write_bytes(gzip.compress(json.dumps(full,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    result=dict(registration_sha256=fingerprint(REG),capture_sha256=fingerprint(RAW),full_scored_output_sha256=fingerprint(FULL),
                raw_filename=RAW.name,full_filename=FULL.name,blocks=compact,orders_submitted=0)
    SUMMARY.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf8")
    print([(k,v["counters"],v["qualification"]) for k,v in compact.items()])


if __name__=="__main__":
    action=sys.argv[1]
    if action=="register":
        enroll()
    elif action=="collect":
        check_reg()
        collect(RAW,BLOCKS,(*frozen.ASSETS,*("MARK:"+s for s in frozen.ASSETS)))
    elif action=="score":
        evaluate()
    else:
        raise SystemExit("Use register, collect or score")
