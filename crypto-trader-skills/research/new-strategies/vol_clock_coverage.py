"""Compare original and minute-prior clock bounds on exactly the same archived marks."""
from bisect import bisect_left
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
import argparse
import gzip
import json

from aligned_books_checks import intersection, ntp_interval
from observer_clock import classify
from vol_clock_capture import ROOT, SCHEDULE, registration
from vol_queue_path import lower_at_host, stem

COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
MILLION=10**6


def loaded(path):
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def interval(rd):
    if "samples" not in rd:return None
    assert [r["server"] for r in rd["samples"]]==["time.google.com","time.windows.com"]
    assert [classify(r) for r in rd["samples"]]==rd["per_provider"]
    if any(s["state"]!="measured" for s in rd["per_provider"]):return None
    begin,end = [F(edge[0],10**9) for edge in (rd["begin"],rd["finish"])]
    if not all(begin<=F.from_float(r["sent"])<=F.from_float(r["received"])<=end for r in rd["samples"]):return None
    # Conditional on both genuine provider intervals; reject malformed or conflicting observations.
    try:
        return intersection([ntp_interval(p) for p in rd["samples"]])
    except (AssertionError,ValueError,KeyError):
        return None


def smooth(a,b):
    wall=b[0]-a[0];mono=b[1]-a[1]
    return 0<=wall and 0<=mono and mono<=3*10**9 and abs(wall-mono)<=2_000_000+mono/2000


def prepared(record,anchor):
    beats=record["heartbeats"]
    assert all(len(x)==2 and min(x)>0 for x in beats)
    # Reject any independently observed host reversal, without sorting the original samples into order.
    def ordered_prefix(rows, fields):
        for index,(before,after) in enumerate(zip(rows,rows[1:]),1):
            if any(after[i]<=before[i] for i in fields):
                # After an observed clock reversal host-only callbacks cannot identify both epochs.
                # Preserve the unambiguous preceding prefix; do not repair it with later observations.
                return rows[:index],min(before[0],after[0])
        return rows,None
    beats,beat_break=ordered_prefix(beats,(0,1))
    times=[x[0] for x in beats]
    rounds=[]
    for t in SCHEDULE[record["slot"]]:
        rd=record["rounds"].get(str(t))
        if rd is None:continue
        valid=interval(rd)
        if valid is not None:
            begin,end=rd["begin"],rd["finish"]
            dis=abs((begin[0]-anchor[0])-(begin[1]-anchor[1]))
            if not (t*10**9<=begin[0]<=(t+2)*10**9 and smooth(begin,end)
                    and dis<=2_000_000+abs(begin[1]-anchor[1])/2000):valid=None
        rounds.append((rd["finish"][0],rd,valid))
    rounds,round_break=ordered_prefix(rounds,(0,))
    cutoffs=[c for c in (beat_break,round_break) if c is not None]
    finishes=[i[0] for i in rounds]
    def prior(ms):
        local=ms*MILLION
        if any(local>=c for c in cutoffs):return None
        i=bisect_left(finishes,local)-1
        if i<0:return None
        _,rd,limits=rounds[i]
        if limits is None:return None
        start,end=rd["begin"],rd["finish"]
        # Missing or never-finished attempts are not silently carried beyond their completion deadline.
        # The finite collector submits each registered round once; on early terminal there is no forward projection.
        if record.get("terminal") in ("quota_or_owner_stop","interrupted_collector") and record["finish"][0]<=local:return None
        first=bisect_left(times,start[0]);last=bisect_left(times,local)
        if not last or local-times[last-1]>=3*10**9:return None
        samples=sorted([start,end,*beats[first:last]],key=lambda a:a[0])
        if not all(smooth(a,b) for a,b in zip(samples,samples[1:])):return None
        distance=max(abs(F(ms)-F(e[0],MILLION)) for e in (start,end))+1
        delta=1+distance/1999
        return limits[0]-delta,limits[1]+delta
    return prior


def grade(row,limits):
    if limits is None:return "unknown"
    lo,hi=limits
    r=row["received_ms"];p=row["publish_us"]
    if p<=1000*(r+lo):return "proven_order"
    if p>1000*(r+1+hi):return "publication_after_callback"
    return "ambiguous_order"


def compare(rows,first,minute):
    old=Counter();new=Counter();transition=Counter()
    for row in rows:
        a=grade(row,first(row["received_ms"]));b=grade(row,minute(row["received_ms"]))
        old[a]+=1;new[b]+=1;transition[a+" -> "+b]+=1
    return dict(received=len(rows),entry_only=old,minute_prior=new,transition=transition)


def result(slot, replacement=False):
    reg=registration();assert slot in SCHEDULE
    prefix="vol_clock_replacement" if replacement else "vol_clock"
    ntp=ROOT/f"{prefix}_{slot}_probes.json"
    marks_file=stem(slot);path_file=ROOT/f"vol_queue_path_{slot}_results.json.gz"
    book_file=ROOT/f"quote_queue_{slot}.json.gz"
    if not book_file.exists():book_file=ROOT/f"vol_queue_{slot}_native.json.gz"
    n=loaded(ntp);marks=loaded(marks_file);book=loaded(book_file);path=loaded(path_file)
    if replacement:
        from vol_clock_replacement import SLOT, REG, registry
        assert slot==SLOT and n["registered"]==registry()["registered"] and n["replacement_registration"]==sha(REG)
    else:assert n["registered"]==reg["registered"] and "replacement_registration" not in n
    assert n["source"]==reg["identity"] and n["slot"]==slot==book["run"]["slot"]==path["slot"]
    assert path["book_sha256"]==sha(book_file) and path["marks_sha256"]==sha(marks_file)
    assert [x["sha256"] for x in book["recorder"]["chunks"]]==marks["chunk_hashes"]
    allmarks=marks["marks"];assert len({r["observation_seq"] for r in allmarks})==len(allmarks)
    assert Counter(r["symbol"] for r in allmarks)==marks["counts"]=={s:book["recorder"]["counts"][s]["mark"] for s in COINS}
    assert all(r["kind"]=="mark" and isinstance(r["publish_us"],int) and isinstance(r["received_ms"],int) for r in allmarks)
    entry=book["run"]["probes"]["entry"]
    try:
        first_bounds=lower_at_host(book["run"])
        first=lambda ms:first_bounds(ms) if entry["finish"][0]<ms*MILLION else None
    except (AssertionError,KeyError,ValueError):
        first=lambda ms:None
    minute=prepared(n,book["run"]["start"])
    out=dict(slot=slot,orders=0,protected_path_state=path["state"],clock_terminal=n["terminal"],inputs={p.name:sha(p) for p in (ntp,marks_file,book_file,path_file)},fixed={},protected={})
    for coin in COINS:
        rows=[r for r in allmarks if r["symbol"]==coin]
        fixed=[r for r in rows if (slot+30)*1000<=r["received_ms"]<(slot+641)*1000]
        out["fixed"][coin]=compare(fixed,first,minute)
        leg=path.get("legs",{}).get(coin,{})
        if leg.get("initial") and leg.get("final"):
            part=[r for r in rows if min(leg["initial"])<=r["observation_seq"]<=max(leg["final"])]
            q=compare(part,first,minute)
            assert q["received"]==leg["parts"]
            assert q["received"]-q["entry_only"].get("proven_order",0)==leg["timing_unverified"]
            out["protected"][coin]=q
        else:out["protected"][coin]=None
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("slot",type=int);parser.add_argument("--publish",action="store_true")
    parser.add_argument("--replacement",action="store_true",help="Score the separate 07:05-only registered cohort")
    args=parser.parse_args();value=result(args.slot,args.replacement)
    prefix="vol_clock_replacement" if args.replacement else "vol_clock"
    dest=ROOT/f"{prefix}_{args.slot}_coverage.json"
    if args.publish and not dest.exists():
        with dest.open("x",encoding="utf8",newline="\n") as f:json.dump(value,f,sort_keys=True,indent=2);f.write("\n")
    if dest.exists():assert loaded(dest)==value
    print(json.dumps(value["fixed"],sort_keys=True))
