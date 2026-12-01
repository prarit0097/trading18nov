from datetime import datetime, timezone
from decimal import Decimal
from gzip import open as gzip_open
from hashlib import file_digest, sha256
from pathlib import Path
import csv
import json

root=Path(__file__).resolve().parent
read=lambda p: json.loads((root/p).read_bytes())
hashfile=lambda p: sha256((root/p).read_bytes()).hexdigest()
case=read("native-25.json")
fast=read("native-1.json")
slow=[read("native-100.json"),read("native-250.json")]
assert (root/"native-25.json").read_bytes()==(root/"native-repeat-25.json").read_bytes()
assert hashfile("hedge.inc")==hashfile("../hedge.inc")
assert case["settled"] and fast["settled"] and not case["had_passive_or_unsupported"] and not fast["had_passive_or_unsupported"]
assert all(a["had_passive_or_unsupported"] and len(a["cancels"]) for a in slow)
assert len(case["orders"])==len(case["fills"])==4 and not case["cancels"]
assert case["open_units"]==[0,0] and not case["aborted"]
assert [a["title"] for a in case["source_flags"]]==["S","CS"]
def d(x):
    return Decimal(str(x))
quote_sources={
    "this_week":(root.parent.parent/"642"/"BTC-USD-190802-books.gz","BTC-USD-190802"),
    "quarter":(root.parent/"quarter-books.gz","BTC-USD-190927"),
}
source_url="https://datasets.tardis.dev/v1/okex-futures/book_snapshot_5/2019/08/01"
matches=[]
for contract,(archive,symbol) in quote_sources.items():
    relevant=[f for f in case["fills"] if f["contract"]==contract]
    keys={(f["book_exchange_us"],f["book_receive_us"]):f for f in relevant}
    cutoff=max(f["arrival_us"] for f in relevant)+1_000_000
    with gzip_open(archive,"rt",newline="") as handle:
        selected=[None for _ in relevant]
        last=[None for _ in relevant]
        for raw in csv.DictReader(handle):
            venue,receive=int(raw["timestamp"]),int(raw["local_timestamp"])
            if receive>cutoff:
                break
            assert raw["symbol"]==symbol and raw["exchange"]=="okex-futures"
            for i,f in enumerate(relevant):
                if venue<=f["arrival_us"] and (last[i] is None or (venue,receive)>=last[i]):
                    last[i]=(venue,receive)
                if (venue,receive)==(f["book_exchange_us"],f["book_receive_us"]):
                    selected[i]=raw
        assert all(selected)
    with archive.open("rb") as handle:
        archive_sha256=file_digest(handle,"sha256").hexdigest()
    for i,(fill,row) in enumerate(zip(relevant,selected)):
        ord=next(o for o in case["orders"] if o["id"]==fill["id"])
        assert last[i]==(fill["book_exchange_us"],fill["book_receive_us"])
        assert 0 <= fill["arrival_us"]-fill["book_exchange_us"] <= 250_000
        assert fill["arrival_us"]-ord["submitted_us"]==25_000 and ord["ack_us"]-fill["arrival_us"]==25_000
        assert ord["size"]==fill["size"]==2 and ord["remaining"]==0 and fill["book_level"]==0
        side="asks" if ord["side"]=="buy" else "bids"
        quoted_price=d(row[f"{side}[0].price"])
        available=d(row[f"{side}[0].amount"])
        assert available >= d(fill["size"]) and available==d(fill["observed_liquidity"])
        assert quoted_price==d(fill["price"])
        assert quoted_price<=d(ord["price"]) if side=="asks" else quoted_price>=d(ord["price"])
        matches.append({"order_id":ord["id"],"snapshot":row,"side":side,"symbol":symbol,
                        "archive_sha256":archive_sha256,"archive_url":f"{source_url}/{symbol}.csv.gz"})
fill_amounts={f["direction"]:d(f["price"]) for f in case["fills"]}
fast_prices={f["direction"]:d(f["price"]) for f in fast["fills"]}
assert fill_amounts==fast_prices
face=Decimal(200)
gross=face*(1/fill_amounts["closesell"]-1/fill_amounts["sell"]+1/fill_amounts["buy"]-1/fill_amounts["closebuy"])
fees=sum(face/price for price in fill_amounts.values())*Decimal(".0005")
net=gross-fees
assert abs(d(case["gross_btc"])-gross)<Decimal("1e-15")
assert abs(d(case["fees_btc"])-fees)<Decimal("1e-15")
assert abs(d(case["net_btc"])-net)<Decimal("1e-15")
assert gross>0>net
closed_dd=-net
start,end=[datetime.fromtimestamp(case["fills"][i]["arrival_us"]/1e6,timezone.utc).isoformat() for i in (0,-1)]
previous=read("../fmz-native-round65-217-okex-cpp-calendar.json")
coverage=[[217,"Tested - original C++ BTC calendar hedge on dated OKEX depth",
           "The archived 2019-08-01 weekly and quarterly contract books support one complete BTC hedge under the 25 ms depth-crossing model. "
           "The unchanged C++ source produced all four orders. Both sides closed at observed executable sizes, with gross profit and a small net loss after fees. "
           "The exact Aug 20 FMZ screenshot run is an author reference and ETH remains outside the authors' shown test scope."]]
result={
    "id":217,"group":"Authored FMZ OKEX BTC calendar hedge / primary",
    "period":"2019-08-01 02:27:52–02:42:53 UTC",
    "market":"OKEX BTC-USD-190802 weekly + BTC-USD-190927 quarterly inverse futures",
    "quote_currency":"BTC","exit":"Native C++ cover short; both legs closed",
    "interval":"30 s spread bars, 25 ms private latency",
    "archive_interval":"L2 snapshots",
    "trades":1,"unsettled":0,"gross_wins":1,"fee_wins":0,"net_wins":0,
    "gross":float(gross),"fees":float(fees),"after_fees":float(net),"net":float(net),"execution":0,"funding":0,
    "gross_dd":0,"fee_dd":float(closed_dd),"net_dd":float(closed_dd),"net_dd_pct":float(closed_dd/Decimal(".1")),
    "realized_gross":float(gross),"realized_after_fees":float(net),"realized_net":float(net),
}
metrics={"completedTrades":1,"winRate":0,"grossPnl":float(gross),"netPnl":float(net),"maxDrawdown":float(closed_dd)}
semantics={
    "scope":"One closed first-tradable BTC spread cycle, observed data as inputs to a hypothetical exchange execution. The Aug 20 exact author run remains separate.",
    "inputs":"First six hours of UTC 2019-08-01. Recovered original backtest configuration and USD100 inverse face value. Signal updates use historical local receipt order, top quote in both 500 ms venue-age bounds, and documented FMZ closed-bar TA thresholds.",
    "execution":"Two source-ordered synchronous private requests modeled at 25 ms each way. For each hypothetical server arrival, fill only at observable marketable snapshot levels at or before that venue timestamp. Venue clocks model execution, collector clocks gate strategy decisions. Book freshness cap is 250 ms. All scored fills used top displayed depth with sufficient units.",
    "funds":"Separate offline 0.1 BTC initial equity, conservative full coin collateral at 1x, no external cashflows. Each fill uses price-level inverse settlement and source 0.05% taker fee. The contract day has no crossover of delivery settlement or funding.",
    "status":"FMZ documents GetOrders as current contract only and GetPosition as all dated expiries. Remaining orders have no assumed passive fills. Primary and 1 ms runs had no such orders. 100 ms and 250 ms sensitivities had cancellations and are excluded from scored metrics.",
    "drawdown":"Workbook fields measure closed BTC equity using the single scored cohort. Observed marked drawdown applies adverse contemporaneous top-of-book exit prices during the trade, with already paid fees. No costs are charged for closing before a close is executed.",
    "qualification":"A single closed BTC sample with net loss does not establish strategy profitability, win probability or ETH behavior.",
}
detailed={
    "coverage":coverage,"results":[result],"metrics":metrics,"scope":semantics,"source":previous["source"],
    "original_intent_checkpoint":{"path":"fmz-native-round65-217-okex-cpp-calendar.json","sha256":hashfile("../fmz-native-round65-217-okex-cpp-calendar.json")},
    "time":{"open":start,"settled":end},
    "primary_execution":case,"matching_exchange_depth_rows":matches,
    "mark_drawdown_btc_observed":case["marked_dd_btc_observed"],
    "verification":{"primary_and_repeat_sha256":hashfile("native-25.json"),"alternate_1_ms_same_four_fill_prices":True,
                    "pnls_recomputed_decimal_from_raw_exchange_depth":True,"offline_replay_source_sha256":hashfile("replay_fills.cpp"),
                    "unchanged_fmz_hedge_include_sha256":hashfile("hedge.inc"),"archived_market_receipt":read("frames5.json")},
    "latency_sensitivity":{"one_ms":fast,"unscored_due_to_cancellations":slow},
    "source_docs":{
        "get_orders_and_position":"https://www.fmz.com/bbs-topic/5447",
        "okx_inverse_math":"https://www.okx.com/help/futures-pnl-calculation-rules",
        "expiry_futures_capture":"https://docs.tardis.dev/historical-data-details/okex-futures",
        "fmz_publisher_guide":"https://www.fmz.com/digest-topic/4211",
    },
}
names=["fmz-native-round65-217-okex-cpp-settled.json","fmz-native-round65-217-okex-cpp-settled-workbook.json"]
(root/names[0]).write_text(json.dumps(detailed,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
comp={"coverage":coverage,"results":[result],"source_report":{"path":names[0],"sha256":hashfile(names[0])}}
(root/names[1]).write_text(json.dumps(comp,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
assert read(names[0])["results"]==read(names[1])["results"]
for name in names:
    print(name,hashfile(name))
print({"gross":float(gross),"fees":float(fees),"net":float(net),"closedDd":float(closed_dd),"markedDd":case["marked_dd_btc_observed"]})
