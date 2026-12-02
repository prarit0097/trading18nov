"""Verify a sealed successor segment without carrying inventory across a disconnect."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import r8_replay

DIR=Path(__file__).resolve().parent
EXPECTED_RUN="run-1796243599657-3008"
OLD=DIR/"round8-results.json"
S=r8_replay.SYMBOLS
INTERVAL=900000
BREAKS={"book_gap","book_stale","connection_end","connection_open","subscription_error","invalid_market_message"}


def utc(ms):
    return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat()


def digest(buf):
    return sha256(buf).hexdigest()


def verify_freeze():
    previous=json.loads(OLD.read_bytes())
    files={"replay_sha256":Path(r8_replay.__file__), "protocol_sha256":DIR/"r8-protocol.md",
           "product_snapshot_sha256":r8_replay.PRODUCTS}
    if any(digest(path.read_bytes())!=previous[k] for k,path in files.items()):
        raise ValueError("Stored protocol, replay or product fingerprint differs")
    if previous["cohorts"]["prospective"]["clocks"][-1]["status"]!="unresolved":
        raise ValueError("Predecessor exposure has different status")
    return previous


def audit(root, status):
    first_boundary=((status["start_ms"]+INTERVAL-1)//INTERVAL)*INTERVAL
    slots=list(range(first_boundary,status["nominal_end_ms"]+1,INTERVAL))
    points=sorted({t+d for t in slots for d in (-60000,0,250)})
    books={t:{} for t in points}
    latest={t:{} for t in points}
    breaks={s:[] for s in S}
    counts={s:Counter() for s in S}
    connections=set()
    seq=0
    first=end=None
    hashes={}
    for chunk in status["chunks"]:
        name=chunk["file"]
        if Path(name).name!=name or name in hashes:
            raise ValueError("Invalid chunk identity")
        raw=(root/name).read_bytes()
        expanded=gzip.decompress(raw)
        if digest(raw)!=chunk["sha256"] or digest(expanded)!=chunk["uncompressed_sha256"]:
            raise ValueError("Compressed or expanded hash mismatch")
        hashes[name]=chunk["sha256"]
        lines=expanded.splitlines()
        if len(lines)!=chunk["rows"]:
            raise ValueError("Manifest row count differs")
        for line in lines:
            row=json.loads(line)
            if row["observation_seq"]!=seq+1:
                raise ValueError("Missing or reordered observation sequence")
            seq+=1
            received=row["received_ms"]
            first=received if first is None else min(first,received)
            end=received if end is None else max(end,received)
            conn=row["connection"]
            connections.add(conn)
            sym=row.get("symbol")
            kind=row["kind"]
            if kind=="control" and row["event"] in BREAKS:
                for s in ([sym] if sym in S else S):
                    breaks[s].append(received)
            if sym not in S:
                continue
            counts[sym][kind]+=1
            if kind=="trade" and row.get("ambiguous_repeat"):
                counts[sym]["ambiguous_trade"]+=1
            if kind!="book":
                continue
            obs=max(received,(row["publish_us"]+999)//1000,(row["exchange_us"]+999)//1000)
            for point in points:
                # Book evidence older than 15 s suffices only as missing/stale.
                if not point-15000<=obs<=point:
                    continue
                key=(obs,seq)
                if sym not in latest[point] or key>latest[point][sym][0]:
                    latest[point][sym]=(key,row)
                if not row["fresh"] or any(not -2000000<=1000*received-row[k]<=3000000 for k in ("publish_us","exchange_us")):
                    continue
                if sym not in books[point] or key>books[point][sym][0]:
                    books[point][sym]=(key,row)
    products=json.loads(r8_replay.PRODUCTS.read_bytes())["products"]
    details={}
    for t in slots:
        if end is None or t>end:
            continue
        endpoints={}
        ranks={}
        for s in S:
            points_for_s={}
            for desc,p in (("old",t-60000),("decision",t),("activation",t+250)):
                item=books[p].get(s)
                last=latest[p].get(s)
                row=item[1] if item else None
                tick=D(products[s]["tick_size"])
                usable=bool(row and p-row["received_ms"]<=3000 and
                            all(0<=p*1000-row[k]<=3000000 for k in ("publish_us","exchange_us")) and
                            D(row["bid"])<D(row["ask"]) and all(D(row[k])%tick==0 for k in ("bid","ask")) and
                            min(D(row["bid_contracts"]),D(row["ask_contracts"]))>=3)
                points_for_s[desc]=dict(eligible=usable,connection=row["connection"] if row else None,
                    last_raw_exchange_age_ms=(p*1000-last[1]["exchange_us"])/1000 if last else None,
                    last_raw_receipt_age_ms=p-last[1]["received_ms"] if last else None,
                    seq=row["observation_seq"] if usable else None)
            a,b=points_for_s["old"],points_for_s["decision"]
            continuous=not any(t-60000<v<=t for v in breaks[s])
            if a["eligible"] and b["eligible"] and a["connection"]==b["connection"] and continuous:
                old,now=books[t-60000][s][1],books[t][s][1]
                ranks[s]=float(10000*((D(now["bid"])+D(now["ask"]))/(D(old["bid"])+D(old["ask"]))-1))
            points_for_s["history_continuous"]=continuous
            endpoints[s]=points_for_s
        details[utc(t)]=dict(endpoints=endpoints,midpoint_returns_bp=ranks,
                              full_four_history=len(ranks)==4,
                              spread_bp=max(ranks.values())-min(ranks.values()) if len(ranks)==4 else None)
    return dict(first_ms=first,end_ms=end,records=seq,counts=counts,connections=sorted(connections),
                sealed_sha256=hashes,endpoint_audit=details)


def evaluate(root):
    old=verify_freeze()
    status=json.loads((root/"status.json").read_bytes())
    if (root.name!=EXPECTED_RUN or status["source"]!="wss://socket-ind-pub.testnet.deltaex.org" or
        set(status["symbols"])!=set(S) or status["start_ms"]<=old["end_ms"]):
        raise ValueError("Wrong successor or overlapping capture")
    # The writer may seal another chunk while reading. Pin one manifest and only its immutable chunks.
    with TemporaryDirectory(prefix="r8-read-",dir=root.parent) as temp:
        snapshot=Path(temp)
        (snapshot/"status.json").write_text(json.dumps(status),encoding="utf8")
        for chunk in status["chunks"]:
            name=chunk["file"]
            if Path(name).name!=name:
                raise ValueError("Invalid manifest")
            os.link(root/name,snapshot/name)
        evidence=audit(snapshot,status)
        if not evidence["records"]:
            raise ValueError("No sealed observations")
        standalone=r8_replay.evaluate(snapshot)
    rows=standalone["cohorts"]["prospective"]["clocks"]
    for row in rows:
        more=evidence["endpoint_audit"][row["time_utc"]]
        if row["status"]=="history_or_quote_unobservable" and more["full_four_history"]:
            raise ValueError("Independent endpoint check disagrees")
        for sym,bits in row.get("eligible_endpoints",{}).items():
            raw=more["endpoints"][sym]
            expected={"current":raw["decision"]["eligible"],"previous":raw["old"]["eligible"],
                      "continuity":raw["history_continuous"]}
            if raw["decision"]["eligible"] and raw["old"]["connection"]!=raw["decision"]["connection"]:
                expected["previous"]=False
            if expected!=bits:
                raise ValueError("Independent per-symbol evidence differs "+sym)
        if row["status"] not in {"unresolved_prior_exposure","funding_boundary","history_or_quote_unobservable"} and not more["full_four_history"]:
            raise ValueError("Proposal lacks four independently verified histories")
        if row.get("barrier")=="end_of_sealed_tape" and not status["terminal"]:
            row["provisional_right_censor"]=True
    return dict(run=EXPECTED_RUN,source=status["source"],nominal_end_utc=utc(status["nominal_end_ms"]),
                recorder_terminal=status["terminal"],snapshot_asof_utc=utc(status["asof_ms"]),
                verified_freeze={k:old[k] for k in ("protocol_sha256","replay_sha256","product_snapshot_sha256")},
                predecessor_sha256=digest(OLD.read_bytes()),predecessor_last_utc=utc(old["end_ms"]),
                first_successor_observation_utc=utc(evidence["first_ms"]),
                time_without_receipts_ms=evidence["first_ms"]-old["end_ms"],
                last_sealed_utc=utc(evidence["end_ms"]),sealed_evidence=evidence,
                registered_account=dict(status="prior_unresolved_exposure",additional_entries=0,
                                        subsequent_slots_blocked=len(rows)),
                separately_flat_diagnostic=dict(initial_cash=136.8,clocks=rows,
                    counts=dict(Counter(r["status"] for r in rows))),actual_fills=0,account_orders=0)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    out=evaluate(args.root)
    temp=args.output.with_suffix(".partial")
    temp.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="utf8")
    temp.replace(args.output)
    print(out["last_sealed_utc"],out["registered_account"],out["separately_flat_diagnostic"]["counts"])
