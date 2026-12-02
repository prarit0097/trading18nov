"""Audit sealed public Bybit observations against contemporaneous Delta testnet books."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path

SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
BYBIT="wss://stream.bybit.com/v5/public/linear"
DELTA="wss://socket-ind-pub.testnet.deltaex.org"
BREAKS={"connection_open","connection_end","book_stale","book_gap","invalid_market_message","subscription_error"}


def rows(root,status,selected):
    previous=None
    for c in selected:
        name=c["file"]
        if Path(name).name!=name:
            raise ValueError("Invalid chunk name")
        raw=(root/name).read_bytes()
        buf=gzip.decompress(raw)
        if sha256(raw).hexdigest()!=c["sha256"] or sha256(buf).hexdigest()!=c["uncompressed_sha256"]:
            raise ValueError("Mismatched chunk integrity")
        lines=buf.splitlines()
        if len(lines)!=c["rows"]:
            raise ValueError("Mismatched chunk count")
        for line in lines:
            r=json.loads(line)
            seq,received=r["observation_seq"],r["received_ms"]
            if previous is not None and seq!=previous+1:
                raise ValueError("Noncontinuous local observation sequence")
            if not int(name.split(".")[0])<=received<int(name.split(".")[0])+300000:
                raise ValueError("Receipt outside chunk interval")
            previous=seq
            yield r


def bybit_observations(items):
    events,spans,gaps=[],[],[]
    connection=ack_ms=last_alive=None
    frame=None
    next_item=0
    left=right=None
    for r in items:
        t=r["received_ms"]
        left=t if left is None else min(left,t)
        right=t if right is None else max(right,t)
        kind=r["kind"]
        if kind!="liquidation" and frame is not None and next_item!=len(frame[3]["data"]):
            raise ValueError("Published frame items missing from normalized evidence")
        if kind=="control":
            event=r["event"]
            if event=="subscribed":
                if r["raw"].get("success") is not True or set(r["topics"])!={"allLiquidation."+s+"T" for s in SYMS}:
                    raise ValueError("Invalid Bybit subscription receipt")
                connection=r["connection"];ack_ms=last_alive=t
            elif event=="pong" and r["connection"]==connection:
                if r["raw"].get("ret_msg")!="pong" or r["raw"].get("success") is not True:
                    raise ValueError("Invalid Bybit liveness receipt")
                if last_alive is not None and 0<=t-last_alive<=31000:
                    if spans and spans[-1][0]==connection and spans[-1][2]==last_alive:
                        spans[-1][2]=t
                    else:
                        spans.append([connection,last_alive,t])
                elif last_alive is not None:
                    gaps.append(dict(reason="heartbeat_gap",connection=connection,from_ms=last_alive,to_ms=t))
                last_alive=t
            elif event in {"connection_open","connection_attempt","connection_end","invalid_frame","invalid_ack","invalid_pong"}:
                if event=="connection_end":
                    gaps.append(dict(reason=r.get("reason"),connection=r["connection"],last_liveness_ms=last_alive,to_ms=t))
                connection=ack_ms=last_alive=None
            continue
        if kind=="frame":
            wire=r["wire_text"]
            if sha256(wire.encode()).hexdigest()!=r["frame_sha256"]:
                raise ValueError("Raw wire digest differs")
            frame=(r["frame"],r["connection"],r["frame_sha256"],json.loads(wire))
            next_item=0
            continue
        if kind!="liquidation":
            raise ValueError("Unknown receipt kind")
        if frame is None or (r["frame"],r["connection"],r["frame_sha256"])!=frame[:3]:
            raise ValueError("Missing original Bybit frame")
        wire=frame[3]
        if r["frame_item_index"]!=next_item:
            raise ValueError("Frame items reordered or duplicated")
        next_item+=1
        item=wire["data"][r["frame_item_index"]]
        if (item!=r["raw_item"] or item["T"]*1000!=r["exchange_us"] or wire["ts"]*1000!=r["publish_us"]
            or item["s"]!=r["symbol"]+"T" or item["S"]!=r["source_position_side"]
            or item["v"]!=r["executed_size"] or item["p"]!=r["bankruptcy_price"]):
            raise ValueError("Derived event differs from published frame")
        reason=None
        if connection!=r["connection"] or ack_ms is None or not ack_ms<=item["T"]<=t:
            reason="outside_acknowledged_coverage"
        elif last_alive is None or not 0<=t-last_alive<=31000:
            reason="heartbeat_unverified"
        elif not all(0<=t*1000-r[k]<=3000000 for k in ("exchange_us","publish_us")):
            reason="stale_or_future_liquidation"
        elif r.get("ambiguous_repeat"):
            reason="ambiguous_liquidation_identity"
        events.append(dict(row=r,reason=reason))
    if frame is not None and next_item!=len(frame[3]["data"]):
        raise ValueError("Incomplete terminal frame")
    return events,spans,gaps,(left,right)


def index_delta(items):
    books=defaultdict(list)
    breaks=defaultdict(list)
    left=right=None
    for r in items:
        t=r["received_ms"];kind=r["kind"];s=r.get("symbol")
        left=t if left is None else min(left,t)
        right=t if right is None else max(right,t)
        if kind=="control" and r["event"] in BREAKS:
            for symbol in ((s,) if s in SYMS else SYMS):
                breaks[symbol].append((t,r["observation_seq"]))
        if kind=="book" and s in SYMS:
            books[s].append((t,r["observation_seq"],r))
    for s in SYMS:
        books[s].sort(key=lambda v:v[:2])
        breaks[s].sort()
    return books,breaks,(left,right)


def quote_asof(index,s,clock):
    books,breaks,(left,right)=index
    if left is None or not left<=clock<=right:
        return {"reason":"outside_sealed_delta_receipts"}
    i=bisect_right(books[s],(clock,float("inf")))-1
    if i<0:
        return {"reason":"no_observed_delta_book"}
    t,seq,q=books[s][i]
    if t==clock:
        return {"reason":"cross_process_receipt_order_ambiguous"}
    j=bisect_right(breaks[s],(clock,float("inf")))-1
    if j>=0 and breaks[s][j]>(t,seq):
        return {"reason":"delta_connection_or_book_gap"}
    ages={"receipt_age_ms":clock-t,"exchange_age_ms":(clock*1000-q["exchange_us"])/1000,
          "publish_age_ms":(clock*1000-q["publish_us"])/1000}
    if not q["fresh"] or not all(0<=v<=3000 for v in ages.values()):
        return dict(reason="stale_or_future_delta_quote",**ages)
    if not 0<float(q["bid"])<float(q["ask"]) or min(float(q["bid_contracts"]),float(q["ask_contracts"]))<=0:
        return {"reason":"delta_book_unusable"}
    return dict(reason=None,source_seq=seq,connection=q["connection"],bid=q["bid"],ask=q["ask"],
                bid_contracts=q["bid_contracts"],ask_contracts=q["ask_contracts"],**ages)


def audit(bybit,delta):
    b,d=[json.loads((root/"status.json").read_bytes()) for root in (bybit,delta)]
    if b["source"]!=BYBIT or d["source"]!=DELTA:
        raise ValueError("Unexpected market venue")
    chunks=b["chunks"]
    events,spans,gaps,span=bybit_observations(rows(bybit,b,chunks))
    relevant=[c for c in d["chunks"] if span[0] is not None and
              int(c["file"].split(".")[0])<=span[1] and int(c["file"].split(".")[0])+300000>span[0]-3000]
    idx=index_delta(rows(delta,d,relevant))
    joined=[]
    for event in events:
        r=event["row"];t=r["received_ms"]
        quotes={s:quote_asof(idx,s,t) for s in SYMS} if event["reason"] is None else {}
        reason=event["reason"] or quotes[r["symbol"]]["reason"]
        joined.append(dict(symbol=r["symbol"],received_ms=t,event_ms=r["exchange_us"]//1000,
            publication_ms=r["publish_us"]//1000,local_seq=r["observation_seq"],connection=r["connection"],
            source_position_side=r["source_position_side"],executed_size=r["executed_size"],
            bankruptcy_price=r["bankruptcy_price"],reason=reason,matched_same_coin=reason is None,
            all_four_fresh=bool(quotes) and all(q["reason"] is None for q in quotes.values()),delta=quotes))
    return dict(bybit_run=bybit.name,delta_run=delta.name,bybit_sealed_range_ms=span,
                delta_verified_chunk_range_ms=idx[2],bybit_chunks={c["file"]:c["sha256"] for c in chunks},
                delta_chunks={c["file"]:c["sha256"] for c in relevant},
                heartbeat_bracketed_local_spans=spans,bybit_disconnects=gaps,bybit_observed_events=len(joined),
                join_results=dict(Counter(r["reason"] or "fresh_same_coin" for r in joined)),events=joined,
                silence_guarantees_no_liquidations=False,real_fills=0)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("bybit",type=Path);p.add_argument("delta",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    result=audit(args.bybit,args.delta)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(result["bybit_observed_events"],"observed;",result["join_results"])
