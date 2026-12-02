from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import sys

capture, metadata, out = map(Path, sys.argv[1:4])
limit_ms = int(sys.argv[4]) if len(sys.argv) > 4 else None
plan = json.loads((capture / "plan.json").read_bytes())
start = plan["start_ms"]
end = min(plan["end_ms"], start + limit_ms) if limit_ms else plan["end_ms"]
schema = ["time", "asks", "bids", "close", "vol", "position", "trades"]
source_metadata = {"HTX": metadata / "htx-candles.body", "OKX": metadata / "okx.body"}


def integer_units(value, tick):
    result = Decimal(str(value)) / tick
    if result != result.to_integral_value() or result <= 0:
        raise ValueError(f"nonpositive or off-grid market event: {value} / {tick}")
    return int(result)


def dump(name, obj):
    target = out / name
    raw = (json.dumps(obj, separators=(",", ":")) + "\n").encode()
    target.write_bytes(raw)
    return {"file": name, "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


def convert(venue):
    detail = json.loads(source_metadata[venue].read_bytes())["detail"]
    assert detail["eid"] == venue and detail["symbol"] == "BTC_USDT"
    price = Decimal(str(detail["priceTick"]))
    amount = Decimal(str(detail["volumeTick"]))
    last = None
    start_snapshot = None
    previous_receive = None
    data = []
    excluded = {"initial_subscription_trade_messages":0}
    counts = {"books":0, "trade_messages":0, "trade_records":0}
    first_depth_ms = None
    adjustments = {"depth": {"rounded":0,"rounded_away":0}, "trade":{"rounded":0,"rounded_away":0}}
    dust = {"depth":Decimal(0),"trade":Decimal(0)}
    def quantity(value, kind):
        exact = Decimal(str(value))
        assert exact > 0
        units = int(exact / amount)
        residual = exact - units * amount
        if residual:
            adjustments[kind]["rounded"] += 1
            dust[kind] += residual
        if units == 0:
            adjustments[kind]["rounded_away"] += 1
        return units

    def levels(entries):
        normalized = []
        for p,q,*_ in entries:
            units = quantity(q,"depth")
            if units:
                normalized.append([integer_units(p,price),units])
            if len(normalized) == 3:
                break
        return normalized
    tape_path = capture / (venue.lower() + ".ndjson")
    for line in tape_path.read_bytes().splitlines(keepends=True):
        if not line.endswith(b"\n") and limit_ms:
            break
        record = json.loads(line, parse_float=Decimal)
        ts = record["receive_ms"]
        if ts >= end:
            break
        assert previous_receive is None or ts >= previous_receive
        previous_receive = ts
        event = record["data"]
        if record["kind"] == "depth":
            asks = levels(event["asks"])
            bids = levels(event["bids"])
            assert len(asks) == len(bids) == 3 and bids[0][0] <= asks[0][0]
            last = last or asks[0][0]
            if ts < start:
                start_snapshot = [start,asks,bids,last,0,0,[]]
                continue
            if first_depth_ms is None:
                first_depth_ms = ts
            data.append([ts,asks,bids,last,0,0,[]])
            counts["books"] += 1
        elif record["kind"] == "trade":
            if ts < start:
                excluded["initial_subscription_trade_messages"] += 1
                continue
            trades = event["data"] if venue == "HTX" else event
            converted = []
            for trade in trades:
                if venue == "HTX":
                    p,q,side = trade["price"],trade["amount"],trade["direction"]
                else:
                    p,q,side = trade["px"],trade["sz"],trade["side"]
                assert side in ("buy","sell")
                p,q = integer_units(p,price),quantity(q,"trade")
                if q:
                    converted.append([ts, int(side == "sell"), p, q])
            if converted:
                last = converted[-1][2]
                data.append([ts,[],[],last,sum(item[3] for item in converted),0,converted])
                counts["trade_messages"] += 1
                counts["trade_records"] += len(converted)
        else:
            raise ValueError(record["kind"])
    assert data and start_snapshot and all(a[0] <= b[0] for a,b in zip(data,data[1:]))
    data.insert(0,start_snapshot)
    archive = dump(venue.lower()+"-engine-feed.json",{"detail":detail,"schema":schema,"data":data})
    return {**archive,"counts":counts,"quantity_adjustments":adjustments,"quantity_rounddown_btc":{k:str(v) for k,v in dust.items()},"excluded":excluded,"first_depth_receive_ms":first_depth_ms,
            "metadata_source_sha256": sha256(source_metadata[venue].read_bytes()).hexdigest(),
            "initialization":"Last pre-start book observed by the collector, carried to the start time."}


if not limit_ms:
    receipt = json.loads((capture / "receipt.json").read_bytes())
    assert receipt["plan"] == plan
    for row in receipt["receipts"]:
        data = capture / (row["venue"].lower() + ".ndjson")
        assert sha256(data.read_bytes()).hexdigest() == row["sha256"]
out.mkdir(parents=True,exist_ok=True)
converted = {venue:convert(venue) for venue in source_metadata}
manifest = {"start_ms":start,"end_exclusive_ms":end,"markets":converted,
            "time_basis":"Packets become available to the simulated engine at the collector receive timestamp.",
            "market_transformation":"Three levels, exact price ticks, quantities rounded down only when the feed has more precision than FMZ venue metadata, receipt milliseconds, and public trade sides.",
            "source_code_transformation":False}
dump("engine-feed-manifest.json",manifest)
print(json.dumps(manifest,indent=2))
