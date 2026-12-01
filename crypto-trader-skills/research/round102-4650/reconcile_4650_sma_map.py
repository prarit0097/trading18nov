"""Reject same-day closes whose recorded executions precede the entry trigger."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import file_digest,sha256
import json
from pathlib import Path

import pandas as pd

ARCHIVE_SHA="2d0f06dafc3594a470b782d812c18b9ecfa8d90b7ea7cf1b1056dc509884e465"


def check_archive(path,limit,exit_price):
    with path.open("rb") as stream:
        assert file_digest(stream,"sha256").hexdigest()==ARCHIVE_SHA
    frame=pd.read_csv(path)
    assert set(("agg_trade_id","price","quantity","transact_time","is_buyer_maker"))<=set(frame.columns)
    assert frame.transact_time.is_monotonic_increasing
    crosses=frame[frame.price<=float(limit)]
    first=crosses.iloc[0]
    later=frame[frame.transact_time>=first.transact_time]
    assert not later[later.price==float(exit_price)].shape[0]
    assert D(str(later.price.max())) < exit_price
    return {"archive_sha256":ARCHIVE_SHA,"trade_rows":len(frame),"first_trade_at_or_below_limit":{
        "id":int(first.agg_trade_id),"price":str(first.price),"quantity_btc":str(first.quantity),
        "utc":datetime.fromtimestamp(int(first.transact_time)/1000,UTC).isoformat(),
        "seller_aggressor":bool(first.is_buyer_maker)},"highest_price_after_limit_touched":str(later.price.max()),
        "reported_exit_price_usdt":str(exit_price)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars",type=Path,required=True)
    parser.add_argument("--tape",type=Path,required=True)
    parser.add_argument("--folder",type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    folder=args.folder
    raw=json.loads((folder/"sma-map-replay.json").read_bytes(),parse_float=D)
    market=json.loads(args.bars.read_bytes(),parse_float=D)["bars"]
    assert sha256(args.bars.read_bytes()).hexdigest()==raw["barsSha256"]
    trades=raw["engine"]["closedTrades"]
    runs=raw["engine"]["observed"]
    assert len(trades)==21
    assert all(row["dir"]==1 and row["qty"]>0 and row["entryBar"]==row["exitBar"] for row in trades)
    assert all(row["exitPrice"]==market[row["exitBar"]]["open"] for row in trades)
    assert sum(row["entryPrice"]<row["exitPrice"] for row in trades)==18
    changes=[call for call in runs if call["name"]=="execute"]
    assert len(changes)==42
    for row,buy,sell in zip(trades,changes[::2],changes[1::2],strict=True):
        assert buy["bar"]==sell["bar"]==row["entryBar"]
        assert buy["before"]==0 and buy["after"]==sell["before"]>0 and sell["after"]==0
        assert buy["args"][0]["id"]=="Long" and buy["args"][0]["otype"]=="limit"
        assert sell["args"][0]["id"]=="Take" and sell["args"][0]["otype"]=="market" and sell["args"][0]["qty"]==0
        assert sell["args"][1]==row["exitPrice"]
    canceled=[call for call in runs if call["name"]=="cancel" and call["bar"]==38]
    assert {call["args"][0] for call in canceled}=={"Take","Stop"}
    assert all({"Take","Stop"}<={o["id"] for o in call["pending"] if o["otype"]=="market"} for call in canceled)
    signed=check_archive(args.tape,trades[0]["entryPrice"],trades[0]["exitPrice"])
    report={
        "coverage":[[4650,"Pending · SMA-only compatibility reveals noncausal literal-zero exits",
          "The one-call sma namespace mapping reproduces all 309 eligible daily limits in both Piner backends. All 21 reported long closures use a queued zero-quantity market Take before an authored protective price is available. Eighteen are time-reversed at the session opening price. Verified signed BTC prints disprove the first claimed exit price after the entry limit becomes market-eligible. No modeled fills qualify."]],
        "results":[],
        "compatibility_receipt":raw,"signed_tape_counterexample":signed,
        "reconciliation":{"emulator_exit_count":len(trades),"entries_below_same_session_open_exit":18,
          "same_open_closures_before_protective_price":3,"admitted_closed_lifecycles":0},
        "sources":{"pine_sma_namespace":"https://www.tradingview.com/pine-script-docs/v5/migration-guides/to-pine-version-5/",
            "runtime":"https://github.com/heyphat/piner",
            "archive_url":"https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-02-09.zip",
            "publisher":"https://www.fmz.com/strategy/431665"},
        "reproduction_files_sha256":{f:sha256((folder/f).read_bytes()).hexdigest() for f in
            ("preregistration.md","run_4650_sma_map.mjs","reconcile_4650_sma_map.py")},
        "limits":[
           "Only an in-memory SMA namespace spelling changed. The original Pine source, version, ordering and zero quantities remain pinned. No broker matching changes were applied, and the defective closed-trade output was excluded.",
           "While flat, the original submits stop and target expressions from an undefined position average and then calls strategy.cancel on both. The compatibility broker converts these requests to zero-quantity market entries; its cancellation method leaves market entries queued.",
           "The replay engine uses the entire candle's low to fill the long limit and then processes the queued market order against the opening price of the same candle. The signed event archive places the first market trade at or through the long limit hours after that opening. It never revisits the claimed exit price thereafter.",
           "A historical score still requires an order-ID-linked native FMZ closing receipt with an executed positive reduction. No native quantity, fees or trade outcome are inferred from this invalid compatibility run."
        ]
    }
    out=folder/"fmz-native-round105-4650-sma-map-causal-boundary.json"
    out.write_text(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=False,default=str)+"\n",encoding="utf8",newline="\n")
    print(sha256(out.read_bytes()).hexdigest())
    print(signed)


if __name__=="__main__":
    main()

