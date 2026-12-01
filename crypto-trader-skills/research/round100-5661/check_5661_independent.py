"""Independently verify the #5661 2023/2024 first-second market census and write its report."""

import argparse
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

WIDTH = 300_000_000
SECOND = 1_000_000
DAY = 86_400 * SECOND


def utc(ts):
    return datetime.fromtimestamp(ts/SECOND, UTC).isoformat()


def census(path, date, archive_2023):
    if archive_2023:
        frame = pd.read_csv(path, dtype={"price": "str"})
        frame["event"] = frame["trade_time"] * 1000
        frame["receipt"] = frame["event"]
    else:
        frame = pd.read_csv(path, dtype={"price": "str"}).rename(columns={"timestamp": "event", "local_timestamp": "receipt"})
        assert set(frame.symbol) == {"XBTUSDTM"} and set(frame.exchange) == {"kucoin-futures"}
    day = int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp()) * SECOND
    frame = frame[(frame.event >= day) & (frame.event < day + DAY)].copy()
    frame["bucket"] = (frame.event // WIDTH) * WIDTH
    frame["price"] = frame.price.map(D)
    groups = frame.groupby("bucket").agg(high=("price", "max"), low=("price", "min"), arrived=("receipt", "max")).sort_index()

    out = []
    eligible = frame[(frame.event <= frame.receipt) & (frame.receipt < frame.bucket + SECOND)]
    for row in eligible.itertuples():
        prior = groups.loc[(groups.index >= row.bucket - 35 * WIDTH) & (groups.index < row.bucket)].tail(30)
        if len(prior) < 30 or prior.arrived.max() > row.receipt:
            continue
        high, low = max(prior.high), min(prior.low)
        out.append((int(row.bucket), int(row.receipt), int(row.price), high, low, (high-low)/(high+low)))
    return len(frame), out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old",type=Path,required=True)
    parser.add_argument("--folder",type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    results=json.loads((args.folder/"long-exit-gates.json").read_bytes())
    verified={}
    for date,data in results.items():
        archive_2023=date=="2023-01-01"
        root=args.old if archive_2023 else args.folder
        path=root/data["trade_input"]["filename"]
        assert sha256(path.read_bytes()).hexdigest()==data["trade_input"]["sha256"]
        length, candidate=census(path,date,archive_2023)
        assert length==data["trade_count"]
        assert len(candidate)==data["qualifying_origin_and_receipt_prefixes"]
        assert len(set(row[0] for row in candidate))==data["unique_boundary_seconds"]
        buy=[row for row in candidate if row[2]>row[3]]
        assert len(buy)==data["buy_prefixes"]
        assert len(set(row[0] for row in buy))==data["unique_buy_seconds"]
        row=max(candidate,key=lambda x:x[2]-x[3])
        entry={
            "market_events":length,"opening_second_receipt_events_or_origin_proxy":len(candidate),
            "opening_seconds":len(set(row[0] for row in candidate)),
            "candidate_buy_seconds":len(set(row[0] for row in buy)),
            "closest_source_price_minus_upper_usdt":row[2]-row[3],"closest_seconds_utc":utc(row[0]),
        }
        if archive_2023:
            assert len({r[0] for r in buy})==1
            original=min(buy,key=lambda row:row[1])
            post=[q for q in candidate if q[0]>original[0]]
            smallest_lower_gap=min(q[2]-q[4] for q in post)
            assert smallest_lower_gap>=0 and all(r["first_later_long_lower_break"] is None for r in data["cases"])
            earlier=[q for q in candidate if q[0]<original[0] and q[2]<q[3] and q[5]<=original[5]]
            assert len(earlier)==data["cases"][0]["prior_sell_prefixes_necessarily_admitted_by_same_valve"]
            entry.update(prior_sell_eligible_seconds=len({q[0] for q in earlier}),closest_later_price_minus_lower_usdt=smallest_lower_gap)
        else:
            assert not buy
            quote = args.folder/data["quote_input"]["filename"]
            assert sha256(quote.read_bytes()).hexdigest()==data["quote_input"]["sha256"]
        verified[date]=entry

    metadata=args.folder/"tardis-kucoin-futures.json"
    venue=json.loads(metadata.read_bytes())
    linear=next(row for row in venue["availableSymbols"] if row["id"]=="XBTUSDTM")
    assert linear["availableSince"]=="2024-01-25T00:00:00.000Z"
    original=results["2023-01-01"]["cases"][0]
    assert original["open"]["source_price"]==16571
    assert original["later_trade_strictly_through_entry"]["lots"]==369
    report={
        "coverage":[[5661,"Pending · KuCoin long exit and first quote archive bounded",
            "The January 2023 signed tape has one possible opening-second long timestamp. No later eligible candle is below its lower range band. The first freely covered February 2024 quote date has no source-qualified opening-second long at all. Both scans use the unmodified high/low gate and a symbolic valve. The original KuMEX response, config and fills remain unavailable."]],
        "results":[],
        "pinned_source_document_sha256":"e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559",
        "pinned_source_python_sha256":"d08a1886a3f7ef568d1e8a1ad575cb9bfcf8079e0846139602102fb1b484cb06",
        "preregistration_sha256":sha256((args.folder/"preregistration.md").read_bytes()).hexdigest(),
        "providers":{"kucoin_2023":"https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/trades/BTCUSDTM/",
            "tardis_coverage":{"url":"https://api.tardis.dev/v1/exchanges/kucoin-futures",
                "retrieved_body_sha256":sha256(metadata.read_bytes()).hexdigest(),"linear_symbol":linear},
            "publisher":"https://www.fmz.com/strategy/207155",
            "udf_contract":"https://www.tradingview.com/charting-library-docs/latest/connecting_data/UDF/"},
        "independent_census":verified,"initial_possible_long":{
            "decision_boundary_utc":utc(original["open"]["stamp_us"]),
            "first_trade_through_utc":utc(original["later_trade_strictly_through_entry"]["event_us"]),
            "representative_case":original},
        "market_evidence":results,
        "limits":[
            "The historical 2023 trade CSV records venue event time only. The earliest-event clock is an optimistic availability proxy, rather than a reconstructed client receipt. February 2024 checks source prints and completed bucket history against actual archived collector receipt timestamps.",
            "The test retains first-second snapshots under a permissive hypothetical UDF opening-time model. The documented UDF exclusive upper bound would not pass the source check; no authenticated original response or equivalent server convention is inferred.",
            "All date samples are separately scoped. A prior flat one-lot state is a diagnostic, not the original author's portfolio history. In the January sample the threshold that permits the sole potential long also permits prior sell intents, and the trade-through cannot prove this strategy held a resting order.",
            "An independent closed long would require a later admitted below-low candle. The source first makes a positive-size sell but resets its order flag and can make another sell at the same price if valve exceeds the exit range. A single exit requires valve <= exit range and no outstanding orders. No tested date presents both sides.",
            "No accepted order, realized P&L, fees, funding or closed drawdown can be attributed. The Tardis quote archive is bound to the fixed model latency and has no admissible long candidate against which to validate capacity."
        ],
    }
    p=args.folder/"fmz-native-round103-5661-kumex-long-exit-boundary.json"
    p.write_text(json.dumps(report,indent=2,sort_keys=True,default=str,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
    print(sha256(p.read_bytes()).hexdigest())
    print(verified)


if __name__=="__main__":
    main()

