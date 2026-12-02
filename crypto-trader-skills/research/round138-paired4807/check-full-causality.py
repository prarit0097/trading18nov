from bisect import bisect_right
from hashlib import sha256
from decimal import Decimal as D
from pathlib import Path
import json

import sys
root = Path(sys.argv[1])
out = Path(__file__).parent
load = lambda p: json.loads((root/p).read_bytes())
sumhash = lambda p: sha256((root/p).read_bytes()).hexdigest()
vnames = ("HTX", "OKX")
trace_path = "round138/log4807/terminal-reads-4807.json"
feed_path = "round137/paired4807/full-window"
gap_path = "round136/paired-fmz-4807/ws-qa-gaps-over-3s.json"
d=load(trace_path)
gap=load(gap_path)
m=load(feed_path+"/engine-feed-manifest.json")
caps=load("round136/htx-okx-4807/receipt.json")
start,stop=d["start"],d["end"]
assert (start,stop)==(m["start_ms"],m["end_exclusive_ms"])
assert sumhash(feed_path+"/engine-feed-manifest.json")==d["feed_manifest_sha256"]
books,times,ticks,feed_stats,market_frames={},{},{},{},{}
for v in vnames:
    seal=m["markets"][v]
    fpath=feed_path+"/"+seal["file"]
    assert sumhash(fpath)==seal["sha256"]
    f=load(fpath)
    rows=f["data"]
    market_frames[v]=rows
    assert all(a[0]<=b[0] for a,b in zip(rows,rows[1:]))
    books[v]=[x for x in rows if x[1] and x[2]]
    times[v]=[x[0] for x in books[v]]
    dp,dq=map(lambda k:D(str(f["detail"][k])),("priceTick","volumeTick"))
    ticks[v]=dp
    p=f"round136/htx-okx-4807/{v.lower()}.ndjson"
    cs=next(x for x in caps["receipts"] if x["venue"]==v)
    assert cs["sha256"]==sumhash(p)
    raw=[json.loads(line,parse_float=D) for line in (root/p).read_bytes().splitlines()]
    available=None
    inside=[]
    b=0
    t=0
    for x in raw:
        r=x["receive_ms"]
        e=x["data"]
        if x["kind"]=="depth":
            levels=lambda side:[[int(D(price)/dp),int(D(size)/dq)] for price,size,*_ in e[side] if D(size)>=dq][:3]
            pair=[levels("asks"),levels("bids")]
            if r<start: available=(r,pair)
            else:
                inside.append((r,*pair,[]))
                b+=1
        elif r>=start:
            rec=e["data"] if v=="HTX" else e
            values=[(y["direction"],y["price"],y["amount"]) if v=="HTX" else (y["side"],y["px"],y["sz"]) for y in rec]
            inside.append((r,[],[],[[r,int(side=="sell"),int(D(price)/dp),int(D(size)/dq)]
                                    for side,price,size in values if D(size)>=dq]))
            t+=len(values)
    assert rows[0][0]==start and rows[0][1:3]==available[1] and available[0]<start
    assert inside==[(r[0],r[1],r[2],r[6]) for r in rows[1:]]
    times[v][0]=available[0]
    feed_stats[v]={"book_rows":b,"trade_records":t,"carry_from":available[0],"normalized_sha256":seal["sha256"]}

orders=d["trace"]; ledger=d["native_ledger"]
assert len(orders)==len(ledger)==280
largest_latest={v:0 for v in vnames}
largest_witness_at_decision=0
largest_witness_at_second_ack=0
matches_strict=0
exceptions=[]
def latest(v,clock):
    ix=bisect_right(times[v],clock)-1
    assert ix>=0 and times[v][ix]<=clock
    return ix
for idx,(h,o) in enumerate(zip(orders[::2],orders[1::2])):
    k=idx*2
    ident=idx+1
    decision=h["start"]
    assert (h["venue"],o["venue"])==vnames and h["end"]==o["start"] and h["method"]!=o["method"]
    assert (ledger[k][4],ledger[k+1][4])==(ident,ident) and (ledger[k][1],ledger[k+1][1])==(h["end"],o["end"])
    for leg in (h,o):
        v=leg["venue"]
        for clk in (leg["start"],leg["end"]):
            largest_latest[v]=max(largest_latest[v],clk-times[v][latest(v,clk)])
    hi,oi=(1,2) if h["method"]=="Buy" else (2,1)
    hh=latest("HTX",decision-200)
    oo=latest("OKX",decision)
    def matches(first,second):
        p=books["HTX"][first][hi][0][0]*ticks["HTX"]
        q=books["OKX"][second][oi][0][0]*ticks["OKX"]
        return abs((D(str(h["args"][0]))+D(str(o["args"][0])))-(p+q))<D("0.0000001")
    if matches(hh,oo):
        matches_strict+=1
    else:
        strict=oo
        while decision-times["OKX"][oo]<3000 and not matches(hh,oo): oo-=1
        assert matches(hh,oo)
        exceptions.append({"pair_id":ident,"decision":decision,"selected_prior_OKX_time":times["OKX"][oo],
                           "latest_OKX_time_at_decision":times["OKX"][strict],"HTX_time":times["HTX"][hh]})
    old=min(times["HTX"][hh],times["OKX"][oo])
    assert old<=decision
    largest_witness_at_decision=max(largest_witness_at_decision,decision-old)
    largest_witness_at_second_ack=max(largest_witness_at_second_ack,o["end"]-old)

assert matches_strict==139 and len(exceptions)==1 and exceptions[0]["pair_id"]==28
assert largest_witness_at_second_ack < 3000
gstart,gstop=1796216493822,1796216502813
assert not [o for o in orders if o["start"]<gstop and o["end"]>gstart]
assert not [row for frames in market_frames.values() for row in frames if gstart < row[0] < gstop and row[6]]
last_htx_ask=books["HTX"][latest("HTX",gstart)][1][0][0]*ticks["HTX"]
recovery_htx_ask=books["HTX"][latest("HTX",1796216502617)][1][0][0]*ticks["HTX"]
terminal_htx_history=d["nativeAdministrativeReads"][0]["reads"][0]["value"]
affected=next(o for o in terminal_htx_history if o["Id"]==25)
assert affected["Status"]==1 and affected["DealAmount"]==0.0125
assert last_htx_ask > D(str(affected["Price"])) >= recovery_htx_ask
first_read=1796216493822
last_read=1796216502222
htx=[r for r in d["source_htx_open_order_reads"] if first_read<=r["end"]<=last_read]
assert all([(o["Id"],o["DealAmount"]) for o in r["result"]]==[(6,0),(23,0),(25,0)] for r in htx)
removed=next(r for r in d["source_htx_open_order_reads"] if r["end"]>last_read)
assert removed["start"]==1796216502622 and [o["Id"] for o in removed["result"]]==[6,23]
okx=[r for r in d["source_account_reads"] if r["venue"]=="OKX" and first_read<=r["end"]<=1796216503722]
assert all(r["result"]==okx[0]["result"] for r in okx)
report={"strategy_id":4807,"trace_sha256":sumhash(trace_path),"feed_manifest_sha256":d["feed_manifest_sha256"],
"capture_gap_report_sha256":sumhash(gap_path),"capture_checks":feed_stats,"pairs":140,"legs":280,
"no_submissions_overlap_gap":True,"max_latest_same_venue_age_ms_at_submission_or_ack":largest_latest,
"source_price_sum_matches_nominal_depth_end_clocks":matches_strict,"source_price_sum_consistent_with_past_only_prior_rows":140,
"prior_row_exception":exceptions,"all_pairs_past_only_price_witness_max_age_at_decision_ms":largest_witness_at_decision,
"all_pairs_past_only_price_witness_max_age_at_second_ack_ms":largest_witness_at_second_ack,
"gap_htx_open_ids_zero_executed_checks":{"ids":[6,23,25],"reads":len(htx),"last_unchanged_end":last_read,
"first_order_25_missing_read_start":removed["start"],"first_order_25_missing_read_end":removed["end"],
"earliest_recovery_quote_HTX":1796216502617,
"terminal_order_25":affected,"last_stale_ask":str(last_htx_ask),"first_recovery_ask":str(recovery_htx_ask)},
"gap_okx_unchanged_account_reads":len(okx),
"limit":"Order Time is submission time. Native exact fill timestamps are absent. Across the gap HTX 25 has a zero-then-filled interval bracketing recovery; the stale HTX ask 59895.51 was above its 59893.43 buy limit, and first recovery ask 59893.15 was below it. No trades were captured during the common gap. Source quote identity is a price-sum witness, not a full depth return trace for the 16-minute run."}
(out/"full-4807-past-only-quote-audit.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")
print(json.dumps(report,indent=2))
