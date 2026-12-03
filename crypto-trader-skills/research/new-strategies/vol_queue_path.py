"""Trace published mark thresholds separately from the fixed ten-minute quote endpoint."""
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from aligned_books_checks import intersection,ntp_interval
from aligned_pair_checks import COINS, options, provider_bounds
from basket_replay import levels,reserve,CASH
from vol_queue_checks import GRID,Q

ROOT=Path(__file__).resolve().parent
SPEC="a1a5d80eceeb60b46a500ebdb202a00e22039b23e2edec061be76e42ff0510c5"
DISCOVERY=1796277900
SCRATCH=Path("F:/Trade-research-scratch/quote-queue")


def digest(b):return sha256(b).hexdigest()


def jsonzip(path):return json.loads(gzip.decompress(path.read_bytes()))


def save(path,data):
    raw=json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    if path.exists():assert gzip.decompress(path.read_bytes())==raw
    else:path.write_bytes(gzip.compress(raw,mtime=0))


def project(slot,book):
    marks=[];run,=(SCRATCH/str(slot)).glob("run-*")
    for source in book["recorder"]["chunks"]:
        blob=(run/source["file"]).read_bytes();raw=gzip.decompress(blob)
        assert digest(blob)==source["sha256"] and digest(raw)==source["uncompressed_sha256"]
        lines=raw.splitlines();assert len(lines)==source["rows"]
        for line in lines:
            row=json.loads(line)
            if row["kind"]=="mark":marks.append(row)
    return dict(marks=marks,counts=Counter(r["symbol"] for r in marks),chunk_hashes=[s["sha256"] for s in book["recorder"]["chunks"]])


def stem(slot):
    existing=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    dedicated=ROOT/f"vol_queue_path_{slot}_marks.json.gz"
    return dedicated if dedicated.exists() or not existing.exists() else existing


def lower_at_host(run):
    probe=run["probes"]["entry"]
    low,high=intersection([ntp_interval(x) for x in probe["samples"]])
    endpoints=[F(x[0],10**6) for x in (probe["begin"],probe["finish"])]
    def bounds(host_ms):
        largest=max(abs(host_ms-t) for t in endpoints)+1
        room=1+largest*F(1,1999)
        return low-room,high+room
    return bounds


def sequence_bad(controls,s,cut,channel):
    known=[r for r in controls if r["received_ms"]<=cut]
    events=[r["event"] for r in known]
    interrupted=any(r["event"] in ("connection_end","subscription_error") or r["event"]=="invalid_market_message" and
                    r.get("channel")==channel and r.get("symbol") in (s,"MARK:"+s,None) for r in known)
    if channel=="ob_l1":interrupted |= any(r["event"] in ("book_stale","book_gap") and r.get("symbol") in (s,None) for r in known)
    return events.count("connection_open")!=1 or interrupted


def boundary(rows,t,limits):
    lo,hi=limits;g=t*1000
    found=options(rows,t,lo,hi)
    issues=set()
    if not found:issues.add("no_certain_prior_mark")
    for r in found:
        if not 0<=t*10**6-r["publish_us"]<=3_000_000:issues.add("boundary_publication_age")
        if g-r["received_ms"]-lo>3000:issues.add("boundary_callback_age")
        if r["publish_us"]>1000*(r["received_ms"]+lo):issues.add("boundary_publication_after_earliest_callback")
    return found,issues


def touched(r,stop,target,side):
    val=D(r["price"])
    if side*val<=side*stop:return "stop"
    if side*val>=side*target:return "target"
    return None


def after_trigger(symbol,mark,book_rows,ctrl,local_bounds,deadline,side):
    start=mark["received_ms"]+1000;edge=start+1
    low,high=local_bounds(edge)
    if edge+high>=deadline*1000 or sequence_bad(ctrl,symbol,edge,"ob_l1"):return None
    if not any(c["event"]=="subscribed" and c["received_ms"]+1<start and
          any(ch["name"]=="ob_l1" and symbol in ch["symbols"] for ch in c["channels"]) for c in ctrl):return None
    seen=[q for q in book_rows if q["received_ms"]<=edge]
    definite=[q for q in seen if q["received_ms"]+1<start]
    if not definite:return None
    candidates=[q for q in seen if q["observation_seq"]>=definite[-1]["observation_seq"]]
    if any(a["exchange_us"]>b["exchange_us"] or a["publish_us"]>b["publish_us"] for a,b in zip(seen,seen[1:])):return None
    for r in candidates:
        rlo,_=local_bounds(r["received_ms"])
        if not (0<D(r["bid"])<D(r["ask"]) and min(D(r["bid_contracts"]),D(r["ask_contracts"]))>=3 and
                r["exchange_us"]<=r["publish_us"]<=1000*(r["received_ms"]+rlo) and
                (edge+high)*1000-r["exchange_us"]<=3_000_000 and r["exchange_us"]<=(start+low)*1000):return None
    field="bid" if side>0 else "ask"
    return sorted({D(r[field]) for r in candidates})


def one_leg(s,group,books,ctrl,run,begin,end,initial_prices,meta,side,*,bounds_for_host=None):
    pre=provider_bounds(run["probes"]["entry"],run["start"],begin,True)
    end_bounds=provider_bounds(run["probes"]["exit"],run["start"],end,True)
    start_marks,problems=boundary(group,begin,pre);end_marks,following=boundary(group,end,end_bounds)
    problems.update(following)
    latest=end*1000-end_bounds[0]
    wants={"MARK:"+n for n in COINS}
    acknowledged=any(q["event"]=="subscribed" and q["received_ms"]+1<begin*1000-pre[1] and
                     any(c["name"]=="mark_price" and set(c["symbols"])==wants for c in q["channels"]) for q in ctrl)
    if not acknowledged or sequence_bad(ctrl,s,latest,"mark_price"):problems.add("mark_subscription_or_stream")
    if not start_marks or not end_marks:return dict(state="path_incomplete",issues=sorted(problems))
    group=[q for q in group if start_marks[0]["observation_seq"]<=q["observation_seq"]<=end_marks[-1]["observation_seq"]]
    assert all(q["connection"]==1 and q["exchange_us"]==q["publish_us"] and D(q["price"]).is_finite() and D(q["price"])>0 for q in group)
    gaps=[(b["received_ms"]-a["received_ms"]+1,(b["publish_us"]-a["publish_us"])/1000) for a,b in zip(group,group[1:])]
    if any(p<0 for _,p in gaps):problems.add("publication_regression")
    if not gaps or any(max(d,p)>3000 for d,p in gaps):problems.add("mark_gap_over_3s")
    bounds=lower_at_host(run) if bounds_for_host is None else bounds_for_host
    uncertain_seq={r["observation_seq"] for r in group if r["publish_us"]>1000*(r["received_ms"]+bounds(r["received_ms"])[0])}
    if uncertain_seq:problems.add("publication_after_earliest_compatible_callback")
    entry_levels={p:levels(p,D(meta[s]["tick_size"]),side) for p in initial_prices}
    outcomes=set();conditional_hits=set();credible_hits=set()
    for p,(stop,take) in entry_levels.items():
        for q in group:
            hit=touched(q,stop,take,side)
            if hit:
                conditional_hits.add((q["observation_seq"],hit))
                if q["observation_seq"] not in uncertain_seq and start_marks[-1]["observation_seq"]<q["observation_seq"]<=end_marks[0]["observation_seq"]:
                    credible_hits.add((q["observation_seq"],hit))
        for a in start_marks:
            for b in end_marks:
                subset=[q for q in group if a["observation_seq"]<=q["observation_seq"]<=b["observation_seq"]]
                first=next(((q["observation_seq"],touched(q,stop,take,side)) for q in subset if touched(q,stop,take,side)),(None,None))
                outcomes.add(first)
    if problems:state="path_incomplete"
    elif len(outcomes)!=1:state="ambiguous_entry_or_boundary"
    elif next(iter(outcomes))[1] is None:state="no_published_touch_with_coverage"
    else:state="observed_"+next(iter(outcomes))[1]
    costs=None
    if state in ("observed_stop","observed_target"):
        seq=next(iter(outcomes))[0]
        if seq not in {r["observation_seq"] for r in start_marks}:
            mark=next(q for q in group if q["observation_seq"]==seq)
            closing=after_trigger(s,mark,books,ctrl,bounds,end,side)
            if closing:
                costs={}
                for field,fee in (("base",D(".00089")),("stress",D(".001335"))):
                    net=[Q[s]*(side*(x-p)-fee*(x+p)) for x in closing for p in initial_prices]
                    costs[field]=[str(min(net)),str(max(net))]
    return dict(state=state,issues=sorted(problems),parts=len(group),initial=[q["observation_seq"] for q in start_marks],
                final=[q["observation_seq"] for q in end_marks],highest=str(max(D(q["price"]) for q in group)),
                lowest=str(min(D(q["price"]) for q in group)),levels={str(p):[str(a),str(b)] for p,(a,b) in entry_levels.items()},
                max_callback_gap_ms=max((d for d,p in gaps),default=None),max_pub_gap_ms=max((p for d,p in gaps),default=None),
                timing_unverified=len(uncertain_seq),crossing_frames=len(conditional_hits),causally_supported_crossing_frames=len(credible_hits),
                possible_first=sorted(outcomes,key=lambda z:(-1 if z[0] is None else z[0],str(z[1]))),trigger_quote_net=costs)


def audit(slot,capture):
    assert digest((ROOT/"vol_queue_path_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==SPEC
    assert slot in (DISCOVERY,*GRID)
    p=ROOT/f"quote_queue_{slot}.json.gz"
    if not p.exists():p=ROOT/f"vol_queue_{slot}_native.json.gz"
    book=jsonzip(p);loc=stem(slot)
    if capture and not loc.exists():save(loc,project(slot,book))
    marks=jsonzip(loc)
    assert marks["chunk_hashes"]==[c["sha256"] for c in book["recorder"]["chunks"]]
    assert Counter(r["symbol"] for r in marks["marks"])==marks["counts"]=={s:book["recorder"]["counts"][s]["mark"] for s in COINS}
    result=json.loads((ROOT/f"vol_queue_{slot}_results.json").read_bytes())
    assert result["queue_source_sha256"]==digest(p.read_bytes())
    native=ROOT/f"quote_queue_{slot}_results.json"
    if not native.exists():native=ROOT/f"vol_queue_{slot}_books.json"
    queue=json.loads(native.read_bytes());which=result["direction"];decision=result["queue_decision"]
    out=dict(protocol=SPEC,slot=slot,role=result["role"],book_sha256=digest(p.read_bytes()),mark_file=loc.name,
             marks_sha256=digest(loc.read_bytes()),source=result["source_sha256"],direction=which,decision=decision,
             protection_pnl=None,account_pnl=None,orders=0)
    if not which or decision is None or not queue["attempt"]["usable"]:out["state"]="abstain";return out
    if slot!=DISCOVERY:assert result["witness_status"]=="observed_before_queue"
    sd={s:1 if c=="L" else -1 for s,c in zip(COINS,which)}
    from itertools import product
    prices={s:[D(x) for x in queue["attempt"]["symbols"][s][("ask" if d>0 else "bid")+"_values"]] for s,d in sd.items()}
    entries=[dict(symbol=s,leverage=5,quantity=str(Q[s])) for s in COINS]
    for mix in product(*(prices[s] for s in COINS)):
        if reserve(entries,dict(zip(COINS,mix)),sd,book["products"],CASH,D(0)) is None:out["state"]="risk_veto";return out
    ctrl=[r for r in book["books_and_controls"] if r["kind"]=="control"]
    out["state"]="observed_public_path";out["legs"]={}
    for s in COINS:
        obs=[q for q in marks["marks"] if q["symbol"]==s]
        bs=[q for q in book["books_and_controls"] if q["kind"]=="book" and q.get("symbol")==s]
        out["legs"][s]=one_leg(s,obs,bs,ctrl,book["run"],decision+1,decision+601,prices[s],book["products"],sd[s])
    return out


if __name__=="__main__":
    for a in (s for s in sys.argv[1:] if not s.startswith("--")):
        slot=int(a);result=audit(slot,"--capture" in sys.argv)
        dest=ROOT/f"vol_queue_path_{slot}_results.json.gz"
        if "--publish" in sys.argv:save(dest,result)
        if dest.exists():assert jsonzip(dest)==json.loads(json.dumps(result))
        print(slot,result["state"],{s:(r["state"],r.get("crossing_frames"),r["issues"]) for s,r in result.get("legs",{}).items()})
