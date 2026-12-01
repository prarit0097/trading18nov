import builtins
import csv
import gzip
import hashlib
import io
import json
from bisect import bisect_right
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

BASE = Path(__file__).resolve().parent
SOURCE_DIGEST = "d11c115ad0f3f73b210c2882bdd87c694d5f98456b924753a68ec1bd2903f8a1"
KUCOIN = "https://api-futures.kucoin.com"
HOST = "https://historical-data.kucoin.com"
EXEC_DATE = "2025-03-01"
A = "XBTUSDM"
B = "XBTMH25"
EPOCH = 1_740_787_200_000
POLL = 60_000
END = EPOCH + 86_400_000
START = 1_740_866_280_000
SOURCES = {"publisher": "https://www.fmz.com/strategy/207009",
           "june_old_notice": "https://www.kucoin.com/announcement/en-the-bitcoin-delivery-contract-xbtmm20-has-been-released-on-kumex",
           "september_notice": "https://www.kucoin.com/announcement/en-adjustment-of-kumex-bitcoin-quarterly-contract-settlement-time-effective-september-2020",
           "coinm_documentation": "https://www.kucoin.com/support/48142946141507",
           "public_archive": f"{HOST}/index.html?prefix=data/futures/daily/trades/",
           "market_quote_coverage": "https://docs.tardis.dev/historical-data-details/kucoin-futures",
           "public_instrument_endpoint": "https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-symbol"}


def hashes(file):
    raw = (BASE / file).read_bytes()
    return raw, hashlib.sha256(raw).hexdigest()


def date(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat().replace("+00:00", "Z")


def jsonfile(name):
    return json.loads((BASE / name).read_bytes(), parse_float=D)


def archived_rows(symbol, day, mode="trades"):
    file = f"{symbol}-{mode}-{day}.zip"
    raw, digest = hashes(file)
    known, name = (BASE / (file + ".CHECKSUM")).read_text(encoding="ascii").split()
    assert name == file and hashlib.md5(raw).hexdigest() == known
    with ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None and z.namelist() == [file.replace(".zip", ".csv")]
        rows = list(csv.DictReader(z.read(z.namelist()[0]).decode("utf-8-sig").splitlines()))
    return rows, {"archive_url": f"{HOST}/data/futures/daily/{mode}/{symbol}/{file}",
                  "rows": len(rows), "sha256": digest, "published_md5": known}


class Tape:
    def __init__(self, symbol, day):
        rows, receipt = archived_rows(symbol, day)
        self.data = [(int(x["trade_time"]), D(x["price"]), x["side"], int(x["size"])) for x in rows]
        self.elapsed = [x[0] for x in self.data]
        assert self.elapsed == sorted(self.elapsed)
        assert len({x["trade_id"] for x in rows}) == len(self.data)
        assert all(x[2] in ("buy","sell") and x[1] > 0 and x[3] > 0 for x in self.data)
        self.receipt = receipt | {"first_trade_utc": date(self.elapsed[0]), "last_trade_utc": date(self.elapsed[-1]),
                                  "taker_sides": dict(Counter(x[2] for x in self.data)),
                                  "lots": sum(x[3] for x in self.data)}

    def last(self, poll):
        idx = bisect_right(self.elapsed, poll) - 1
        return self.data[idx] if idx >= 0 else None

    def through(self, at, side, limit):
        for event, price, aggressor, qty in self.data[bisect_right(self.elapsed, at):]:
            if (side == "buy" and aggressor == "sell" and price < limit
                    or side == "sell" and aggressor == "buy" and price > limit):
                return {"trade_utc": date(event), "delay_ms": event - at,
                        "opposite_taker_side": aggressor, "trade_price": price, "lots": qty}
        return None


def quote_around(symbol, want):
    name = f"20250301-{symbol}-quotes.csv.gz"
    raw, digest = hashes(name)
    holder = io.BytesIO(raw)
    last = None
    whens = sorted(want)
    quotes = {}
    i, prev = 0, 0
    with gzip.open(holder, "rt", encoding="ascii") as stream:
        for rec in csv.DictReader(stream):
            assert rec["exchange"] == "kucoin-futures" and rec["symbol"] == symbol
            recv, stamp = int(rec["local_timestamp"]), int(rec["timestamp"])
            assert recv >= prev and stamp <= recv
            while i < len(whens) and whens[i] < recv:
                quotes[whens[i]] = last
                i += 1
            if i == len(whens):
                break
            prev = recv
            last = {"recv_us": recv, "event_us": stamp,
                    **{k: D(rec[k]) for k in ("ask_amount", "ask_price","bid_price","bid_amount")}}
    assert i == len(whens) and all(q is not None for q in quotes.values())
    return quotes, {"url": f"https://datasets.tardis.dev/v1/kucoin-futures/quotes/2025/03/01/{symbol}.csv.gz",
                    "sha256": digest}


def listing(name):
    data, digest = hashes(name)
    xml = ET.fromstring(data)
    return {"sha256": digest, "prefix": xml.find("./{*}Prefix").text,
            "truncated": xml.find("./{*}IsTruncated").text,
            "first_key": next((x.text for x in xml.findall("./{*}Contents/{*}Key")), None),
            "subdirectories": len(xml.findall("./{*}CommonPrefixes"))}


def original_contracts():
    markets = {}
    for sym in ("XBTMM20","XBTMU20","XBTUSDM"):
        st = jsonfile(f"contract-{sym}.json")["data"]
        no_minutes = jsonfile(f"may-{sym}-1.json")
        eight_hour = jsonfile(f"may-{sym}-480.json")
        assert st["symbol"] == sym and st["isInverse"] and st["settleCurrency"] == "XBT"
        assert st["multiplier"] == -1 and st["lotSize"] == 1
        assert no_minutes["code"] == "200000" and not no_minutes["data"] and len(eight_hour["data"]) == 10
        metadata = {k: st[k] for k in ("firstOpenDate","settleDate","multiplier","settleCurrency","tickSize","lotSize")}
        notice = None
        if sym != "XBTUSDM":
            full_trade_listing = listing(f"archive-trades-{sym}.xml")
            depth = listing(f"book50-{sym}.xml")
            terminal = jsonfile(f"terminal-{sym}-480.json")["data"]
            assert full_trade_listing["first_key"] is None and depth["first_key"] is None
            assert terminal[-1][5] > 0
            notice = {"trade_directory": full_trade_listing, "depth_directory": depth,
                      "last_8h_candle_start_utc": date(terminal[-1][0]), "last_8h_candle": terminal[-1]}
        markets[sym] = {"contract_url": f"{KUCOIN}/api/v1/contracts/{sym}", "contract_fields": metadata,
                        "may_2020_query": {"from_ms": 1589241600000, "to_ms": 1589500800000,
                                           "1m_rows": 0, "8h_rows": len(eight_hour["data"]),
                                           "8h_first": eight_hour["data"][0]},
                        "terminal_witness": notice}
    june, september = markets["XBTMM20"], markets["XBTMU20"]
    assert date(june["contract_fields"]["settleDate"]) == "2020-06-26T12:00:00Z"
    assert june["terminal_witness"]["last_8h_candle_start_utc"] == "2020-06-26T08:00:00Z"
    assert june["terminal_witness"]["last_8h_candle"][5] == 48788
    assert date(september["contract_fields"]["settleDate"]) == "2020-09-25T08:00:00Z"
    return markets


def old_tape_controls():
    pa, qb = Tape("BTCUSDM","2023-01-01"), Tape("XBTMH23","2023-01-01")
    open_t, close_t = 1672531560000, 1672538460000
    assert pa.last(open_t)[1] - qb.last(open_t)[1] == 11
    assert pa.last(close_t)[1] - qb.last(close_t)[1] == 94
    open_a, open_b = pa.last(open_t)[1]+1, qb.last(open_t)[1]-1
    close_a, close_b = pa.last(close_t)[1]+1, qb.last(close_t)[1]-1
    assert [r["delay_ms"] for r in (pa.through(open_t,"buy",open_a),qb.through(open_t,"sell",open_b))] == [158970,110535]
    terminal = Tape("XBTMH23","2023-03-31")
    official_api = jsonfile("terminal-XBTMH23-1440.json")["data"][-1]
    d = [r[1] for r in terminal.data]
    assert [d[0],max(d),min(d),d[-1],terminal.receipt["lots"]] == official_api[1:6]
    wrong = jsonfile("contract-XBTMH23.json")["data"]
    assert wrong["settleDate"] < wrong["firstOpenDate"] < terminal.data[-1][0]
    return {
        "market": "XBTUSDM / XBTMH23",
        "quote_availability": "No first-party historical depth listing or Tardis 2023 KuCoin futures coverage. These are only signed price-through witnesses.",
        "jan_2023_receipts": [pa.receipt,qb.receipt],
        "open_signal": {"poll_utc": date(open_t), "spread": 11, "any_threshold_USD_below": 15,
                        "A_buy_lmt": open_a,"B_sell_lmt":open_b,
                        "first_A_opposite_price_through":pa.through(open_t,"buy",open_a),
                        "first_B_opposite_price_through":qb.through(open_t,"sell",open_b)},
        "conditional_close_signal": {"poll_utc":date(close_t),"spread":94, "A_sell_lmt":close_a,"B_buy_lmt":close_b,
                        "first_A_opposite_price_through":pa.through(close_t,"sell",close_a),
                        "first_B_opposite_price_through":qb.through(close_t,"buy",close_b)},
        "quarterly_terminal": {"classic_metadata_settlement_utc_inconsistent": date(wrong["settleDate"]),
                               "classic_metadata_launch_utc":date(wrong["firstOpenDate"]),
                               "last_archive_daily_ohlc_volume_reconciled":terminal.receipt},
    }


class EndOfReplay(BaseException):
    pass


class InsufficientEvidence(BaseException):
    pass


class LocalExchange:
    def __init__(self, tapes, books, wait, threshold):
        self.tapes, self.books, self.wait = tapes, books, wait
        self.clock, self.count, self.events = START, 0, []
        self.position = {A: 0, B: 0}
        self.threshold = threshold

    def get_ticker(self, symbol):
        t,p,side,lot = self.tapes[symbol].last(self.clock)
        return {"price": str(p)}

    def get_position_details(self, symbol):
        return {"currentQty": self.position[symbol], "realLeverage": 1}

    def create_limit_order(self, symbol, side, leverage, size, price):
        assert len(self.events) < 2 and self.clock == START
        assert self.position[symbol] == 0 and leverage == 1 and size == 1 and side in ("buy","sell")
        idx = len(self.events)
        now = self.clock * 1000 + self.wait + idx * 25_000
        quote = self.books[symbol][now]
        target = D(str(price))
        assert quote["recv_us"] <= now and now - quote["recv_us"] <= 5_000_000
        isbuy = side == "buy"
        exe = quote["ask_price" if isbuy else "bid_price"]
        capacity = quote["ask_amount" if isbuy else "bid_amount"]
        if (target < exe if isbuy else target > exe) or capacity < 1:
            raise InsufficientEvidence
        self.position[symbol] += size if isbuy else -size
        underlying_fee = D("0.0006") / exe
        self.events.append({"market": symbol, "order_side": side, "lots": size, "limit": target,
                            "quote_receive_utc_us": quote["recv_us"], "quote_event_utc_us": quote["event_us"],
                            "modeled_order_arrival_us":now,"modeled_fill_price": exe, "displayed_lots":capacity,
                            "modeled_taker_fee_XBT": underlying_fee})
        return {"orderId": "offline-only"}

    def sleep(self, seconds):
        assert seconds == 60
        self.count += 1
        self.clock += seconds * 1000
        if self.clock >= END:
            raise EndOfReplay

    def evaluate(self, code):
        configs = {"symbol_a": A, "symbol_b": B, "size": 1, "leverage": 1,
                   "spread_mean": 35, "num_param": self.threshold, "is_sandbox": False,
                   "api_key": "", "api_secret": "", "api_passphrase": ""}
        allowed = {"json": json, "time": SimpleNamespace(sleep=self.sleep)}
        allowed["kumex.client"] = SimpleNamespace(Trade=lambda *x,**y: self, Market=lambda *x,**y: self)
        builtins_offline = {**vars(builtins), "__import__": lambda name, *x, **y: allowed[name],
                            "print": lambda *x: None, "open": lambda path, mode: io.StringIO(json.dumps(configs))}
        env = {"__name__": "__main__", "__builtins__": builtins_offline}
        try:
            exec(code, env)
        except EndOfReplay:
            reason = "Reached historical tape horizon"
        except InsufficientEvidence:
            reason = "No immediate displayed-capacity match"
        return {"initial_paired_arrival_ms":self.wait//1000, "threshold_sample":self.threshold, "stop":reason,
                "polls":self.count,"open_inventory":self.position,"modeled_market_fills":self.events,
                "total_opening_fee_XBT":sum(x["modeled_taker_fee_XBT"] for x in self.events)}


def modern_source_witness(driver):
    pa,qb = Tape("BTCUSDM",EXEC_DATE),Tape(B,EXEC_DATE)
    tapes = {A:pa,B:qb}
    first_joint_minute = max(x.elapsed[0] for x in tapes.values()) // POLL * POLL + POLL
    assert first_joint_minute == START
    max_spread = max(pa.last(t)[1]-qb.last(t)[1] for t in range(START,END,POLL))
    assert len(qb.data) == 2 and max_spread == D("-352.1")
    schedules = (100_000,0,250_000)
    all_books = {}
    quote_proof = []
    for i,s in enumerate((A,B)):
        all_books[s], receipt = quote_around(s, [START*1000+w+i*25_000 for w in schedules])
        quote_proof.append(receipt)
    snapshots = [LocalExchange(tapes, all_books, w, threshold).evaluate(driver)
                 for w,threshold in [(100_000,0),(100_000,14.999),(0,0),(250_000,0)]]
    assert all(r["polls"]==122 and len(r["modeled_market_fills"])==2 and r["open_inventory"]=={A:1,B:-1}
               for r in snapshots)
    assert pa.last(START)[1]-qb.last(START)[1] == D("-433.5")
    funding, fund_proof = archived_rows("BTCUSDM",EXEC_DATE,"fundingRates")
    assert all(int(x["time"]) < START for x in funding)
    return {
        "first_joint_minute_utc": date(START),"last_sampled_minute_utc":date(END-POLL),
        "perpetual":pa.receipt, "quarterly":qb.receipt, "quote_receipts":quote_proof,
        "at_first_pair": {A:{"last_trade_utc":date(pa.last(START)[0]),"price":pa.last(START)[1]},
                          B:{"last_trade_utc":date(qb.last(START)[0]),"price":qb.last(START)[1]},
                          "spread":D("-433.5")},
        "maximum_spread_ever_after_open": max_spread,
        "sample_normalization": "One lot per inverse contract and 1x leverage as an explicitly normalized offline branch. Author's illustrative center=35 USD. Entry spread is below 20, so the sample opening signal is invariant over [0,15); unchanged source verified at 0 and 14.999. No inference that this is the deployed 2020 configuration.",
        "model_execution": "Once per 60 s from the first minute with same-day prints for both. Original source uses actual sequential REST last and account reads with unknown durations. Read data is modeled as available at that minute; each immediate fill uses latest displayed book on declared 0, 100 or 250 ms arrival, plus 25 ms sequential offset for the second leg.",
        "cost": "Opening taker fee model 0.06% of 1 USD inverse lots at modeled fill prices. All three archived perpetual funding observations for this day precede the modeled opening. There is no modeled closing fee or realized return.",
        "funding_receipt": fund_proof | {"rows":funding},
        "cases": snapshots,
    }


def main():
    raw, digest = hashes("5767.md")
    assert digest == SOURCE_DIGEST
    python = raw.decode().replace("\r\n","\n").split("\x60\x60\x60 python\n",1)[1].split("\n\x60\x60\x60",1)[0]+"\n"
    out={
        "strategy_id":5767,"publisher_id":207009,"source_md_sha256":digest,
        "source_python_sha256":hashlib.sha256(python.encode()).hexdigest(),
        "coverage":[[5767,"Pending · documented KuMEX pairs and two-sided opening witness",
                     "Historical 2020 minute tape, book, settings and operator fills absent. A normalized 2025 exact venue pair opens both legs with displayed support, and source never exits within the observed window. The 2023 signed price-through test does not establish fills."]],
        "results": [],"sources":SOURCES,"contemporaneous_contracts":original_contracts(),
        "june_clock_disagreement": "Contemporary announcement schedules 2020-06-26 04:00 UTC. Current contract metadata says 12:00 UTC. KuCoin's nonempty 08:00 UTC aggregate is inconsistent with a 04:00 last-trade cutoff. Exact settlement price remains absent.",
        "signed_2023_non_fill_controls":old_tape_controls(),
        "modeled_2025_partial_lifecycle":modern_source_witness(compile(python,"pinned_5767","exec")),
        "limitations": ["Original exact contract and mean/threshold, leverage, lot size and initial private account are unverified.",
                        "Every possible author-example threshold in [0,15) is a modeled family, not a recovered private default.",
                        "The short spread close emits two negative lot sizes in the previously verified pinned-source control. The other path is modeled without using a repaired order lifecycle.",
                        "No requests to an account or order API were made. Full lifecycle P&L and drawdown are absent."],
    }
    target=BASE/"fmz-native-round94-5767-kumex-pair.json"
    target.write_text(json.dumps(out,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print("Exact KuMEX 2020 contracts, historical clock conflict, 2023 signed tape and 2025 source replay verified.")
    for r in out["modeled_2025_partial_lifecycle"]["cases"]:
        print(r["initial_paired_arrival_ms"],r["threshold_sample"],r["polls"],[(f["market"],f["modeled_fill_price"]) for f in r["modeled_market_fills"]],r["total_opening_fee_XBT"])


if __name__ == "__main__":
    main()
