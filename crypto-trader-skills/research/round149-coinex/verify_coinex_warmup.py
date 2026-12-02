from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
import json
import re
import sys
import yaml

PERIODS_MINUTES=(1,3,5,15,30,60)
WARMUP=51
PINNED="6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f"

def iso(ms):
    return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat(timespec="milliseconds")

def receipt_ms(value):
    return int(parsedate_to_datetime(value).timestamp()*1000)

def downloaded(item):
    request=Request(item["url"],headers={"User-Agent":"Historical market evidence verifier"})
    with urlopen(request,timeout=12) as response:
        content=response.read(400001)
        assert response.status==200 and len(content)<=400000
    assert sha256(content).hexdigest()==item["sha256"]
    records=yaml.safe_load(content)["http_interactions"]
    assert len(records)==1
    record=records[0]
    assert record["recorded_at"]==item["recorded_at"] and record["request"]["uri"]==item["endpoint"]
    payload=json.loads(record["response"]["body"]["string"])
    assert payload["code"]==0 and record["response"]["status"]["code"]==200
    return receipt_ms(record["recorded_at"]),payload["data"]

def warmup(events,interval):
    span=60_000*interval
    earliest,latest=events[0][0],events[-1][0]
    first_bar_open=(-(-earliest//span))*span
    cutoff=latest//span*span
    expected=list(range(first_bar_open,cutoff,span))
    observed=Counter(stamp//span*span for stamp,_,_,_ in events if first_bar_open<=stamp<cutoff)
    streak=0
    for opened in reversed(expected):
        if opened not in observed:
            break
        streak+=1
    return {"interval_minutes":interval,"completed_calendar_buckets_bounded_by_prints":len(expected),
            "complete_buckets_with_observed_trades":len(observed),
            "last_consecutive_nonempty_buckets":streak,
            "completed_bucket_count_can_meet_51_record_gate":len(observed)>=WARMUP,
            "missing_intervals_within_observed_span":len(expected)-len(observed),
            "boundary_rule":"Exclude the partial first and last buckets. Count only event-bounded UTC buckets with captured activity. This gives no guarantee of an exact CoinEx GetRecords response."}

def assess_episode(book, trades):
    book_seen,orderbook=book
    deals_seen,prints=trades
    events=sorted((int(p["date_ms"]),int(p["id"]),Decimal(p["price"]),Decimal(p["amount"])) for p in prints)
    assert len(events)==len({x[1] for x in events})==1000
    assert all(p>0 and q>0 for _,_,p,q in events)
    assert events[-1][0]<=deals_seen and book_seen<=deals_seen
    assert events[-1][0]<=book_seen
    bid=Decimal(orderbook["bids"][0][0])
    ask=Decimal(orderbook["asks"][0][0])
    last=events[-1][2]
    assert bid<ask
    return {
        "snapshot_recorded_at_utc":iso(book_seen),
        "deals_capture_clock_utc":iso(deals_seen),
        "capture_skew_seconds":(deals_seen-book_seen)/1000,
        "start_utc":iso(events[0][0]),
        "end_utc":iso(events[-1][0]),
        "count":len(events),
        "unique_trade_ids":len({x[1] for x in events}),
        "largest_observed_time_gap_seconds":max((b[0]-a[0])/1000 for a,b in zip(events,events[1:])),
        "last_print_to_depth_seconds":(book_seen-events[-1][0])/1000,
        "btc_bch_market":{ "best_bid":str(bid),"best_ask":str(ask),"last_deal_price":str(last),
                          "depth_last_if_present":orderbook.get("last"),
                          "last_deal_strictly_between_quotes":bid<last<ask,
                          "last_deal_at_or_above_ask":last>=ask,
                          "last_deal_at_or_below_bid":last<=bid},
        "warmup_count_diagnostics":[warmup(events,p) for p in PERIODS_MINUTES],
        "trade_response_spans_after_book":events[-1][0]>book_seen,
    }

def main(prior_path,pinned_path,output):
    source=pinned_path.read_bytes()
    assert sha256(source).hexdigest()==PINNED
    text=source.decode()
    assert re.search(r"GetRecords\);\s*if \(records.length<=50\)",text)
    assert "processor.retryBuy(exc_obj,last,position_unit)" in text
    assert re.search(r"order_wait_secs\s*=\s*120000",text)
    prior=json.loads(prior_path.read_bytes())
    samples=[(revision,prior["native_cassette_pairs"][revision]) for revision in prior["native_cassette_pairs"]]
    tasks=[item[key] for _,item in samples for key in ("order_book","trade")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        pairs=list(pool.map(downloaded,tasks))
    results={revision:assess_episode(*pairs[2*i:2*i+2]) for i,(revision,_) in enumerate(samples)}
    report={"source_strategy_sha256":PINNED,"original_record_count_gate":WARMUP,
            "original_order_visit_after_ms":120000,"observed":results}
    output.write_text(json.dumps(report,indent=2)+chr(10),encoding="utf-8")
    for revision,case in results.items():
        print(revision[:8],case["largest_observed_time_gap_seconds"],case["btc_bch_market"])
        print([(r["interval_minutes"],r["complete_buckets_with_observed_trades"],r["last_consecutive_nonempty_buckets"])
               for r in case["warmup_count_diagnostics"]])

if __name__=="__main__":
    main(*map(Path,sys.argv[1:]))
