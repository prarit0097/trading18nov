"""Continue the predeclared December model with verified first-order depth."""
import argparse
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

DATE = "2022-12-01"
ARGS = {"symbols":"BTC,ETH","percent":"0.4,0.4","init_fund":10000,"delta":0.0025}
SEED = {"BTC":4150,"ETH":3850,"USDT":2000}

def match_offsets(fills, symbols):
    open_lots, closed = {s:[] for s in symbols}, []
    for index, event in enumerate(fills):
        if event["state"] != "modeled_immediate_displayed_fill":
            continue
        symbol, side = event["asset"], event["side"]
        raw = D(event["amount"])
        amount = raw - D(event["fee"]) if side=="BUY" else raw
        px = D(event.get("execution_price", event["displayed_price"]))
        unit_fee= D(event["fee_usdt"])/amount
        ledger=open_lots[symbol]
        while amount and ledger and ledger[0]["side"] != side:
            prior=ledger[0]
            matched=min(amount,prior["remaining"])
            gross=matched*(px-prior["price"])*(1 if side=="SELL" else -1)
            fees=matched*(unit_fee+prior["unit_fee"])
            closed.append({"symbol":symbol,"opening_fill_index":prior["index"],"closing_fill_index":index,
                           "unit_quantity":str(matched),"gross_usdt":str(gross),"fee_usdt":str(fees),
                           "net_usdt":str(gross-fees),
                           "opening_increment_fully_offset":matched==prior["remaining"]})
            prior["remaining"]-=matched
            amount-=matched
            if prior["remaining"]==0: ledger.pop(0)
        if amount:
            ledger.append({"index":index,"side":side,"remaining":amount,"price":px,"unit_fee":unit_fee})
    return closed, open_lots

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prior",type=Path,required=True,help="Repository Round 93 GCC scripts")
    ap.add_argument("--source",type=Path,required=True,help="Directory with pinned 4925.md and metadata.json")
    ap.add_argument("--quote-dir",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--depth",type=Path,required=True)
    ap.add_argument("--protocol",type=Path,required=True)
    args=ap.parse_args()
    original=args.prior/"replay_gcc4925.py"
    archived=original.read_bytes()
    module_spec=importlib.util.spec_from_file_location("r93_config4925",original)
    module=importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name]=module
    source=archived.decode("utf-8")
    path_line='path = BASE / f"jan-{coin}USDT.csv.gz"'
    url_stub='https://datasets.tardis.dev/v1/binance/quotes/2022/01/01/'
    assert source.count(path_line)==source.count(url_stub)==1
    parser_source=source.replace(path_line,'path = BASE / coin.lower() / "binance-quotes.csv.gz"')
    parser_source=parser_source.replace(url_stub,'https://datasets.tardis.dev/v1/binance/quotes/2022/12/01/')
    depth_hash = sha256(args.depth.read_bytes()).hexdigest()
    assert depth_hash == "51394043e77ea7c20d9c01ba64a0f9fbc0fd7c79e34b28738fa507ab4cec9035"
    depth = json.loads(args.depth.read_text(encoding="utf-8"))
    levels = depth["walk"]
    depth_value = sum(D(level["price"]) * D(level["modeled_take"]) for level in levels)
    assert depth["same_bbo_and_receive_event_as_existing_quote"] is True
    assert depth["modeled_full_first_fill"] is True
    assert depth_value == D(depth["walk_notional_usdt"])
    assert sum(D(level["modeled_take"]) for level in levels) == D(depth["size"])
    assert all(D(level["price"]) >= D(depth["limit"]) for level in levels)
    assert all(D(level["modeled_take"]) <= D(level["available_base"]) for level in levels)
    assert all(level["level_update"]["receive_us"] < depth["order_arrival_us"] for level in levels)
    order_boundary = """        if not marketable or capacity < amount:
            entry["state"] = "unresolved_resting_or_deeper_fill"
            raise UnresolvedFill
        value = executable * amount
        fee = (amount if buying else value) * FEE"""
    updated_boundary = """        if len(self.events) == 1:
            d = FIRST_DEPTH
            assert (coin, side, at, limit, amount) == (
                "BTC", "SELL", d["order_arrival_us"], D(d["limit"]), D(d["size"]))
            assert str(snapshot.received) == d["quote_receipt"]["local_timestamp"]
            assert str(snapshot.event) == d["quote_receipt"]["timestamp"]
            assert executable == D(d["reconstructed_bbo"][0])
            assert capacity == D(d["reconstructed_bbo"][1])
            assert marketable and capacity < amount
            value = FIRST_DEPTH_VALUE
            entry.update(fill_evidence="reconstructed_bid_walk",
                         execution_price=str(value / amount), level_walk=d["walk"])
        elif not marketable or capacity < amount:
            entry["state"] = "unresolved_resting_or_deeper_fill"
            raise UnresolvedFill
        else:
            value = executable * amount
            entry["fill_evidence"] = "causal_top_of_book"
        fee_rate = FEE_BY_COIN[coin]
        fee = (amount if buying else value) * fee_rate"""
    fee_update = "fee_usdt=str(value * FEE))"
    assert parser_source.count(order_boundary) == parser_source.count(fee_update) == 1
    parser_source = parser_source.replace(order_boundary, updated_boundary)
    parser_source = parser_source.replace(fee_update, "fee_usdt=str(value * fee_rate))")
    module.FIRST_DEPTH = depth
    module.FIRST_DEPTH_VALUE = depth_value
    module.FEE_BY_COIN = {"BTC": D("0"), "ETH": D("0.001")}
    exec(compile(parser_source,str(original),"exec"),module.__dict__)
    # Only staged paths, deterministic session bounds and published settings change.
    module.BASE=args.quote_dir
    module.METADATA=args.source/"metadata.json"
    module.DAY=int(datetime.fromisoformat(DATE).replace(tzinfo=UTC).timestamp())*module.SECOND
    module.START=module.DAY+60*module.SECOND
    module.END=module.DAY+86_398*module.SECOND
    module.LATENCIES=(0,100_000)
    module.SYMBOLS=tuple(ARGS["symbols"].split(","))
    module.ARGUMENTS=dict(module.ARGUMENTS,**ARGS)
    source_path=args.source/"4925.md"
    assert module.sha(source_path)==module.SOURCE_DIGEST
    fence="\x60\x60\x60"
    code=source_path.read_text(encoding="utf-8").split(fence+" python",1)[1].split(fence,1)[0]
    metadata,rules,metadata_evidence=module.validate_metadata()
    archive={s:module.parse_archive(s) for s in module.SYMBOLS}
    tape={s:entry[0] for s,entry in archive.items()}
    run=module.OfflineHost(tape,metadata,rules,100_000,SEED).run(code)
    fills=run["original_order_calls"]
    matches,remaining=match_offsets(fills,module.SYMBOLS)
    result={
        "strategy_id":4925,"date_utc":DATE,"source_sha256":module.SOURCE_DIGEST,
        "prior_harness_sha256":sha256(archived).hexdigest(),
        "preregistration_sha256":module.sha(args.protocol),
        "first_depth_receipt_sha256":depth_hash,
        "modeled_fee_rates":module.FEE_BY_COIN,
        "published_argument_changes":ARGS,"initial_marked_wallet_usdt":SEED,
        "quote_receipts":{s:entry[1] for s,entry in archive.items()},"metadata":metadata_evidence,
        "exact_source_replay":run,"modeled_closed_incremental_matches":matches,
        "unmatched_incremental_inventory":remaining,"results":[],
        "funding":"The pinned source trades Binance spot only. This replay has no futures or funding leg.",
        "scope":[
            "The only complete untested staged 2022 month-start pair was fixed by receipt metadata. Pinned strategy and the prior 0.25 percentage point replay settings carry forward.",
            "The prior archived exchangeInfo filter witnesses carry forward. December exchangeInfo and the five-minute PERCENT_PRICE guard are unproved.",
            "The difference ledger starts from zero by coin and uses only opposite native modeled fills. BTC or ETH already held in the opening wallet has no modeled entry price from a strategy order.",
            "The model charges 0% on BTCUSDT in the regular-user zero-fee period and assumes 0.1% standard for ETHUSDT. Fees are charged in the asset received. Matched amounts use units after base-denominated buying fees. Unmatched inventory stays open.",
        ],
    }
    raw=(json.dumps(result,indent=2,sort_keys=True,default=str)+"\n").encode()
    args.output.write_bytes(raw)
    print(sha256(raw).hexdigest(),run["stop"],run["elapsed_polls"],len(fills),len(matches))
    print(json.dumps({"fills": fills, "matches": matches, "unmatched": remaining}, default=str))

if __name__=="__main__":
    main()
