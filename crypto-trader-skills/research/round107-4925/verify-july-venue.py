"""Check July modeled limits against observed Binance market metadata and issuer trades."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, UTC
from decimal import Decimal as D
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

SYMBOLS = ("BTCUSDT", "ETHUSDT")
JULY = int(datetime(2022, 7, 1, tzinfo=UTC).timestamp()) * 1000
REQUIRED = {"PRICE_FILTER", "LOT_SIZE", "MIN_NOTIONAL"}

def read_markets(root, witness, require_order_types=False):
    if "decoded_file" in witness:
        body = (root / witness["decoded_file"]).read_bytes()
        assert sha256(body).hexdigest() == witness["decoded_sha256"]
        markets = {}
        for symbol, loc in witness["verified_complete_objects"].items():
            tail = body[loc["decoded_start_byte"]:].decode("utf-8", errors="replace")
            record, width = json.JSONDecoder().raw_decode(tail)
            assert sha256(tail[:width].encode()).hexdigest() == loc["decoded_object_sha256"]
            assert record == loc["record"]
            markets[symbol] = record
    else:
        raw = (root / witness["file"]).read_bytes()
        assert sha256(raw).hexdigest() == witness["sha256"]
        body = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        markets = {m["symbol"]: m for m in json.loads(body)["symbols"] if m["symbol"] in SYMBOLS}
    assert set(markets) == set(SYMBOLS)
    for symbol, instrument in markets.items():
        assert instrument["status"] == "TRADING"
        if require_order_types:
            assert "LIMIT" in instrument["orderTypes"] and instrument["isSpotTradingAllowed"]
        assert {"status": instrument["status"], "filters": instrument["filters"]} == witness["markets"][symbol]
    return markets

def aggregate_market(root, receipts, symbol, events):
    times = sorted({event["seek_us"] // 1000 for event in events})
    sums = {stamp: [D(0),D(0),0,None,None] for stamp in times}
    prior_id, prior_stamp = None, None
    for item in receipts:
        if item["symbol"] != symbol:
            continue
        name = item["file"]
        path = root / name
        assert sha256(path.read_bytes()).hexdigest() == item["sha256"]
        with ZipFile(path) as z:
            members = z.namelist()
            assert members == [name.replace(".zip",".csv")]
            with z.open(members[0]) as rows:
                for row in csv.reader(io.TextIOWrapper(rows, encoding="ascii", newline="")):
                    if row[0] in ("agg_trade_id", "aggregate_trade_id"):
                        continue
                    index, time = int(row[0]), int(row[5])
                    if prior_id is not None:
                        assert index > prior_id and time >= prior_stamp
                    prior_id, prior_stamp = index, time
                    if time < times[0] - 300_000 or time > times[-1]:
                        continue
                    price, amount = D(row[1]), D(row[2])
                    if price == 0 and amount == 0:
                        assert (row[3],row[4]) == ("-1","-1")
                        continue
                    assert price > 0 and amount > 0 and int(row[3]) <= int(row[4])
                    for stamp in times:
                        if stamp-300_000 <= time <= stamp:
                            current = sums[stamp]
                            current[3] = price if current[3] is None else min(price,current[3])
                            current[4] = price if current[4] is None else max(price,current[4])
                            if time < stamp:
                                current[0] += price * amount
                                current[1] += amount
                                current[2] += 1
    return sums

def validate_limits(event, filters, observation):
    price, units = D(event["limit"]), D(event["amount"])
    px, lot, min_notional = (filters[x] for x in ("PRICE_FILTER", "LOT_SIZE", "MIN_NOTIONAL"))
    assert D(px["minPrice"]) <= price <= D(px["maxPrice"]) and price % D(px["tickSize"]) == 0
    assert D(lot["minQty"]) <= units <= D(lot["maxQty"]) and units % D(lot["stepSize"]) == 0
    assert price * units >= D(min_notional["minNotional"])
    gross, amount, count, low, high = observation
    assert amount > 0 and count and 0 < low <= gross/amount <= high
    conditions = {}
    for name in ("PERCENT_PRICE", "PERCENT_PRICE_BY_SIDE"):
        if name not in filters:
            continue
        rule = filters[name]
        assert rule["avgPriceMins"] == 5
        mult = "multiplier" if name == "PERCENT_PRICE" else ("bidMultiplier" if event["side"]=="BUY" else "askMultiplier")
        minimum, maximum = D(rule[mult+"Down"]),D(rule[mult+"Up"])
        # Exact accept/reject is stable for any weighted average in the witnessed trade range.
        assert high*minimum <= price <= low*maximum
        conditions[name] = {"down_multiplier":str(minimum),"up_multiplier":str(maximum),
                            "valid_for_every_price_in_witnessed_window":True}
    assert conditions
    return {"market":event["asset"]+"USDT","side":event["side"],"limit":str(price),
            "amount":str(units),"arrival_modeled_us":event["seek_us"],
            "aggregate_trades":count,"vwap_excluding_equal_time_usdt":str(gross/amount),
            "price_min_including_equal_time_usdt":str(low),
            "price_max_including_equal_time_usdt":str(high),"price_filters":conditions}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch",type=Path)
    args=parser.parse_args()
    root=args.scratch
    receipt_path=root/"july-exact-prefix-witnesses.json"
    dated=[item for item in json.loads(receipt_path.read_bytes()) if item.get("markets")]
    assert {item["timestamp_utc"] for item in dated} == {"20220701234111", "20220701234045"}
    assert dated[0]["markets"] == dated[1]["markets"]
    assert all(JULY <= int(item["utc_exchange_header"]) < JULY + 86_400_000 for item in dated)
    future=[item for item in json.loads((root/"historical-filter-witnesses.json").read_bytes())
            if item.get("timestamp_utc")=="20220814005254"]
    assert len(future)==1
    witnesses=dated + future
    market_sets=[read_markets(root,witness,require_order_types=True) for witness in witnesses]
    orders=json.loads((root/"2022-07-01/replay.json").read_bytes())["exact_source_replay"]["original_order_calls"]
    assert len(orders)==18 and all(e["state"]=="modeled_immediate_displayed_fill" for e in orders)
    receipts=json.loads((root/"july-trade-receipts.json").read_bytes())
    assert [r["date_utc"] for r in receipts]==["2022-06-30","2022-07-01"]*2
    observations={}
    for symbol in SYMBOLS:
        relevant=[order for order in orders if order["asset"]+"USDT"==symbol]
        moments=aggregate_market(root,receipts,symbol,relevant)
        for e in relevant:
            observations[symbol,e["seek_us"]] = moments[e["seek_us"]//1000]
    checks={}
    for witness, markets in zip(witnesses,market_sets,strict=True):
        tests=[]
        for event in orders:
            symbol=event["asset"]+"USDT"
            filt={f["filterType"]:f for f in markets[symbol]["filters"]}
            assert REQUIRED <= filt.keys()
            tests.append(validate_limits(event,filt,observations[symbol,event["seek_us"]]))
        checks[witness["timestamp_utc"]]=tests
    result={"same_utc_day_market_metadata_present":bool(dated),
            "same_utc_day_capture_timestamps_utc":[w["timestamp_utc"] for w in dated],
            "metadata_receipts":[{k:v for k,v in w.items() if k not in {"markets", "verified_complete_objects"}} for w in witnesses],
            "issuer_trade_receipts":receipts,"checks":checks,
            "scope":"Observed date-specific static and percentage bounds evaluated against public spot aggregate trade prices in each modeled 5-minute window. No original account or matching-engine acknowledgment is implied."}
    target=root/"july-venue-audit.json"
    target.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(len(orders),result["same_utc_day_capture_timestamps_utc"],list(checks),sha256(target.read_bytes()).hexdigest())

if __name__=="__main__":
    main()
