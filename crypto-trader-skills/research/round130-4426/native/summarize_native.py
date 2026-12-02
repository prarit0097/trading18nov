from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json

folder = Path(__file__).resolve().parent
sample_folder = folder.parent.parent / "round129" / "basket4426" / "june-full"
assert sample_folder.is_dir()
date = "2020-06-01"
tapes = sorted(folder.glob("*.raw.gz"))
specs = {
    94: ("01:34:50", {"BTCUSDT": "buy", "ETHUSDT": "sell"}),
    1388: ("23:08:20", {"BTCUSDT": "sell", "ETHUSDT": "buy"}),
}

def hundred_ns(stamp):
    whole, fraction = stamp[:-1].split(".")
    return int(datetime.fromisoformat(whole + "+00:00").timestamp()) * 10_000_000 + int(fraction.ljust(7, "0"))

def formatted(ms):
    return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def digest(raw):
    return sha256(raw).hexdigest()

def view(row, fields=None):
    index, recv_text, recv, data = row
    selected_data = data if fields is None else {key:data[key] for key in fields}
    return {"line":index, "collector_utc":recv_text, "event_utc":formatted(data["E"]), "transaction_utc":formatted(data["T"]), "native":selected_data}

sample_clocks = {}
for symbol in ("BTC", "ETH"):
    sample = json.loads((sample_folder/f"{symbol}-sampled.json").read_bytes())
    sample_clocks[symbol+"USDT"] = {r["decision_us"]:r["quote"] for r in sample}

receipts = []
windows = []
for tape in tapes:
    wire = tape.read_bytes()
    raw = gzip.decompress(wire)
    header = json.loads(tape.with_name(tape.name.replace(".raw.gz",".http.json")).read_bytes())
    assert len(wire)==header["wire_bytes"] and len(raw)==header["raw_bytes"] and header["status"]==200
    offset = int(tape.name[:4])
    minute_start = int(datetime.fromisoformat(date+"T00:00:00+00:00").timestamp())*10_000_000 + offset*60*10_000_000
    minute_end = minute_start + (10 if "-10m" in tape.name else 1)*60*10_000_000
    lines_by_market = {}
    counts = Counter()
    largest_recv = minute_start
    snapshot_rows = []
    for number, line in enumerate(raw.splitlines(), 1):
        if not line:
            counts["disconnect"] += 1
            continue
        recv_bytes, payload = line.split(b" ",1)
        recv_text = recv_bytes.decode()
        recv = hundred_ns(recv_text)
        assert largest_recv <= recv < minute_end
        largest_recv = recv
        msg = json.loads(payload)
        market, channel = msg["stream"].split("@",1)
        assert market in ("btcusdt","ethusdt")
        counts[msg["stream"]] += 1
        data = msg["data"]
        row = (number, recv_text, recv, data)
        lines_by_market.setdefault(market.upper(),{}).setdefault(channel,[]).append(row)
        if channel == "depthSnapshot":
            entry = view(row,("lastUpdateId",))
            entry["market"] = market.upper()
            entry["generated"] = msg["generated"]
            entry["top_bid"] = data["bids"][0]
            entry["top_ask"] = data["asks"][0]
            entry["levels"] = {k:len(data[k]) for k in ("bids","asks")}
            snapshot_rows.append(entry)
    receipts.append({"name":tape.name, "url":header["url"],"content_encoding":header["response_headers"]["Content-Encoding"],
                     "compressed_bytes":len(wire),"compressed_sha256":digest(wire),"uncompressed_bytes":len(raw),
                     "uncompressed_sha256":digest(raw),"stream_counts":dict(sorted(counts.items())),"generated_snapshots":snapshot_rows})
    if offset not in specs or "bookTicker" not in tape.name:
        continue
    clock_text, directions = specs[offset]
    decision = int(datetime.fromisoformat(f"{date}T{clock_text}+00:00").timestamp())*1000
    routes = (decision + 40, decision + 80)
    for symbol,direction in directions.items():
        market = lines_by_market[symbol]
        normalized_quote = sample_clocks[symbol][decision*1000]
        limit = Decimal(normalized_quote["ask_price" if direction=="buy" else "bid_price"])
        approved = lambda prices: (prices<=limit if direction=="buy" else prices>=limit)
        strictly_through = lambda prices: (prices<limit if direction=="buy" else prices>limit)
        side_price = "a" if direction=="buy" else "b"
        side_quantity = "A" if direction=="buy" else "B"
        bbo = market["bookTicker"]
        depth = market["depth@0ms"]
        trades = market["trade"]
        def visible(now, collection):
            return max((r for r in bbo if r[3]["T"]<=now and (not collection or r[2] <= now*10_000)), key=lambda r:r[3]["u"])
        def bbo_info(row):
            return {**view(row),"order_marketability_at_limit":approved(Decimal(row[3][side_price])),
                    "displayed_eligible_qty":row[3][side_quantity] if approved(Decimal(row[3][side_price])) else "0"}
        def trade_candidates(minimum, maximum, collection):
            return (r for r in trades if minimum<= r[3]["T"]<maximum and
                    (not collection or minimum*10_000<=r[2]<maximum*10_000))
        def trade_info(items):
            rows=list(items)
            signed=[r for r in rows if r[3]["m"]==(direction=="buy") and approved(Decimal(r[3]["p"]))]
            strict=[r for r in signed if strictly_through(Decimal(r[3]["p"]))]
            exact=[r for r in signed if Decimal(r[3]["p"])==limit]
            return {"market_print_count":len(rows),"signed_executable_price_print_count":len(signed),"signed_strict_price_print_count":len(strict),
                    "first_signed_strict_price_print":view(strict[0]) if strict else None,
                    "first_signed_same_price_print":view(exact[0]) if exact else None}
        normalized_depth_update = next(r for r in depth if r[2]//10 == int(normalized_quote["local_timestamp"]) and r[3]["E"]*1000==int(normalized_quote["timestamp"]))
        continuing_depth = all(nxt[3]["pu"] == old[3]["u"] for old,nxt in zip(depth,depth[1:]))
        assert continuing_depth
        last_depth = next(r for r in reversed(depth) if r[2] <= decision*10_000)
        next_depth = next(r for r in depth if r[2] > decision*10_000)
        assert next_depth[3]["pu"]==last_depth[3]["u"]
        windows.append({"market":symbol, "direction":direction, "decision_utc":formatted(decision),
                        "intent_limit":str(limit), "round129_normalized_quote":normalized_quote,
                        "matching_normalized_quote_native_depth_delta":view(normalized_depth_update),
                        "last_native_depth_delta_at_decision_on_collector_clock":view(last_depth,("U","u","pu")),
                        "first_native_depth_delta_after_decision_on_collector_clock":view(next_depth,("U","u","pu")),
                        "native_depth_sequence_continuous_in_minute":continuing_depth,
                        "at_decision_bbo_collector_clock":bbo_info(visible(decision,True)),
                        "at_decision_bbo_exchange_transaction_clock":bbo_info(visible(decision,False)),
                        "at_illustrative_40ms_arrival_bbo_collector_clock":bbo_info(visible(routes[0],True)),
                        "at_illustrative_40ms_arrival_bbo_exchange_transaction_clock":bbo_info(visible(routes[0],False)),
                        "illustrative_40ms_to_80ms_trades_exchange_transaction_clock":trade_info(trade_candidates(*routes,False)),
                        "illustrative_40ms_to_80ms_trades_both_clocks":trade_info(trade_candidates(*routes,True)),
                        "five_second_witnesses_both_clocks":trade_info(trade_candidates(decision,decision+5000,True))})

result = {"source": "Tardis raw exchange feed for Binance USD-M BTCUSDT and ETHUSDT", "files":receipts, "decision_windows":windows,
          "method": "Local time is Tardis collector receipt at 100 ns resolution. Native exchange transaction T and event E are kept in milliseconds. BookTicker state is the highest sequence observed by the chosen clock. Native depth deltas are incremental, while depthSnapshot rows are Tardis-generated archived REST snapshots. Native trade only, with buyer-is-maker m=true identifying the sell aggressor. The 40/80 ms order/cancel clocks are illustrative from Round 119. The five-second window indexes tape witnesses only. No evidence identifies a strategy fill."}
summary = folder / "native-evidence.json"
summary.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(summary,digest(summary.read_bytes()))
for w in windows:
    print(w["market"],w["direction"],w["intent_limit"],w["matching_normalized_quote_native_depth_delta"]["line"],
          [w[k]["native"]["a" if w["direction"]=="buy" else "b"] for k in (
              "at_decision_bbo_collector_clock","at_decision_bbo_exchange_transaction_clock",
              "at_illustrative_40ms_arrival_bbo_collector_clock","at_illustrative_40ms_arrival_bbo_exchange_transaction_clock")],
          [tuple(w[s][key] for key in ("market_print_count","signed_executable_price_print_count","signed_strict_price_print_count"))
           for s in ("illustrative_40ms_to_80ms_trades_exchange_transaction_clock","illustrative_40ms_to_80ms_trades_both_clocks","five_second_witnesses_both_clocks")])
