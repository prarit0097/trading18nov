"""Offline grading of a sealed native stream at the actual original London R6 receipt times."""
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
import sys

from observer_clock import classify
from r6_london_native import CAP,CLOCKS,LOCAL,REC,REG,ROOT,STATE,checked,digest,registered_directory

SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def bounds(probe,epoch,anchor):
    if not probe or not probe.get("samples"):return None
    assert [r["server"] for r in probe["samples"]]==["time.google.com","time.windows.com"]
    readings=[classify(q) for q in probe["samples"]]
    if any(r["state"]!="measured" for r in readings):return None
    begin,end=probe["begin"],probe["finish"]
    if end[0]/1e9>=epoch:return None
    if any(abs((x[0]-anchor[0])-(x[1]-anchor[1]))>10_000_000 for x in (begin,end)):return None
    a=max(r["lower_ms"] for r in readings);b=min(r["upper_ms"] for r in readings)
    if a>b:return None
    padding=1+.5*max(abs(epoch-v[0]/1e9) for v in (begin,end))/(1-.0005)
    return [a-padding,b+padding]


def observations():
    paths=list(LOCAL.glob("run-*/status.json"))
    if len(paths)!=1:return [],None
    state=json.loads(paths[0].read_bytes());assert state["program_sha256"]==REC and state["raw_bytes"]<=CAP*2**20
    assert state["source"]=="wss://socket-ind-pub.testnet.deltaex.org" and set(state["symbols"])==set(SYMS)
    assert set(state["channels"])=={"ob_l1","trades","mark_price"}
    recordings=[];last_time=0;last_seq=0
    for c in state["chunks"]:
        encoded=(paths[0].parent/c["file"]).read_bytes();raw=gzip.decompress(encoded)
        assert sha256(encoded).hexdigest()==c["sha256"] and sha256(raw).hexdigest()==c["uncompressed_sha256"]
        lines=raw.splitlines();assert len(lines)==c["rows"]
        for line in lines:
            r=json.loads(line);assert last_seq+1==r["observation_seq"] and r["received_ms"]>=last_time
            last_seq=r["observation_seq"];last_time=r["received_ms"]
            if r["kind"] in ("book","mark","control"):recordings.append(r)
    return recordings,{k:state[k] for k in ("program_sha256","source","start_ms","nominal_end_ms","terminal","counts","chunks","raw_bytes")}


def phase(g,offset,series):
    if offset is None:return dict(usable=False,reason="preclock_unverified")
    if not series or not series[0]["received_ms"]<g<series[-1]["received_ms"]:
        return dict(usable=False,reason="outside_sealed_coverage")
    # Host times fix which local packets could have been visible. NTP bounds apply only to exchange UTC comparisons.
    board={};ack=set();connections=0;interrupted=set();histories={}
    for r in series:
        if r["received_ms"]>g:break
        if r["kind"]=="control":
            ev=r["event"]
            if ev=="connection_open":connections+=1
            if ev in ("connection_end","subscription_error"):interrupted.update(("book","mark"))
            if ev in ("book_gap","book_stale"):interrupted.add("book")
            if ev=="invalid_market_message":
                if r.get("channel")=="ob_l1":interrupted.add("book")
                if r.get("channel")=="mark_price":interrupted.add("mark")
            if ev=="subscribed" and r["received_ms"]+1<g:
                for q in r["channels"]:
                    if q["name"]=="ob_l1" and set(q["symbols"])==set(SYMS):ack.add("book")
                    if q["name"]=="mark_price" and set(q["symbols"])=={"MARK:"+s for s in SYMS}:ack.add("mark")
        else:
            group=histories.setdefault((r["symbol"],r["kind"]),[])
            group.append(r)
    for s in SYMS:
        coin={};board[s]=coin
        for kind in ("book","mark"):
            rr=histories.get((s,kind),[]);idx=next((i for i in range(len(rr)-1,-1,-1) if rr[i]["received_ms"]+1<g),None)
            possible=[] if idx is None else rr[idx:];issues=set()
            if connections!=1 or kind not in ack or kind in interrupted:issues.add("stream_continuity")
            if not possible:issues.add("no_definite_prior_packet")
            if any(x["publish_us"]>y["publish_us"] or x["exchange_us"]>y["exchange_us"] for x,y in zip(rr,rr[1:])):issues.add("source_sequence_regression")
            for q in possible:
                lag=g-q["received_ms"];source=g-q["exchange_us"]/1000
                if q["exchange_us"]>q["publish_us"] or q["publish_us"]/1000>q["received_ms"]+offset[0]:issues.add("source_after_receipt")
                if source+offset[0]<0 or source+offset[1]>3000 or lag>3000:issues.add("age")
                if kind=="book":
                    bid,ask=D(q["bid"]),D(q["ask"])
                    if not 0<bid<ask or min(D(q["bid_contracts"]),D(q["ask_contracts"]))<3 or ask-bid>bid*D(".003"):issues.add("price_depth_or_spread")
                elif D(q["price"])<=0:issues.add("invalid_mark")
            keys=("observation_seq","received_ms","publish_us","exchange_us")+(("bid","ask","bid_contracts","ask_contracts") if kind=="book" else ("price",))
            coin[kind]=dict(issues=sorted(issues),possible=[{k:q[k] for k in keys} for q in possible])
    return dict(usable=all(not x["issues"] for s in board.values() for x in s.values()),clock_ms=offset,markets=board)


def audit():
    checked();cap=json.loads(STATE.read_bytes());tape,rec=observations();output={}
    for t in CLOCKS:
        row=cap["decisions"].get(str(t))
        if row is None:output[t]=dict(status="missing" if cap["terminal"] else "pending");continue
        verdict=dict(status=row["status"]);output[t]=verdict
        if row.get("sha256"):
            blob=(registered_directory(t)/f"{t}.json").read_bytes()
            assert sha256(blob).hexdigest()==row["sha256"] and json.loads(blob).get("observed_at")==row.get("original_observed_at")
            verdict.update(receipt_sha256=row["sha256"],observed_at=row["original_observed_at"],family_status=row.get("family_status"))
        if row["status"]!="verified_original_public_signal":continue
        verified=row["verified"][0]/1e9;observed=row["original_observed_at"]
        assert t<=observed<=row["first_read"][0]/1e9<=verified<t+60 and set(row["sides"])==set(SYMS)
        verdict["sides"]=row["sides"];verdict["phases"]={}
        for k,v,probe in (("producer",observed,t),("entry",verified,t),("exit",verified+600,t+600)):
            interval=bounds(cap["probes"].get(str(probe)),v,cap["capture_start"])
            verdict["phases"][k]=dict(local_host_seconds=v,assessment=phase(v*1000,interval,tape))
    return dict(registration_sha256=digest(REG,True),terminal=cap["terminal"],recorder=rec,slots=output,orders=0)


if __name__=="__main__":
    result=audit()
    if "--save" in sys.argv:
        assert result["terminal"],"Terminal prefix required before publishing"
        p=ROOT/"r6_london_native_results.json.gz";raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        if p.exists():assert gzip.decompress(p.read_bytes())==raw
        else:p.write_bytes(gzip.compress(raw,mtime=0))
    print(json.dumps({str(k):v["status"] for k,v in result["slots"].items()}))
