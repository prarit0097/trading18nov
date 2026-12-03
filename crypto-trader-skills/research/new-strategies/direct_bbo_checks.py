"""Independently verify public quote selections, signed room and the optional full callback log."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction as Q
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

from aligned_books_checks import ntp_interval

ROOT = Path(__file__).resolve().parent
SCRATCH = Path("F:/Trade-research-scratch/direct-bbo-20261203")
BEGIN = 1796331120
PROTOCOL = "e4a1d4894d4d03d75b18a03a9eb1d4a004a932ee47252ab856c4ce7dd8a53cc1"

def digest(raw):
    return sha256(raw).hexdigest()

def load(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()))

def audit(original=False):
    p = load("direct_bbo_inputs.json.gz")
    result = load("direct_bbo_results.json.gz")
    assert digest((ROOT / "direct_bbo_inputs.json.gz").read_bytes()) == result["source_sha256"]
    assert digest((ROOT / "direct_bbo_protocol.md").read_bytes().replace(b"\r\n",b"\n")) == "e4c8beff11f88b927ab79c42f2328f92820192a8b97335adaf41ef809f09434c"
    assert p["registration"]["protocol"] == PROTOCOL
    assert p["registration"]["script"] == "1cd7f09c6f386908f1edabdb2492849e4bb534631c6633bd85deb1e6414c99ee"
    assert digest((ROOT / "direct_bbo_socket.mjs").read_bytes().replace(b"\r\n",b"\n")) == "26f096ca39860f4d30410631ac0d778f4eae3635b33a294806078d613e4a7c56"
    a = p["registration"]["reference"]
    assert a[0] < (BEGIN-15)*10**9 and p["first_ms"] <= (BEGIN-15)*1000
    source = p["source"]
    confirmed = {}
    for key in source["events"]:
        items = source["acks"].get(key, [])
        confirmed[key] = min(items) if items else None
    assert source["wire_end_ms"] == p["last_ms"]
    if original:
        assert digest((SCRATCH/"registered-protocol.md").read_bytes()) == PROTOCOL
        assert digest((SCRATCH/"socket.mjs").read_bytes()) == p["registration"]["script"]
        stream = (SCRATCH / "wire.jsonl").read_bytes()
        assert len(stream) == p["terminal"]["bytes"] and digest(stream) == p["wire_sha256"]
        complete = defaultdict(list); original_acks=defaultdict(list); original_stops=defaultdict(list)
        first_mono = None
        for seq, line in enumerate(stream.splitlines()):
            r = json.loads(line); assert seq == r["seq"]
            if first_mono is None:
                assert r["kind"] == "start"
                first_mono = r["mono_us"]; first_ms=r["ms"]
            # Detect wall discontinuities with respect to the shared recorder clock.
            assert abs(r["ms"]-first_ms-(r["mono_us"]-first_mono)/1000) < 10
            msg = r["msg"]
            if r["kind"] in ("close","parse_error","error") or (r["kind"]=="message" and (msg.get("type")=="error" or msg.get("success") is False)):
                original_stops[r["e"]].append([r["ms"],seq])
            if r["kind"] != "message":continue
            if r["e"]=="kraken" and msg.get("method")=="subscribe" and msg.get("success") is True:
                sub=msg["result"]
                if sub.get("channel")=="ticker" and sub.get("event_trigger")=="bbo":
                    original_acks["kraken_"+sub["symbol"][:3]].append([r["ms"],seq])
            if r["e"]=="coinbase" and msg.get("type")=="subscriptions":
                for sub in msg["channels"]:
                    if sub["name"]=="ticker":
                        for product in sub["product_ids"]:original_acks["coinbase_"+product[:3]].append([r["ms"],seq])
            if r["e"] == "coinbase" and msg.get("type") == "ticker":
                records = [(msg["product_id"][:3], msg, ("best_bid","best_ask","best_bid_size","best_ask_size"), msg.get("time"))]
            elif r["e"] == "kraken" and msg.get("channel") == "ticker":
                records = [(x["symbol"][:3], x, ("bid","ask","bid_qty","ask_qty"), x.get("timestamp",msg.get("timestamp"))) for x in msg["data"]]
            else:continue
            for coin,q,cols,timestamp in records:
                us=None
                if timestamp:
                    diff = datetime.fromisoformat(timestamp.replace("Z","+00:00")) - datetime(1970,1,1,tzinfo=timezone.utc)
                    us = (diff.days*86400+diff.seconds)*1_000_000+diff.microseconds
                complete[r["e"]+"_"+coin].append([r["ms"],seq,*[str(q[k]) if k in q else None for k in cols],us])
        assert dict(original_acks)==source["acks"] and dict(original_stops)==source["stops"]
        assert seq+1 == p["terminal"]["records"] and r["kind"]=="terminal"
        for k, origin in source["origin"].items():
            qs=complete[k]
            assert len(qs)==origin["rows"] and digest(json.dumps(qs,separators=(",",":")).encode())==origin["sha256"]
            assert [qs[i] for i in origin["retained_indices"]] == source["events"][k]
            source["events"][k] = qs  # Independently score the complete original stream.

    @lru_cache(None)
    def clock(sec):
        for u,b in sorted(p["probes"].items(),reverse=True):
            if int(u)-8>=sec or "samples" not in b:continue
            pairs=b["samples"]
            try:
                assert {x["server"] for x in pairs} == {"time.windows.com","time.google.com"}
                assert int(u)-8.01<=b["begin"][0]/1e9<=int(u)-7
                intervals=[ntp_interval(x) for x in pairs]
                lo=max(x for x,y in intervals);hi=min(y for x,y in intervals);assert lo<=hi
                elapsed=max(abs(sec-Q(b[n][0],10**9)-v/1000) for v in (lo,hi) for n in ("begin","finish"))
                padding=1+elapsed*Q(1,2)/Q(9995,10000)
                l,h=lo-padding,hi+padding
                assert Q(b["finish"][0],10**9)+h/1000<sec
                assert all(abs((b[n][0]-a[0])-(b[n][1]-a[1]))<=10**7 for n in ("begin","finish"))
                return float(l),float(h)
            except (AssertionError,KeyError,ValueError):continue
        return None

    @lru_cache(None)
    def candidates(k,sec):
        if clock(sec) is None:return [],"uncalibrated"
        lo,hi=clock(sec);cut=sec*1000;venue=k.split("_")[0]
        if p["last_ms"]+lo<=cut:return [],"after_recording"
        if not confirmed[k] or confirmed[k][0]+1+hi>=cut:return [],"no_confirmed_ack"
        if any(ms+lo<=cut for ms,_ in source["stops"].get(venue,[])):return [],"feed_interrupted"
        prior=[];ambiguous=[]
        for q in source["events"][k]:
            if q[0]+1+hi<cut:prior=q
            elif q[0]+lo<cut:ambiguous.append(q)
            else:break
        if not prior or prior[1]<=confirmed[k][1]:return [],"no_prior_quote"
        opts=[prior,*ambiguous]
        if min(q[0]+lo for q in opts)<cut-3000:return [],"stale_callback"
        if any(None in q[2:6] for q in opts):return [],"incomplete_quote"
        if any(not 0<D(q[2])<D(q[3]) or min(D(q[4]),D(q[5]))<=0 for q in opts):return [],"invalid_quote"
        return opts,None

    counts=Counter(); diag=defaultdict(Counter)
    max_common_innovation=D(0); joint_event_clocks=0
    gap_counts=Counter(); max_gap={}; max_gap_sufficient_counts=Counter()
    keys=list(source["events"])
    for idx,r in enumerate(result["clocks"]):
        t=BEGIN+idx;assert r["t"]==t
        near={}; then={}; proofs=[]
        for key in keys:
            qs,why=candidates(key,t-1);near[key]=qs
            assert why==r["reasons"][key]
            diag[key][why or "ready"]+=1
            proof=False
            if qs and all(q[-1] is not None for q in qs):
                diag[key]["exchange_event_timestamp_present"]+=1
                proof=all(0 <= (t-1)*10**6-q[-1] <= 3000000 and q[-1]<=(q[0]+clock(t-1)[0])*1000 for q in qs)
                if proof:diag[key]["exchange_event_chronology"]+=1
            proofs.append(proof)
            if key.startswith("coinbase"):then[key]=candidates(key,t-11)[0]
        joint_event_clocks+=all(proofs)
        ready=all(near.values()); tested=ready and all(then.values())
        assert ready==r["ready"] and tested==r["tested"]
        counts["ready"]+=ready;counts["tested"]+=tested
        side=0;room=None
        if ready:
            for label,seller_key,buyer_key in [("long","coinbase_","kraken_"),("short","kraken_","coinbase_")]:
                candidates_gap=[]
                for c,size in (("BTC",D(".003")),("ETH",D(".03"))):
                    seller,buyer=near[seller_key+c],near[buyer_key+c]
                    if min(D(q[4]) for q in seller)<size or min(D(q[5]) for q in buyer)<size:break
                    candidates_gap.append(min(D(q[2]) for q in seller)/max(D(q[3]) for q in buyer)-1)
                if len(candidates_gap)==2:
                    max_gap_sufficient_counts[label]+=1
                    shared=min(candidates_gap)
                    gap_counts[label]+=shared>D(".00267")
                    max_gap[label]=max(max_gap.get(label,shared),shared)

        if tested:
            bull=[];bear=[]
            for c in ("BTC","ETH"):
                key="coinbase_"+c
                curr=[D(q[2])+D(q[3]) for q in near[key]]
                old=[D(q[2])+D(q[3]) for q in then[key]]
                bull.append(min(curr)/max(old)-1);bear.append(1-max(curr)/min(old))
            max_common_innovation=max(max_common_innovation,min(bull),min(bear))
            side=1 if min(bull)>D(".00267") else -1 if min(bear)>D(".00267") else 0
            if side:
                ratios=[]
                for c,size in [("BTC",D(".003")),("ETH",D(".03"))]:
                    seller,buyer=(near["coinbase_"+c],near["kraken_"+c]) if side==1 else (near["kraken_"+c],near["coinbase_"+c])
                    sufficient=all(D(q[4])>=size for q in seller) and all(D(q[5])>=size for q in buyer)
                    ratios.append(min(D(q[2]) for q in seller)/max(D(q[3]) for q in buyer)-1 if sufficient else D("-1"))
                room=min(ratios)
        passed=room is not None and room>D(".00267")
        assert r["innovation"]==side and r["opportunity"]==passed
        assert (r["minimum_room"] is None if room is None else D(r["minimum_room"])==room)
        counts["innovations"]+=bool(side);counts["opportunities"]+=passed
    assert len(result["clocks"])==result["scheduled"]==300
    assert all(result[k]==v for k,v in counts.items()) and dict(diag)==result["diagnostics"]
    assert result["orders"]==0 and result["account_pnl"] is None
    print(dict(counts),"joint_exchange_event_proof",joint_event_clocks,"strongest_robust_common_ten_second_bp",max_common_innovation*10000)
    print("both_crosses_bp_by_direction", {k:float(v*10000) for k,v in max_gap.items()},"size_proven",dict(max_gap_sufficient_counts),"gaps_above_threshold",dict(gap_counts))
if __name__ == "__main__":audit("--raw" in sys.argv)
