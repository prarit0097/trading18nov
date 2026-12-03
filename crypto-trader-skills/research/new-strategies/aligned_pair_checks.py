"""Audit one predeclared 10-minute pair from public wire, host, and quote receipts."""
from decimal import Decimal
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path

from aligned_books_checks import approx, intersection, ntp_interval

BASE = Path(__file__).resolve().parent
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
MS = 1000


def provider_bounds(pair, anchor, epoch, before):
    start, end = pair["begin"], pair["finish"]
    wall = F(start[0],10**9), F(end[0],10**9)
    assert start[0] <= end[0] and start[1] <= end[1]
    assert {r["server"] for r in pair["samples"]} == {"time.google.com","time.windows.com"}
    for sample in pair["samples"]:
        # Local float timestamps were sampled inside the enclosing nanosecond readings.
        assert wall[0] <= F.from_float(sample["sent"]) <= F.from_float(sample["received"]) <= wall[1]
    low, high = intersection([ntp_interval(sample) for sample in pair["samples"]])
    delta = max(abs(epoch-point-offset/MS) for point in wall for offset in (low,high))
    margin = 1 + delta * F(1,2)/(1-F(5,10000))
    bounds = low-margin, high+margin
    for z in (start,end):
        assert abs((z[0]-anchor[0])-(z[1]-anchor[1])) <= 10_000_000
    if before:
        assert wall[1] + bounds[1]/MS < epoch
    else:
        assert wall[0] + bounds[0]/MS > epoch
    return bounds


def options(books,epoch,minimum,maximum):
    # Convert the *true UTC* cut to an interval on the host clock.
    earliest, latest = epoch*MS-maximum, epoch*MS-minimum
    previous = [b for b in books if b["received_ms"]+1 < earliest]
    if not previous:return []
    prior = previous[-1]["observation_seq"]
    return [b for b in books if b["observation_seq"] >= prior and b["received_ms"] <= latest]


def violations(rows,epoch,offset):
    problems=set()
    if not rows:problems.add("no_certain_prior_book")
    for q in rows:
        if q["exchange_us"] > q["publish_us"]:problems.add("exchange_update_after_publication")
        if F(q["publish_us"],MS) > q["received_ms"]+offset[0]:problems.add("publication_after_earliest_receipt")
        if not 0 <= epoch*10**6-q["exchange_us"] <= 3_000_000:problems.add("exchange_age_outside_0_to_3s")
        if not 0 < Decimal(q["bid"]) < Decimal(q["ask"]) or min(Decimal(q["bid_contracts"]),Decimal(q["ask_contracts"])) < 3:
            problems.add("depth_or_spread")
    return problems


def check():
    # A clock known only within [1,2] ms must retain both candidates in a shared host bucket.
    test_rows=[dict(received_ms=r,observation_seq=i) for i,r in enumerate((993,995,998,998,1000))]
    assert [r["observation_seq"] for r in options(test_rows,1,1,2)]==[1,2,3]
    assert options(test_rows[2:],1,1,2)==[]
    pack = (BASE/"aligned_pair_evidence.json.gz").read_bytes()
    evidence = json.loads(gzip.decompress(pack))
    result = json.loads((BASE/"aligned_pair_results.json").read_bytes())
    run = evidence["run"]
    src = (BASE/"aligned_pair_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(src).hexdigest() == run["protocol"] == result["protocol"]
    assert sha256(pack).hexdigest() == result["evidence_sha256"]
    assert run["returncode"] == 0 and evidence["recorder"]["terminal"] == "duration_reached"
    assert sha256((BASE/"passive_microtape.mjs").read_bytes()).hexdigest() == run["recorder_sha256"] == evidence["recorder"]["program_sha256"]
    assert evidence["recorder"]["source"] == "wss://socket-ind-pub.testnet.deltaex.org"
    assert run["registered"][0] < (run["slot"]-35)*10**9
    phase_ranges = {}
    rows = evidence["books_and_controls"]
    assert all(a["observation_seq"]<b["observation_seq"] and a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    for phase,utc in (("entry",run["slot"]+30),("exit",run["slot"]+630)):
        r = run["phases"][phase]
        assert utc == r["utc"]
        pre = provider_bounds(r["before"],run["start"],utc,True)
        post = provider_bounds(r["after"],run["start"],utc,False)
        assert all(approx(a,b) for a,b in zip(pre, result["calibrations"][phase]["pre"]["range_ms"]))
        assert all(approx(a,b) for a,b in zip(post, result["calibrations"][phase]["after_check"]["range_ms"]))
        phase_ranges[phase]=pre
        for k,interval in (("causal",pre),("uncorrected",(0,0)),("retrospective",intersection([pre,post]))):
            actual=result["phases"][phase][k]
            controls=[x for x in rows if x["kind"]=="control" and x["received_ms"]<=utc*MS-interval[0]]
            assert sum(x["event"]=="connection_open" for x in controls)==1
            assert any(x["event"]=="subscribed" and x["received_ms"]+1<utc*MS-interval[1] and
                       any(ch["name"]=="ob_l1" and set(ch["symbols"])==set(COINS) for ch in x["channels"]) for x in controls)
            breaks=[q for q in controls if q["event"] in ("connection_end","subscription_error","book_gap","book_stale") or
                    q["event"]=="invalid_market_message" and q.get("channel")=="ob_l1"]
            outcomes={}
            for s in COINS:
                books=[x for x in rows if x["kind"]=="book" and x["symbol"]==s]
                feasible=options(books,utc,*interval)
                reasons=violations(feasible,utc,interval)
                confirmed_or_possible=[q for q in books if q["received_ms"]<=utc*MS-interval[0]]
                if any(l["exchange_us"]>h["exchange_us"] or l["publish_us"]>h["publish_us"]
                       for l,h in zip(confirmed_or_possible,confirmed_or_possible[1:])):
                    reasons.add("book_sequence_regressed")
                if breaks:reasons.add("subscription_or_stream_interruption")
                match=actual["symbols"][s]
                assert [b["observation_seq"] for b in feasible]==match["sequences"] and set(match["reasons"])==reasons
                for price in ("bid","ask"):
                    options_=sorted({Decimal(b[price]) for b in feasible})
                    assert [Decimal(v) for v in match[price+"_values"]]==options_
                    assert [Decimal(v) for v in match[price]]==[min(options_),max(options_)]
                outcomes[s]=reasons
            assert actual["usable"]==all(not rs for rs in outcomes.values())
            if k=="causal":
                print(phase, "pre UTC-host ms", [round(float(n),4) for n in pre], "failed", {s:sorted(v) for s,v in outcomes.items() if v})
    # The source was captured before the earliest compatible UTC entry; it explicitly failed one required symbol.
    decision=run["decision"]
    assert sha256(decision["payload"].encode()).hexdigest()==decision["sha256"]
    v=json.loads(decision["payload"])
    assert v["status"]=="incomplete_response" and set(v["errors"])=={"MARK:BTCUSD"}
    required=set(COINS)|{"MARK:"+s for s in COINS}
    assert set(v["receipts"])==required-{"MARK:BTCUSD"}
    assert F.from_float(v["finished"])<F(decision["observed"][0],10**9)<run["slot"]+30-phase_ranges["entry"][1]/MS
    for mode,p in result["outcomes"].items():
        assert not (result["phases"]["entry"][mode]["usable"] and result["phases"]["exit"][mode]["usable"])
        assert all(p[key] is None for key in ("all_16_retrospective","always_long","candidate","reverse","best_hindsight_bound","original_direction"))
    assert result["orders"]==0 and result["account_pnl"] is None
    print("All symbol books, uncertain sequences, price extrema and fail reasons match for the three arms and two phases.")


if __name__=="__main__":
    check()
