"""Independent mark-publication comparison using the previously recorded market stream."""
from argparse import ArgumentParser
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import gzip
import json
from pathlib import Path

from aligned_pair import calibrated
from quote_queue import DEVELOPMENT,SOURCES
from quote_queue_capture import SCRATCH

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
KINDS=("book","mark","both")
PHASES=("decision","entry","exit")


def sha(buf):return sha256(buf).hexdigest()


def read_chunks(slot,record,market,marks):
    path=Path("F:/Trade-research-scratch/aligned-pair-0535") if slot==DEVELOPMENT else SCRATCH/str(slot)
    folder,=path.glob("run-*")
    from_disk=[];controlbooks=[];last=0;stamp=0
    for group in record["chunks"]:
        zipped=(folder/group["file"]).read_bytes();raw=gzip.decompress(zipped)
        assert sha(zipped)==group["sha256"] and sha(raw)==group["uncompressed_sha256"]
        lines=raw.splitlines();assert len(lines)==group["rows"]
        for line in lines:
            r=json.loads(line);last+=1
            assert r["observation_seq"]==last and r["received_ms"]>=stamp
            stamp=r["received_ms"]
            if r["kind"]=="mark":from_disk.append(r)
            elif r["kind"] in ("book","control"):controlbooks.append(r)
    assert last==market["total_rows"] and from_disk==marks and controlbooks==market["books_and_controls"]
    return last


def audit(slot,raw):
    src=SOURCES[slot].read_bytes()
    tape=json.loads(gzip.decompress(src));rec=tape["recorder"];run=tape["run"]
    pack=(ROOT/f"mark_book_window_{slot}_marks.json.gz").read_bytes()
    public=json.loads(gzip.decompress(pack))
    marks=public["marks"]
    result=json.loads((ROOT/f"mark_book_window_{slot}_results.json").read_bytes())
    oracle=json.loads((ROOT/f"quote_opportunity_{slot}_results.json").read_bytes())
    assert sha((ROOT/"mark_book_window_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==result["protocol"]
    assert sha((ROOT/"passive_microtape.mjs").read_bytes().replace(b"\r\n",b"\n"))==rec["program_sha256"]
    assert sha(src)==oracle["source"]==result["book_source"] and sha(pack)==result["marks_sha256"]
    assert public["chunk_hashes"]==[c["sha256"] for c in rec["chunks"]]
    assert rec["terminal"]=="duration_reached" and "testnet" in rec["source"]
    assert rec["start_ms"]<rec["nominal_end_ms"] and result["orders"]==oracle["orders"]==0
    assert all(r["kind"]=="mark" and r["exchange_us"]==r["publish_us"] for r in marks)
    assert Counter(r["symbol"] for r in marks)==public["counts"]=={s:rec["counts"][s]["mark"] for s in COINS}
    material=tape["books_and_controls"]+marks
    seq=sorted((r["observation_seq"],r["received_ms"]) for r in material)
    assert len({k for k,_ in seq})==len(seq) and all(a[1]<=b[1] for a,b in zip(seq,seq[1:]))
    if raw:read_chunks(slot,rec,tape,marks)
    controls=[r for r in material if r["kind"]=="control"]
    ordered={(s,k):sorted([r for r in material if r.get("symbol")==s and r["kind"]==k],key=lambda q:q["observation_seq"]) for s in COINS for k in ("mark","book")}
    receipts={key:[v["received_ms"] for v in rr] for key,rr in ordered.items()}
    before=run["probes"] if "probes" in run else {k:p["before"] for k,p in run["phases"].items()}
    assert set(before)=={"entry","exit"}
    @lru_cache(None)
    def classify(t,anchor):
        cal=calibrated(before[anchor],run["start"],t,True)
        band=cal["range_ms"]
        own={"mark":{},"book":{}}
        if band is None:return False,False,own,band
        lo,hi=band;cut=t*1000
        assert before[anchor]["finish"][0]/10**6+hi<cut
        assert rec["start_ms"]+hi<cut<rec["nominal_end_ms"]+lo
        eligible_controls=[r for r in controls if r["received_ms"]<=cut-lo]
        for kind,channel in (("book","ob_l1"),("mark","mark_price")):
            required=set(COINS) if kind=="book" else {"MARK:"+s for s in COINS}
            bad={"connection_end","subscription_error"}|({"book_stale","book_gap"} if kind=="book" else set())
            conn=[r for r in eligible_controls if r["event"]=="connection_open"]
            ack=[r for r in eligible_controls if r["event"]=="subscribed" and r["received_ms"]+1<cut-hi and any(
                 c["name"]==channel and set(c["symbols"])==required for c in r["channels"])]
            good=len(conn)==1 and len(ack)>0 and conn[0]["connection"]==ack[0]["connection"] and not any(
                r["event"] in bad or (r["event"]=="invalid_market_message" and r.get("channel")==channel) for r in eligible_controls)
            for s in COINS:
                key=(s,kind);rr=ordered[key];ts=receipts[key]
                j=bisect_left(ts,cut-hi-1)-1
                stop=bisect_right(ts,cut-lo)
                possibles=[] if j<0 else rr[j:stop]
                flags=set()
                if not good:flags.add("unconfirmed_stream")
                if not possibles:flags.add("no_definite_prior_mark" if kind=="mark" else "missing_book")
                for a,b in zip(rr[:stop],rr[1:stop]):
                    if a["publish_us"]>b["publish_us"]:flags.add("publication_regression")
                    if kind=="book" and a["exchange_us"]>b["exchange_us"]:flags.add("book_regression")
                for r in possibles:
                    if not r["publish_us"]<=1000*(r["received_ms"]+lo):flags.add("publication_after_receipt")
                    if kind=="mark":
                        if not 0<=t*10**6-r["publish_us"]<=3_000_000:flags.add("publication_age")
                        if cut-r["received_ms"]-lo>3000:flags.add("receipt_age")
                        px=Decimal(r["price"])
                        if not px.is_finite() or px<=0:flags.add("invalid_mark")
                    else:
                        if not (r["exchange_us"]<=r["publish_us"] and 0<=t*10**6-r["exchange_us"]<=3_000_000):flags.add("old_or_invalid_book")
                        if not 0<Decimal(r["bid"])<Decimal(r["ask"]) or min(Decimal(r["bid_contracts"]),Decimal(r["ask_contracts"]))<3:flags.add("depth_or_spread")
                own[kind][s]=dict(seq=[v["observation_seq"] for v in possibles],reasons=sorted(flags))
        return *(all(not v["reasons"] for v in own[k].values()) for k in ("book","mark")),own,band

    assert [r["t"] for r in result["rows"]]==[r["t"] for r in oracle["table"]]==list(range(slot+26,slot+42))
    counts={k:Counter() for k in (*PHASES,"all_stages")}
    ranges=defaultdict(list)
    aliased=0;previous=None
    for row,ref in zip(result["rows"],oracle["table"]):
        t=row["t"]; chain=[]
        for name,clock,anchor in (("decision",t,"entry"),("entry",t+1,"entry"),("exit",t+601,"exit")):
            book,mark,coins,band=classify(clock,anchor)
            match=row["stages"][name]
            assert match["book"]==ref[name]==book and match["mark"]==mark and match["both"]==(book and mark)
            if band is None:assert match["details"]==dict(pass_all=False,reasons=["calibration_unavailable"])
            else:
                assert coins["mark"]==match["details"]["symbols"] and match["details"]["pass_all"]==mark
                ranges[anchor].append(band)
            if name=="decision" and previous is not None:
                assert previous==match
                aliased+=1
            if name=="entry":previous=match
            flags=dict(book=book,mark=mark,both=book and mark)
            chain.append(flags);counts[name].update(flags)
        counts["all_stages"].update({k:all(z[k] for z in chain) for k in KINDS})
    assert aliased==15
    assert all(result["counts"][k]==dict(v) for k,v in counts.items())
    return dict(counts=result["counts"],calendar_rows=len(result["rows"]),phase_references=48,unique_phase_times=classify.cache_info().misses,
                adjacent_aliases=aliased,marks=public["counts"],raw_source_rows=tape["total_rows"],raw_chunks=len(rec["chunks"]),
                pre_only_offset_ms={k:[min(v[0] for v in bounds),max(v[1] for v in bounds)] for k,bounds in ranges.items()})


if __name__=="__main__":
    cli=ArgumentParser();cli.add_argument("slots",type=int,nargs="+",choices=list(SOURCES));cli.add_argument("--raw",action="store_true");a=cli.parse_args()
    for slot in a.slots:print(slot,json.dumps(audit(slot,a.raw),sort_keys=True))

