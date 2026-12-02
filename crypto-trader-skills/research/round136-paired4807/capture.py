import asyncio
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

from websockets.asyncio.client import connect

MILLISECOND = 1_000_000
MINUTE_MS = 60_000
WINDOW_MS = 16 * MINUTE_MS
BYTE_CAP = 12 * 1024 * 1024
HTX_DEPTH = "market.btcusdt.depth.step0"
HTX_TRADES = "market.btcusdt.trade.detail"
OKX_DEPTH = {"channel": "books5", "instId": "BTC-USDT"}
OKX_TRADES = {"channel": "trades", "instId": "BTC-USDT"}
START = (time.time_ns() // MILLISECOND // MINUTE_MS + 1) * MINUTE_MS
END = START + WINDOW_MS
OUTPUT = Path(sys.argv[1])


def classify(venue, obj):
    if venue == "HTX":
        channel = obj.get("ch")
        tick = obj.get("tick")
        if not tick:
            return None
        if channel == HTX_DEPTH:
            return "depth", {"ts": obj["ts"], "event_ms": tick["ts"],
                             "bids": tick["bids"][:5], "asks": tick["asks"][:5]}
        if channel == HTX_TRADES:
            return "trade", {"ts": obj["ts"], "data": tick["data"]}
    if venue == "OKX" and "data" in obj:
        channel = obj.get("arg")
        if channel == OKX_DEPTH:
            return "depth", obj["data"][0]
        if channel == OKX_TRADES:
            return "trade", obj["data"]
    return None


async def collect(venue, endpoint, subscriptions):
    path = OUTPUT / (venue.lower() + ".ndjson")
    counters = {"pre_depth": 0, "pre_trade": 0, "depth": 0, "trade": 0}
    digest = hashlib.sha256()
    errors = []
    size = 0
    first_depth = None
    last_depth = None
    max_depth_gap_ms = 0
    start_event = None
    end_event = None
    reconnects = 0
    with path.open("xb") as tape:
        while time.time_ns() // MILLISECOND < END:
            try:
                async with connect(endpoint, open_timeout=6, close_timeout=2) as ws:
                    for subscription in subscriptions:
                        await ws.send(json.dumps(subscription))
                    while (remaining := END - time.time_ns() // MILLISECOND) > 0:
                        try:
                            raw = await asyncio.wait_for(ws.recv(), min(remaining / 1000, 22))
                        except TimeoutError:
                            if remaining > 22_000 and venue == "OKX":
                                await ws.send("ping")
                                raw = await asyncio.wait_for(ws.recv(), 5)
                            elif remaining > 22_000:
                                raise
                            else:
                                break
                        arrival = time.time_ns() // MILLISECOND
                        monotonic = time.monotonic_ns()
                        if arrival >= END:
                            break
                        if raw == "pong":
                            continue
                        obj = json.loads(gzip.decompress(raw) if isinstance(raw,bytes) else raw)
                        if "ping" in obj:
                            await ws.send(json.dumps({"pong": obj["ping"]}))
                            continue
                        if obj.get("event") == "error" or obj.get("status") in ("error","err"):
                            raise ValueError("subscription error " + str(obj.get("code",obj.get("err-code"))))
                        item = classify(venue, obj)
                        if not item:
                            continue
                        kind, data = item
                        event_ms = int(data.get("event_ms",data.get("ts"))) if kind == "depth" else None
                        if event_ms is not None and event_ms > arrival + 5000:
                            raise ValueError("issuer book timestamp more than 5 seconds ahead")
                        key = kind if arrival >= START else ("pre_" + kind)
                        if key == "depth":
                            first_depth = first_depth if first_depth is not None else arrival
                            start_event = start_event if start_event is not None else event_ms
                            if last_depth is not None:
                                max_depth_gap_ms = max(max_depth_gap_ms,arrival-last_depth)
                            last_depth = arrival
                            end_event = event_ms
                        record = {"receive_ms":arrival,"receive_monotonic_ns":monotonic,
                                  "kind":kind,"in_test_window":arrival>=START,"data":data}
                        line = (json.dumps(record,separators=(",",":"))+"\n").encode()
                        if size + len(line) > BYTE_CAP:
                            raise OverflowError("capture size cap reached")
                        tape.write(line)
                        digest.update(line)
                        size += len(line)
                        counters[key] += 1
                        if (sum(counters.values()) % 64) == 0:
                            tape.flush()
            except (OverflowError, ValueError) as ex:
                errors.append({"at_ms":time.time_ns() // MILLISECOND,"type":type(ex).__name__,"detail":str(ex)})
                break
            except Exception as ex:
                errors.append({"at_ms":time.time_ns() // MILLISECOND,"type":type(ex).__name__,
                               "http_status":getattr(getattr(ex,"response",None),"status_code",None)})
                reconnects += 1
                if reconnects >= 3:
                    break
                await asyncio.sleep(3)
    return {"venue":venue,"endpoint":endpoint,"subscriptions":subscriptions,"counts":counters,
            "errors":errors,"maximum_book_receive_gap_ms":max_depth_gap_ms,
            "first_book_receive_ms":first_depth,"last_book_receive_ms":last_depth,
            "first_book_event_ms":start_event,"last_book_event_ms":end_event,
            "archive_bytes":size,"sha256":digest.hexdigest()}


async def main():
    plan = {"start_ms":START,"end_ms":END,"window_ms":WINDOW_MS,
            "strategy_id":4807,"purpose":"Public quote and print input for the pinned strategy's separate HTX/OKX BTC/USDT successor-market test",
            "public_book_levels":5,"fills_in_capture":False,"byte_cap_per_tape":BYTE_CAP,
            "collector_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (OUTPUT / "plan.json").write_text(json.dumps(plan,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(plan),flush=True)
    receipts = await asyncio.gather(
        collect("HTX","wss://api.huobi.pro/ws",[{"sub":HTX_DEPTH,"id":"book"},{"sub":HTX_TRADES,"id":"prints"}]),
        collect("OKX","wss://ws.okx.com/ws/v5/public",[{"op":"subscribe","args":[OKX_DEPTH,OKX_TRADES]}]),
    )
    result = {"plan":plan,"receipts":receipts}
    (OUTPUT / "receipt.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result),flush=True)


asyncio.run(main())
