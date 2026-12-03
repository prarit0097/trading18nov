"""Match unchanged public mark publications to independently checked four-coin book paths."""
import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path

from aligned_pair_checks import options, provider_bounds
from quote_queue import DEVELOPMENT, ROOT, SOURCES
from quote_queue_capture import SCRATCH

DESIGN="ec787aad13bb8fb8dadd099eef75fc73fa86a643cdfb1596baa4d373fd0c2c8d"
SYMBOLS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def sha(raw):
    return sha256(raw).hexdigest()


def seal(slot,tape):
    root=Path("F:/Trade-research-scratch/aligned-pair-0535") if slot==DEVELOPMENT else SCRATCH/str(slot)
    folder,=root.glob("run-*")
    marks=[]
    for chunk in tape["recorder"]["chunks"]:
        packed=(folder/chunk["file"]).read_bytes()
        raw=gzip.decompress(packed)
        assert sha(packed)==chunk["sha256"] and sha(raw)==chunk["uncompressed_sha256"]
        rows=raw.splitlines()
        assert len(rows)==chunk["rows"]
        for line in rows:
            row=json.loads(line)
            if row["kind"]=="mark":
                marks.append(row)
    n=Counter(row["symbol"] for row in marks)
    assert all(n[s]==tape["recorder"]["counts"][s]["mark"] for s in SYMBOLS)
    result=dict(marks=marks,counts=n,chunk_hashes=[c["sha256"] for c in tape["recorder"]["chunks"]])
    buf=json.dumps(result,allow_nan=False,separators=(",",":"),sort_keys=True).encode()
    path=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    if path.exists():
        assert gzip.decompress(path.read_bytes())==buf
    else:
        path.write_bytes(gzip.compress(buf,mtime=0))


def audit(slot,capture):
    tape=json.loads(gzip.decompress(SOURCES[slot].read_bytes()))
    grid=json.loads((ROOT/f"quote_opportunity_{slot}_results.json").read_bytes())
    assert grid["source"]==sha(SOURCES[slot].read_bytes())
    if capture:
        seal(slot,tape)
    pack=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    marks=json.loads(gzip.decompress(pack.read_bytes()))
    assert marks["chunk_hashes"]==[c["sha256"] for c in tape["recorder"]["chunks"]]
    groups={s:[q for q in marks["marks"] if q["symbol"]==s] for s in SYMBOLS}
    assert Counter(row["symbol"] for row in marks["marks"])==marks["counts"]
    for group in groups.values():
        assert all(a["received_ms"]<=b["received_ms"] and a["observation_seq"]<b["observation_seq"] for a,b in zip(group,group[1:]))
    controls=[r for r in tape["books_and_controls"] if r["kind"]=="control"]
    run=tape["run"]
    probes=run.get("probes") or {k:v["before"] for k,v in run["phases"].items()}
    @lru_cache(None)
    def eligible(utc,probe_name):
        try:
            low,high=provider_bounds(probes[probe_name],run["start"],utc,True)
        except (KeyError,ValueError,AssertionError):
            return dict(pass_all=False,reasons=["calibration_unavailable"])
        target=utc*1000
        seen=[q for q in controls if q["received_ms"]<=target-low]
        ack=any(q["event"]=="subscribed" and q["received_ms"]+1 < target-high and
                any(c["name"]=="mark_price" and set(c["symbols"])=={"MARK:"+s for s in SYMBOLS} for c in q["channels"]) for q in seen)
        broken=any(q["event"] in ("connection_end","subscription_error") or
                   q["event"]=="invalid_market_message" and q.get("channel")=="mark_price" for q in seen)
        intact=ack and not broken and sum(q["event"]=="connection_open" for q in seen)==1
        phases={}
        for s in SYMBOLS:
            prefix=[q for q in groups[s] if q["received_ms"]<=target-low]
            possible=options(prefix,utc,low,high)
            issues=set()
            if not intact:
                issues.add("unconfirmed_stream")
            if not possible:
                issues.add("no_definite_prior_mark")
            if any(b["publish_us"]<a["publish_us"] for a,b in zip(prefix,prefix[1:])):
                issues.add("publication_regression")
            for q in possible:
                assert q["exchange_us"]==q["publish_us"]
                value=Decimal(q["price"])
                if not value.is_finite() or value<=0:
                    issues.add("invalid_mark")
                if q["publish_us"]>1000*(q["received_ms"]+low):
                    issues.add("publication_after_receipt")
                if not 0<=utc*1_000_000-q["publish_us"]<=3_000_000:
                    issues.add("publication_age")
                if target-q["received_ms"]-low>3000:
                    issues.add("receipt_age")
            phases[s]=dict(seq=[q["observation_seq"] for q in possible],reasons=sorted(issues))
        return dict(pass_all=all(not v["reasons"] for v in phases.values()),symbols=phases)
    rows=[]
    for original in grid["table"]:
        t=original["t"]
        refs={}
        for stage,offset,probe in (("decision",0,"entry"),("entry",1,"entry"),("exit",601,"exit")):
            mark=eligible(t+offset,probe)
            book=original[stage]
            refs[stage]=dict(book=book,mark=mark["pass_all"],both=book and mark["pass_all"],details=mark)
        rows.append(dict(t=t,stages=refs))
    totals={stage:{k:sum(r["stages"][stage][k] for r in rows) for k in ("book","mark","both")} for stage in ("decision","entry","exit")}
    totals["all_stages"]={k:sum(all(v[k] for v in r["stages"].values()) for r in rows) for k in ("book","mark","both")}
    return dict(slot=slot,protocol=DESIGN,marks_sha256=sha(pack.read_bytes()),book_source=grid["source"],rows=rows,counts=totals,orders=0)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("slots",nargs="+",type=int,choices=list(SOURCES))
    cli.add_argument("--seal",action="store_true")
    args=cli.parse_args()
    assert sha((ROOT/"mark_book_window_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==DESIGN
    for slot in args.slots:
        scored=audit(slot,args.seal)
        target=ROOT/f"mark_book_window_{slot}_results.json"
        if target.exists():
            assert json.loads(target.read_bytes())==scored
        else:
            target.write_text(json.dumps(scored,indent=2)+"\n",encoding="utf8")
        print(slot,scored["counts"])
