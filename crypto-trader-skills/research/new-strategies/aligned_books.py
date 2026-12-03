"""Replay public quotes with a fixed-grid contemporaneous NTP offset envelope."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from observer_clock import classify

ROOT=Path(__file__).resolve().parent;CACHE=Path("F:/Trade-research-scratch/aligned-books")
INPUT=ROOT/"aligned_books_evidence.json.gz";OUTPUT=ROOT/"aligned_books_results.json"
SYMBOLS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def sha(buf):return sha256(buf).hexdigest()


def capture():
    calibration=json.loads((CACHE/"aligned_books_session.json").read_bytes())
    folder,=list(CACHE.glob("run-*"));status=json.loads((folder/"status.json").read_bytes())
    assert calibration["returncode"]==0 and status["terminal"]=="duration_reached"
    assert calibration["recorder_sha256"]==status["program_sha256"]==sha((ROOT/"passive_microtape.mjs").read_bytes())
    rows=[]
    for ch in status["chunks"]:
        blob=(folder/ch["file"]).read_bytes();raw=gzip.decompress(blob)
        assert sha(blob)==ch["sha256"] and sha(raw)==ch["uncompressed_sha256"]
        pack=[json.loads(line) for line in raw.splitlines()];assert len(pack)==ch["rows"];rows+=pack
    assert [r["observation_seq"] for r in rows]==list(range(1,len(rows)+1))
    assert all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    assert all(sum(r["kind"]=="book" and r["symbol"]==s for r in rows)==status["counts"][s]["book"] for s in SYMBOLS)
    selected=[r for r in rows if r["kind"] in ("control","book")]
    evidence=dict(calibration=calibration,recorder={k:status[k] for k in ("source","start_ms","nominal_end_ms","terminal","connection","program_sha256","counts","chunks","duplicates")},
                  raw_event_count=len(rows),quotes_and_controls=selected)
    data=json.dumps(evidence,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if INPUT.exists():assert gzip.decompress(INPUT.read_bytes())==data
    else:INPUT.write_bytes(gzip.compress(data,mtime=0))


def envelope(c,r):
    m={}
    bounds=[]
    for label in ("before","after"):
        samples=c[label]
        assert [a["server"] for a in samples]==["time.google.com","time.windows.com"]
        m[label]=[classify(q) for q in samples]
        if not all(row["state"]=="measured" for row in m[label]):continue
        lo=max(q["lower_ms"] for q in m[label]);hi=min(q["upper_ms"] for q in m[label])
        if lo<=hi:bounds.append((lo,hi))
    dt=c["t1"]-c["t0"];padding=1+.5*max(dt,c["elapsed"])
    enclosed=all(x.get("received",float("inf"))*1000<=r["start_ms"] for x in c["before"]) and all(x.get("sent",0)*1000>=r["nominal_end_ms"] for x in c["after"])
    ok=len(bounds)==2 and abs(c["elapsed"]-dt)<=.01 and enclosed
    return dict(samples=m,provider_intersections_ms=bounds,padding_ms=padding,wall_minus_monotonic_ms=(dt-c["elapsed"])*1000,
                enclosed=enclosed,offset_ms=[min(x[0] for x in bounds)-padding,max(x[1] for x in bounds)+padding] if ok else None)


def timing(row,grid,lo,hi):
    # Big epoch integer timestamps -> subtract before converting to ms.
    publication_margin=(1000*row["received_ms"]-row["publish_us"])/1000+lo
    decision_age=(1000*grid-row["exchange_us"])/1000+hi
    result=[]
    if publication_margin<0:result.append("publication_after_receipt")
    if decision_age>3000:result.append("stale_exchange_update")
    return result


def study(doc):
    r=doc["recorder"];c=doc["calibration"];rows=doc["quotes_and_controls"]
    assert c["protocol"]==sha((ROOT/"aligned_books_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
    clock=envelope(c,r);offset=clock["offset_ms"]
    start=r["start_ms"];end=r["nominal_end_ms"];assert end-start==80000
    periods=range(ceil((start+10000)/1000)*1000,end,1000)
    details=[];byarm={a:dict(four=0,per_coin=Counter(),reasons=Counter()) for a in ("uncorrected","corrected") if a!="corrected" or offset}
    changes=Counter();individual=Counter()
    for g in periods:
        observed=[q for q in rows if q["received_ms"]<g]
        ctrl=[q for q in observed if q["kind"]=="control"]
        subscribed=any(q["event"]=="subscribed" and any(e["name"]=="ob_l1" and set(e["symbols"])==set(SYMBOLS) for e in q["channels"]) for q in ctrl)
        interruption=any(q["event"] in ("connection_end","subscription_error","book_gap","book_stale") or
            q["event"]=="invalid_market_message" and q.get("channel")=="ob_l1" for q in ctrl)
        boundary_interruption=any(q["kind"]=="control" and q["received_ms"]==g and (
            q["event"] in ("connection_end","connection_open","subscription_error","book_gap","book_stale") or
            q["event"]=="invalid_market_message" and q.get("channel")=="ob_l1") for q in rows)
        single=sum(q["event"]=="connection_open" for q in ctrl)==1
        records={}
        for s in SYMBOLS:
            books=[q for q in observed if q["kind"]=="book" and q["symbol"]==s]
            last=books[-1] if books else None;common=[]
            if not subscribed or interruption or not single:common.append("stream_incomplete")
            if boundary_interruption:common.append("same_ms_stream_boundary")
            if last is None:common.append("no_previous_quote")
            if any(q["kind"]=="book" and q["symbol"]==s and q["received_ms"]==g for q in rows):common.append("same_ms_boundary")
            if last:
                if (last["exchange_us"]>last["publish_us"] or any(a["publish_us"]>b["publish_us"] or a["exchange_us"]>b["exchange_us"] for a,b in zip(books,books[1:]))):common.append("exchange_chronology")
                if not 0<float(last["bid"])<float(last["ask"]) or min(float(last[k]) for k in ("bid_contracts","ask_contracts"))<3:common.append("depth_or_spread")
            outcome={a:common+(timing(last,g,*((0,0) if a=="uncorrected" else offset)) if last else []) for a in byarm}
            records[s]=dict(seq=last["observation_seq"] if last else None,outcomes=outcome)
            for a,q in outcome.items():
                if not q:byarm[a]["per_coin"][s]+=1
                byarm[a]["reasons"].update(q)
            if offset:
                key=("fail" if outcome["uncorrected"] else "pass")+"_"+("fail" if outcome["corrected"] else "pass")
                individual[key]+=1
        allpass={a:all(not z["outcomes"][a] for z in records.values()) for a in byarm}
        for a,b in allpass.items():byarm[a]["four"]+=int(b)
        if offset:changes[("pass" if allpass["uncorrected"] else "fail")+"_"+("pass" if allpass["corrected"] else "fail")]+=1
        details.append(dict(local_ms=g,all_pass=allpass,symbols=records))
    return dict(evidence_sha256=sha(INPUT.read_bytes()),grid=len(details),calibration=clock,arms=byarm,changes=changes,
                coin_transitions=individual,clocks=details,orders=0)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--collect-replay",action="store_true");args=parser.parse_args()
    if args.collect_replay:capture()
    result=study(json.loads(gzip.decompress(INPUT.read_bytes())))
    txt=json.dumps(result,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n"
    if OUTPUT.exists():assert json.loads(OUTPUT.read_bytes())==json.loads(txt)
    else:OUTPUT.write_text(txt,encoding="utf8")
    print({k:v for k,v in result.items() if k not in ("calibration","clocks")},result["calibration"]["offset_ms"])
