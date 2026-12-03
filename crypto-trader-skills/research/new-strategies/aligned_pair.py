"""Causal, bounded L1 endpoint study at one fixed UTC-clock pair."""
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
import gzip
import json
from math import isfinite
from pathlib import Path
import sqlite3
import sys

from abstention_verified import decision,wrapper
from basket_replay import CASH,PRODUCTS,reserve
from depth_replenishment import SYMBOLS,UNITS
from observer_clock import classify
from aligned_pair_capture import SLOT,SCRATCH,ROOT
from residual_forward import RUN

PROTOCOL="65effb7956199c0728ecf1c103405d65ae299806516e070d68b8e10062863754"
PACK=ROOT/"aligned_pair_evidence.json.gz";OUT=ROOT/"aligned_pair_results.json"
ORDERS=[dict(symbol=s,quantity=str(UNITS[s]),leverage=5) for s in SYMBOLS]
FEE=D(".00059");DRAG=D(".00030")
INTERRUPT={"connection_end","subscription_error","book_gap","book_stale"}


def sha(b):return sha256(b).hexdigest()


def recover():
    run=json.loads((SCRATCH/"checkpoint.json").read_bytes())
    path,=SCRATCH.glob("run-*");status=json.loads((path/"status.json").read_bytes())
    assert run["returncode"]==0 and status["terminal"]=="duration_reached" and run["slot"]==SLOT and run["protocol"]==PROTOCOL
    assert status["program_sha256"]==run["recorder_sha256"]==sha((ROOT/"passive_microtape.mjs").read_bytes())
    assert SLOT-35<=status["start_ms"]/1000<SLOT-30 and status["nominal_end_ms"]-status["start_ms"]==680000
    rows=[]
    for c in status["chunks"]:
        blob=(path/c["file"]).read_bytes();raw=gzip.decompress(blob)
        assert sha(blob)==c["sha256"] and sha(raw)==c["uncompressed_sha256"]
        seg=[json.loads(q) for q in raw.splitlines()];assert len(seg)==c["rows"];rows.extend(seg)
    assert [q["observation_seq"] for q in rows]==list(range(1,len(rows)+1))
    assert all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    captured=run.get("decision",{}).get("payload")
    if captured is not None:
        with closing(sqlite3.connect((RUN/"receipts.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            current=db.execute("SELECT payload FROM receipt WHERE slot=? AND phase='decision'",(SLOT,)).fetchone()
        assert current==(captured,) and sha(captured.encode())==run["decision"]["sha256"]
    run={k:v for k,v in run.items() if k not in ("pid","recorder_pid")}
    snap=dict(run=run,products=json.loads(PRODUCTS.read_bytes())["products"],product_sha256=sha(PRODUCTS.read_bytes()),
              recorder={k:status[k] for k in ("source","start_ms","nominal_end_ms","terminal","program_sha256","chunks","counts","connection")},
              total_rows=len(rows),books_and_controls=[r for r in rows if r["kind"] in ("control","book")])
    buf=json.dumps(snap,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if PACK.exists():assert gzip.decompress(PACK.read_bytes())==buf
    else:PACK.write_bytes(gzip.compress(buf,mtime=0))


def calibrated(probe,ref,utc,pre):
    obs=[classify(q) for q in probe["samples"]]
    assert [q["server"] for q in probe["samples"]]==["time.google.com","time.windows.com"]
    out=dict(samples=obs,range_ms=None)
    if any(d["state"]!="measured" for d in obs):return out
    lo,hi=max(q["lower_ms"] for q in obs),min(q["upper_ms"] for q in obs)
    if hi<lo:return out
    left,right=probe["begin"],probe["finish"]
    # Resolve a conservative local interval for the UTC target; allow the drift bound in the denominator.
    distance=max(abs(utc-v/1e9-o/1000) for v in (left[0],right[0]) for o in (lo,hi))/(1-.0005)
    allowance=1+.5*distance
    out.update(provider_intersection=[lo,hi],padding_ms=allowance)
    if any(abs((x[0]-ref[0])-(x[1]-ref[1]))>10_000_000 for x in (left,right)):return out
    if pre and right[0]/1e9+(hi+allowance)/1000>=utc:return out
    if not pre and left[0]/1e9+(lo-allowance)/1000<=utc:return out
    out["range_ms"]=[lo-allowance,hi+allowance]
    return out


def phase(utc,rows,offset):
    if offset is None:return dict(usable=False,reasons=["clock_unverified"])
    g=utc*1000;lo,hi=offset
    # Local Date.now() is floored to integer ms. Latest certainly previous packet and all
    # later packets possibly previous form a conservative superset of selectable quotes.
    def possible(r):return (r["received_ms"]-g)+lo<=0
    def certain(r):return (r["received_ms"]+1-g)+hi<0
    obs=[q for q in rows if possible(q)]
    controls=[q for q in obs if q["kind"]=="control"]
    ack=any(certain(q) and q["event"]=="subscribed" and any(ch["name"]=="ob_l1" and set(ch["symbols"])==set(SYMBOLS) for ch in q["channels"]) for q in controls)
    interrupt=any(q["event"] in INTERRUPT or q["event"]=="invalid_market_message" and q.get("channel")=="ob_l1" for q in controls)
    stream_ok=ack and not interrupt and sum(q["event"]=="connection_open" for q in controls)==1
    details={}
    for s in SYMBOLS:
        eligible=[q for q in obs if q["kind"]=="book" and q["symbol"]==s]
        ix=next((j for j in range(len(eligible)-1,-1,-1) if certain(eligible[j])),None)
        candidates=[] if ix is None else eligible[ix:];reasons=set()
        if not stream_ok:reasons.add("subscription_or_stream_interruption")
        if not candidates:reasons.add("no_certain_prior_book")
        if any(a["publish_us"]>b["publish_us"] or a["exchange_us"]>b["exchange_us"] for a,b in zip(eligible,eligible[1:])):
            reasons.add("book_sequence_regressed")
        for r in candidates:
            if r["exchange_us"]>r["publish_us"]:reasons.add("exchange_update_after_publication")
            if (1000*r["received_ms"]-r["publish_us"])/1000+lo<0:reasons.add("publication_after_earliest_receipt")
            age=(utc*1_000_000-r["exchange_us"])/1000
            if not 0<=age<=3000:reasons.add("exchange_age_outside_0_to_3s")
            if not 0<D(r["bid"])<D(r["ask"]) or min(D(r[k]) for k in ("bid_contracts","ask_contracts"))<3:reasons.add("depth_or_spread")
        def extrema(key):
            vv=[D(r[key]) for r in candidates]
            return [str(min(vv)),str(max(vv))] if vv else None
        details[s]=dict(sequences=[r["observation_seq"] for r in candidates],bid=extrema("bid"),ask=extrema("ask"),
                        reasons=sorted(reasons),exchange_age_ms=[(utc*1_000_000-r["exchange_us"])/1000 for r in candidates])
    return dict(usable=all(not r["reasons"] for r in details.values()),symbols=details)


def payoffs(a,b,meta):
    results={}
    if not a["usable"] or not b["usable"]:return None
    for dirs in product((1,-1),repeat=4):
        sd=dict(zip(SYMBOLS,dirs));name="".join("L" if n>0 else "S" for n in dirs)
        quote=lambda phase,s,key:[D(v) for v in phase["symbols"][s][key]]
        opening={s:quote(a,s,"ask" if d>0 else "bid") for s,d in sd.items()}
        closing={s:quote(b,s,"bid" if d>0 else "ask") for s,d in sd.items()}
        # Every tick-grid stop/reserve is checked on every observed price, not just range bounds.
        # Filled below after per-phase quote candidates have been linked to original observations.
        possibilities=[a["symbols"][s]["ask_values" if sd[s]>0 else "bid_values"] for s in SYMBOLS]
        allowed=[]
        for choices in product(*possibilities):
            p={s:D(v) for s,v in zip(SYMBOLS,choices)}
            allowed.append(reserve(ORDERS,p,sd,meta,CASH,D(0)))
        if not allowed or any(v is None for v in allowed):
            results[name]=dict(status="risk_veto");continue
        risks=[v["planned_loss"] for v in allowed];margins=[v["margin"] for v in allowed]
        vals={}
        for factor in (D(1),D("1.5")):
            worst=best=D(0)
            for s,d in sd.items():
                net=[UNITS[s]*(d*(x-p)-(x+p)*(FEE+DRAG)*factor) for p in opening[s] for x in closing[s]]
                worst+=min(net);best+=max(net)
            vals["net" if factor==1 else "stress_net"]=[str(worst),str(best)]
        results[name]=dict(status="priced_public_endpoint",**vals,planned_loss_usd=[min(risks),max(risks)],
                           margin_usd=[min(margins),max(margins)])
    return results


def scenarios(entr,exit_,meta,label):
    res=payoffs(entr,exit_,meta)
    who=(label or {}).get("directions") if (label or {}).get("status")=="signal" else None
    name="".join("L" if who[s]>0 else "S" for s in SYMBOLS) if who else None
    rev=name.translate(str.maketrans("LS","SL")) if name else None
    def which(key):return res.get(key) if key and res is not None else None
    priced=[] if res is None else [v for v in res.values() if v["status"]=="priced_public_endpoint"]
    oracle={k:[str(max(D(r[k][j]) for r in priced)) for j in (0,1)] for k in ("net","stress_net")} if priced else None
    return dict(all_16_retrospective=res,always_long=which("LLLL"),original_direction=name,
                candidate=which(name),reverse=which(rev),best_hindsight_bound=oracle)


def study(e):
    cap=e["run"];data=e["books_and_controls"];meta=e["products"];ranges={};phases={}
    assert cap["slot"]==SLOT and cap["protocol"]==PROTOCOL==sha((ROOT/"aligned_pair_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
    assert cap["registered"][0]/1e9<SLOT-35 and cap["recorder_sha256"]==e["recorder"]["program_sha256"]
    byseq={r["observation_seq"]:r for r in data};assert len(byseq)==len(data)
    for name,utc in (("entry",SLOT+30),("exit",SLOT+630)):
        p=cap["phases"][name];assert p["utc"]==utc
        pre,post=(calibrated(p[k],cap["start"],utc,k=="before") for k in ("before","after"));a,b=pre["range_ms"],post["range_ms"]
        both=None if a is None or b is None else [max(a[0],b[0]),min(a[1],b[1])]
        if both is not None and both[0]>both[1]:both=None
        ranges[name]=dict(pre=pre,after_check=post,after_consistent=both is not None)
        phases[name]={}
        for method,r in (("causal",a),("retrospective",both),("uncorrected",[0,0])):
            scored=phase(utc,data,r)
            for s,rec in scored.get("symbols",{}).items():
                for key in ("bid","ask"):rec[key+"_values"]=sorted({byseq[i][key] for i in rec["sequences"]},key=D)
            phases[name][method]=scored
    rr=cap["decision"];pre=ranges["entry"]["pre"]["range_ms"];label=None
    if rr.get("payload") is not None:
        ref=wrapper(rr["payload"].encode());assert ref["sha256"]==rr["sha256"]
        local_read=rr["observed"][0]/1e9
        verified=decision(SLOT,ref,local_read,meta)
        if pre is not None and local_read+pre[1]/1000<SLOT+30:label=verified
    outcomes={k:scenarios(phases["entry"][k],phases["exit"][k],meta,label) for k in ("causal","uncorrected","retrospective")}
    return dict(protocol=PROTOCOL,evidence_sha256=sha(PACK.read_bytes()),slot=SLOT,calibrations=ranges,phases=phases,
                original_timely_decision=label,outcomes=outcomes,orders=0,account_pnl=None,funding=None,protective_path=None)


if __name__=="__main__":
    if "--seal" in sys.argv:recover()
    result=study(json.loads(gzip.decompress(PACK.read_bytes())))
    if OUT.exists():assert json.loads(OUT.read_bytes())==result
    else:OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("timely decision",result["original_timely_decision"],"phases",[(k,{a:q["usable"] for a,q in v.items()}) for k,v in result["phases"].items()])
    print("always-long",result["outcomes"]["causal"]["always_long"])
