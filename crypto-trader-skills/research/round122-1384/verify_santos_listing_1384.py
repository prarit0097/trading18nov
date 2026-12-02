import argparse
import bisect
import collections
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import zipfile
from decimal import Decimal as D
from pathlib import Path

SOURCE_SHA = "b53c9680909c6640b0af00566160eec148e90d8a25b285b33d0b8ea506bbcf13"
OPEN = "2021-12-01T11:00:00Z"
ISSUER = "https://www.binance.com/en/support/announcement/detail/c3706e3164dd453d83db531b3e420efb"
MARKET = "SANTOSUSDT"
SECOND = 10_000_000
PHASE = 10_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def cut(text):
    assert text.startswith("2021-12-01T11:")
    date, clock = text.rstrip("Z").split("T")
    hr, minute, rest = clock.split(":")
    a, *b = rest.split(".")
    return (int(minute)*60 + int(a))*SECOND + (int(b[0].ljust(7, "0")) if b else 0)

def clock(ticks):
    seconds, fraction = divmod(ticks, SECOND)
    minute, sec = divmod(seconds, 60)
    return f"2021-12-01T11:{minute:02d}:{sec:02d}.{fraction:07d}Z"

def archived_market(path):
    raw = path.read_bytes()
    decoded = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
    market = next((m for m in json.loads(decoded)["symbols"] if m["symbol"] == MARKET), None)
    record = {"capture": path.stem, "url": f"https://web.archive.org/web/{path.stem}id_/https://api.binance.com/api/v3/exchangeInfo",
              "sha256": sha(raw), "market_present": market is not None}
    if market is not None:
        record["quote_order_qty_market_allowed"] = market["quoteOrderQtyMarketAllowed"]
        record["status"] = market["status"]
        record["market_order_type_exists"] = "MARKET" in market["orderTypes"]
        record["filters"] = [x for x in market["filters"] if x["filterType"] in ("PRICE_FILTER","LOT_SIZE","MARKET_LOT_SIZE","MIN_NOTIONAL")]
    return record

def read_native(root, receipts):
    trades, books, tickers = [], [], []
    count_by_minute = {}
    gap = []
    last = -1
    for minute in range(659, 664):
        name = f"santos-native-{minute}"
        raw = capture(root, receipts, name)
        count = collections.Counter()
        for line in raw.splitlines():
            if not line:
                count["blank"] += 1
                gap.append(minute)
                continue
            date, msg = line.split(b" ", 1)
            t = cut(date.decode())
            assert t >= last
            last = t
            data = json.loads(msg)["data"]
            assert data.get("s", data.get("symbol", MARKET)) == MARKET
            typ = data.get("e", "bookTicker" if all(k in data for k in "uAbB") else "unknown")
            count[typ] += 1
            if typ == "trade":
                trades.append((t, data))
            elif typ == "bookTicker":
                books.append((t, data))
            elif typ == "24hrTicker":
                tickers.append((t,data))
        count_by_minute[minute] = dict(count)
    return trades, books, tickers, count_by_minute, gap

def capture(root, receipts, name):
    row = receipts[name]
    raw = (root / (name + ".body")).read_bytes()
    assert row["status"] == 200 and row["bytes"] == len(raw)
    assert row["sha256"] == sha(raw)
    return raw

def joined_prints(raw, trades):
    native = {d["t"]: (r, d) for r, d in trades}
    assert last_ids(trades)
    seen = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z, z.open(z.namelist()[0]) as f:
        rows=csv.reader(io.TextIOWrapper(f, encoding="utf-8"))
        initial = next(rows)
        assert initial[0] == "0" and D(initial[1]) == D("2.5")
        for i, price, quantity, _, event, maker, _ in rows:
            idx = int(i)
            if idx > trades[-1][1]["t"]:
                break
            if idx in native:
                _, item = native[idx]
                assert (D(item["p"]), D(item["q"]), item["T"], item["m"]) == (D(price), D(quantity), int(event), maker.lower() == "true")
                seen.add(idx)
    assert seen == set(native)
    return {"issuer_first_trade_id": int(initial[0]), "issuer_first_time_utc": dt.datetime.fromtimestamp(int(initial[4])/1000,dt.timezone.utc).isoformat(),
            "issuer_first_px": initial[1], "issuer_first_base": initial[2], "issuer_rows_matched_native": len(seen),
            "last_matched_trade_id": trades[-1][1]["t"], "opening_trade_ids_before_first_native_capture": trades[0][1]["t"]}

def last_ids(trades):
    return all(a[1]["t"] + 1 == b[1]["t"] for a, b in zip(trades, trades[1:]))

def display(pair, side=None):
    receipt, data = pair
    row = {"receipt_utc": clock(receipt)}
    if side == "book":
        row.update({"id":data["u"], "ask":data["a"], "ask_size":data["A"], "bid":data["b"], "bid_size":data["B"]})
    else:
        row.update({"id":data["t"], "event_ms":data["T"], "price":data["p"], "base":data["q"],
                    "buy_order_id":data["b"], "sell_order_id":data["a"], "buyer_maker":data["m"]})
    return row

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("folder",type=Path)
    cli.add_argument("source",type=Path)
    cli.add_argument("archive_folder",type=Path)
    args=cli.parse_args()
    root=args.folder
    manifest = json.loads((root/"santos-market-receipts.json").read_bytes())
    receipts = {r["name"]:r for r in manifest}
    for name in ("santos-historical-info", "binance-spot-dec1-info"):
        assert json.loads(capture(root, receipts, name)) == []
    pinned=args.source.read_bytes()
    assert sha(pinned)==SOURCE_SHA
    src=re.search(r"``` python\n(.*?)\n```", pinned.decode("utf-8").replace("\r\n","\n"),re.S)[1]
    native,books,tickers,channels,gaps=read_native(root,receipts)
    raw=capture(root,receipts,"santos-trades")
    expected=capture(root,receipts,"santos-trades-checksum").decode().split()[0]
    assert sha(raw)==expected
    cross=joined_prints(raw,native)
    assert gaps == [660]
    assert not any("depthSnapshot" in c for c in channels.values())
    assert native[0][1]["t"] == 3768
    assert books[0][1]["u"] == 5878
    last_trade = D(native[0][1]["p"])
    assert last_trade == D("17.876")
    t0, t1 = books[0][0], books[0][0]+SECOND
    amounts = [int(D(200)/last_trade/(2**i)) for i in range(5)]
    cap_decimal = sum(D(200)/(last_trade*(2**i)) for i in range(5))
    sell=int(D(200)/last_trade/3)
    entry_books=[b for b in books if t0 <= b[0] <= t1]
    min_ask=min(entry_books,key=lambda x:D(x[1]["a"]))
    max_qty=D(sum(amounts))/D(min_ask[1]["a"])
    assert max_qty < sell and cap_decimal/D(min_ask[1]["a"]) < sell
    archives = [archived_market(args.archive_folder/f"{stamp}.body") for stamp in ("20211121030201","20220102134838")]
    assert not archives[0]["market_present"] and archives[1]["quote_order_qty_market_allowed"]
    assert D(next(x for x in archives[1]["filters"] if x["filterType"]=="MIN_NOTIONAL")["minNotional"])==10

    receive = [t for t,_ in native]
    requests = []
    class Exchange:
        def GetAccount(self):
            return {"Stocks": 0}
        def GetCurrency(self):
            return "SANTOS_USDT"
        def SetPrecision(self, price, quantity):
            requests.append({"kind":"precision","price_places":price,"quantity_places":quantity})
        def GetTicker(self):
            latest=bisect.bisect_right(receive, self.now)-1
            assert latest >= 0 and self.now < receive[-1]
            return {"Last": D(native[latest][1]["p"])}
        def Buy(self, _, quantity):
            requests.append({"kind":"buy", "simulated_request_utc":clock(self.now),"quote_budget_after_fmz_truncation":int(quantity)})
            self.now+=400_000
        def Sell(self, _, quantity):
            requests.append({"kind":"sell", "simulated_request_utc":clock(self.now),"base_request_after_fmz_truncation":int(quantity),
                             "gate_native_trade":display(native[bisect.bisect_right(receive,self.now)-1])})
        def sleep(self,millis):
            self.now+=millis*PHASE
    exchange=Exchange()
    exchange.now=t0
    ns={"exchange":exchange,"XX":D(200),"Log":lambda *args: None,"Sleep":exchange.sleep}
    exec(compile(src,"pinned published strategy","exec"),ns)
    ns["main"]()
    assert [x["quote_budget_after_fmz_truncation"] for x in requests if x["kind"]=="buy"]==amounts
    assert requests[-1]["base_request_after_fmz_truncation"]==sell

    groups=collections.defaultdict(list)
    for t,item in native:
        if not item["m"]:
            groups[item["b"]].append((t,item))
    multi=next(parts for parts in groups.values() if parts[0][0]>=t0 and parts[-1][0]<=t1 and len({item["p"] for _,item in parts})>=2)
    assert all(not item["m"] for _,item in multi)
    parts=[display(x) for x in multi]
    total_base=sum(D(x["base"]) for x in parts)
    spent=sum(D(x["base"])*D(x["price"]) for x in parts)
    output = {
        "strategy_id":1384,
        "results":[],
        "scope":"Alternate first-of-month Binance spot listing. The alternate quote and trade witness does not identify the DAR author's private execution.",
        "issuer_listing":{"url":ISSUER,"symbol":MARKET,"announced_utc":OPEN},
        "pinned_fmz_source":{"url":"https://www.fmz.com/strategy/324178","sha256":sha(pinned),"XX":200},
        "venue_rules":{"archive_snapshots":archives,"opening_symbol_exchange_info_confirmed":False,"opening_cdx_results":[receipts[x] for x in ("santos-historical-info","binance-spot-dec1-info")]},
        "native_capture":{"channels_by_minute":channels,"blank_markers_by_minute":gaps,
            "full_initial_l2_snapshot":False,"public_trade_join":cross,
            "first_trade":display(native[0]),"first_book":display(books[0],"book")},
        "source_execution_bound":{"model":"No prior base inventory. Last from native received trade. All five buy requests arrive within one second of the first available quoted state. At each observed touch a hypothetical market buy pays at least the ask. No fills or fee assumptions are assigned.",
            "receipt_interval_utc":[clock(t0),clock(t1)],"observed_books":len(entry_books),"minimum_observed_ask":display(min_ask,"book"),
            "submitted_quote_budgets_usdt":amounts,"total_budget_usdt":sum(amounts),"aggregate_spend_bound_without_fmz_truncation_usdt":str(cap_decimal),
            "base_inventory_upper_bound":str(max_qty),"upper_bound_even_without_fmz_truncation":str(cap_decimal/D(min_ask[1]["a"])),
            "source_base_sell_request":sell,
            "conclusion":"A fully executed source-sized sell is impossible under this bounded zero-inventory model. The conservative upper bound admits every quote amount and ignores fees and minimum order size."},
        "unchanged_source_simulation":{"test_clock":"Initial GetTicker at first native BBO receipt. Use cash/request conversions above and assumed 40 ms order response. Sell scan begins after the authored 15 seconds and uses the authored 30 ms retry interval. Return is observed after the mock Sell call.",
            "requests":requests,"settled_orders_assigned":0},
        "native_parent_witness":{"buy_order_id":parts[0]["buy_order_id"],"total_observed_base":str(total_base),"total_observed_quote":str(spent),
            "fills":parts,"boundary":"Public trade rows share matching-engine aggressor order ID. Order type, account, original requested quantity and stage closure remain unobserved. This parent is an example of venue-side grouping."},
        "capture_receipts":manifest,
        "qualification":"Issuer tape begins at the announced open. The public native recorder misses the first 3,768 trade IDs and contains no opening snapshot. The observed alternate scenario bounds an uncovered sell and cannot qualify a completed session or historical DAR fills."
    }
    print(json.dumps(output,indent=2))

if __name__=="__main__":
    main()
