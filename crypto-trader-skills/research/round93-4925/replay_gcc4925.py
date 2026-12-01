import builtins
import calendar
import csv
import gzip
import hashlib
import json
import time
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_DOWN
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
SYMBOLS = ("BTC", "ETH", "BCH", "LTC")
SOURCE_DIGEST = "57d89c3870303002ea4a70f4af9ca251aaf28e15f0b88bf953da9da7b17b93ad"
DAY = 1640995200000000
SECOND = 1_000_000
START = DAY + 60 * SECOND
END = DAY + 86_398 * SECOND
STEP = 2 * SECOND
FEE = D("0.001")
LATENCIES = (100_000, 0, 250_000)
METADATA = BASE / "metadata.json"
ARGUMENTS = dict(symbols=",".join(SYMBOLS), percent="0.2,0.2,0.2,0.2", delta=0.01,
                 slip=0.03, Interval=2, LogInterval=600, init_fund=-1)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def truncate(value, digits):
    return D(str(value)).quantize(D(1).scaleb(-digits), rounding=ROUND_DOWN)


@dataclass(frozen=True)
class Quote:
    received: int
    ask: D
    bid: D
    ask_qty: D
    bid_qty: D
    event: int

    @property
    def mid(self):
        return (self.ask + self.bid) / D(2)


def parse_archive(coin):
    path = BASE / f"jan-{coin}USDT.csv.gz"
    symbol = coin + "USDT"
    snapshots = {}
    clocks = [stamp + dt for stamp in range(START, END + 1, STEP)
              for dt in sorted(LATENCIES)]
    idx = count = last = first = same_time = 0
    quoted = None
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        rows = csv.reader(stream)
        assert next(rows) == ["exchange", "symbol", "timestamp", "local_timestamp",
                              "ask_amount", "ask_price", "bid_price", "bid_amount"]
        for exchange, item, event, received, ask_qty, ask, bid, bid_qty in rows:
            assert exchange == "binance" and item == symbol
            event, received = int(event), int(received)
            assert DAY <= received < DAY + 86_400 * SECOND
            assert last <= received and event <= received
            count += 1
            same_time += int(received == event)
            first = first or received
            while idx < len(clocks) and clocks[idx] < received:
                snapshots[clocks[idx]] = quoted
                idx += 1
            quoted = Quote(received, D(ask), D(bid), D(ask_qty), D(bid_qty), event) if all(
                (ask, bid, ask_qty, bid_qty)) else None
            last = received
    for stamp in clocks[idx:]:
        snapshots[stamp] = quoted
    assert snapshots[START] is not None
    return snapshots, {
        "url": f"https://datasets.tardis.dev/v1/binance/quotes/2022/01/01/{symbol}.csv.gz",
        "sha256": sha(path), "bytes": path.stat().st_size, "rows": count,
        "first_receive_us": first, "last_receive_us": last, "equal_event_receive_rows": same_time,
    }


def validate_metadata():
    raw = json.loads(METADATA.read_text(encoding="utf-8"))
    v1, v3 = raw["v1_jan2022"], raw["v3_nov2021"]
    rules = {}
    for c in SYMBOLS:
        symbol = f"{c}USDT"
        p, q = v1["basket"][symbol], v3["basket"][symbol]
        assert p["status"] == q["status"] == "TRADING"
        p_filters = {x["filterType"]: x for x in p["filters"]}
        q_filters = {x["filterType"]: x for x in q["filters"]}
        assert [f["filterType"] for f in p["filters"][:3]] == [
            "PRICE_FILTER", "PERCENT_PRICE", "LOT_SIZE"]
        for key in ("PRICE_FILTER", "LOT_SIZE", "MIN_NOTIONAL"):
            assert p_filters[key] == q_filters[key], (c, key)
        rules[c] = p_filters
    return tuple(v1["basket"][f"{c}USDT"] for c in SYMBOLS), rules, {
        "evidence_sha256": sha(METADATA),
        "legacy_v1_capture": v1["url"], "november_v3_capture": v3["url"],
        "limits": {c: {k: rules[c][k] for k in ("PRICE_FILTER", "LOT_SIZE", "MIN_NOTIONAL")}
                   for c in SYMBOLS},
    }


class EndReplay(Exception):
    pass


class UnresolvedFill(Exception):
    pass


class InvalidBook(Exception):
    pass


def sufficient_book(quote, stamp):
    return (quote is not None and quote.event <= quote.received <= stamp
            and stamp - quote.received <= 15 * SECOND
            and quote.ask >= quote.bid > 0 and min(quote.ask_qty, quote.bid_qty) > 0)


class OfflineHost:
    def __init__(self, tape, metadata, rules, latency, seed):
        self.tape, self.metadata, self.rules, self.latency = tape, metadata, rules, latency
        self.now = START
        self.calls, self.events, self.metrics = [], [], []
        self.store, self.completed = {}, 0
        self.opening = {c: tape[c][START].mid for c in SYMBOLS}
        self.positions = {c: D(seed[c]) / self.opening[c] for c in SYMBOLS}
        self.cash = D(seed["USDT"])
        self.start_cash, self.start_positions = self.cash, self.positions.copy()
        self.start_equity = self.equity(START)
        self.highest, self.drawdown, self.abs_drawdown = self.start_equity, D(0), D(0)

    def equity(self, stamp):
        return self.cash + sum(self.positions[c] * self.tape[c][stamp].mid for c in SYMBOLS)

    def mark(self):
        equity = self.equity(self.now)
        self.highest = max(self.highest, equity)
        drawdown = self.highest - equity
        self.drawdown = max(self.drawdown, drawdown / self.highest)
        self.abs_drawdown = max(self.abs_drawdown, drawdown)

    def get(self, url):
        requested = urlparse(url)
        assert requested.scheme == "https" and requested.netloc == "api.binance.com"
        if requested.path == "/api/v1/exchangeInfo":
            return SimpleNamespace(json=lambda: {"symbols": self.metadata})
        assert requested.path == "/api/v3/ticker/bookTicker"
        records = []
        for c in SYMBOLS:
            q = self.tape[c][self.now]
            records.append(dict(symbol=f"{c}USDT", askPrice=str(q.ask), bidPrice=str(q.bid),
                                askQty=str(q.ask_qty), bidQty=str(q.bid_qty)))
        return SimpleNamespace(json=lambda: records)

    def GetName(self):
        return "Binance"

    def GetAccount(self):
        for c in SYMBOLS:
            if not sufficient_book(self.tape[c][self.now], self.now):
                raise InvalidBook(c, self.now, self.tape[c][self.now].received if self.tape[c][self.now] else None)
        return {
            "Balance": float(self.cash),
            "Info": {"balances": [
                {"asset": c, "free": str(v), "locked": "0"}
                for c, v in {**self.positions, "USDT": self.cash}.items()
            ]},
        }

    def SetCurrency(self, symbol):
        self.coin, quote = symbol.split("_")
        assert quote == "USDT" and self.coin in SYMBOLS
        self.calls.append(("SetCurrency", symbol))

    def SetPrecision(self, price_precision, qty_precision):
        self.precision = (price_precision, qty_precision)
        self.calls.append(("SetPrecision", self.precision))

    def Buy(self, limit, qty):
        return self.order("BUY", limit, qty)

    def Sell(self, limit, qty):
        return self.order("SELL", limit, qty)

    def order(self, side, limit, quantity):
        coin = self.coin
        p, q = self.precision
        limit, amount = truncate(limit, p), truncate(quantity, q)
        lot, price, notional = (self.rules[coin][key] for key in
                                ("LOT_SIZE", "PRICE_FILTER", "MIN_NOTIONAL"))
        at = self.now + self.latency
        snapshot = self.tape[coin][at]
        entry = dict(side=side, asset=coin, decision_us=self.now, seek_us=at,
                     limit=str(limit), amount=str(amount))
        self.events.append(entry)
        if (limit % D(price["tickSize"]) or amount % D(lot["stepSize"])
                or not D(price["minPrice"]) <= limit <= D(price["maxPrice"])
                or not D(lot["minQty"]) <= amount <= D(lot["maxQty"])
                or limit * amount < D(notional["minNotional"])):
            entry["state"] = "rejected_archived_filters"
            return None
        buying = side == "BUY"
        if (buying and self.cash < limit * amount) or (not buying and self.positions[coin] < amount):
            entry["state"] = "rejected_funds_in_model"
            return None
        if not sufficient_book(snapshot, at):
            entry["state"] = "unresolved_book"
            raise UnresolvedFill
        executable = snapshot.ask if buying else snapshot.bid
        capacity = snapshot.ask_qty if buying else snapshot.bid_qty
        entry.update(book_receive_us=snapshot.received, book_event_us=snapshot.event,
                     displayed_price=str(executable), displayed_qty=str(capacity))
        marketable = limit >= executable if buying else limit <= executable
        if not marketable or capacity < amount:
            entry["state"] = "unresolved_resting_or_deeper_fill"
            raise UnresolvedFill
        value = executable * amount
        fee = (amount if buying else value) * FEE
        if buying:
            self.positions[coin] += amount - fee
            self.cash -= value
        else:
            self.positions[coin] -= amount
            self.cash += value - fee
        entry.update(state="modeled_immediate_displayed_fill", value_usdt=str(value),
                     fee_asset=coin if buying else "USDT", fee=str(fee), fee_usdt=str(value * FEE))
        return len(self.events)

    def g(self, key, *values):
        if values:
            self.store[key] = values[0]
        return self.store.get(key)

    def datestr(self):
        return datetime.fromtimestamp(self.now / SECOND, UTC).strftime("%Y-%m-%d %H:%M:%S")

    def sleep(self, millis):
        assert millis == ARGUMENTS["Interval"] * 1000
        self.mark()
        self.completed += 1
        if self.now == END:
            raise EndReplay
        self.now += STEP

    def run(self, code):
        def import_offline(name, *args, **kwargs):
            if name == "requests":
                return self
            if name == "time":
                return SimpleNamespace(time=lambda: self.now / SECOND,
                                       mktime=calendar.timegm, strptime=time.strptime)
            assert name in {"json", "math", "_strptime"}, name
            return builtins.__import__(name, *args, **kwargs)

        scope = {
            **ARGUMENTS, "__builtins__": {**vars(builtins), "__import__": import_offline},
            "exchange": self, "IsVirtual": lambda: False, "_D": self.datestr,
            "_G": self.g, "_N": lambda number, digits: float(truncate(number, digits)),
            "Sleep": self.sleep, "LogProfit": self.metrics.append, "Log": lambda *_: None,
            "LogStatus": lambda *_: None, "SetErrorFilter": lambda *_: None,
        }
        try:
            exec(code, scope)
            scope["init"]()
            scope["main"]()
        except (EndReplay, KeyError, UnresolvedFill, InvalidBook) as error:
            stop = {"reason": type(error).__name__, "arguments": error.args, "timestamp_us": self.now}
            if isinstance(error, KeyError):
                stop.update(last_call=self.calls[-1],
                            line=traceback.extract_tb(error.__traceback__)[-1].lineno)
        if all(sufficient_book(self.tape[c][self.now], self.now) for c in SYMBOLS):
            self.mark()
            terminal_mark = str(self.equity(self.now))
        else:
            terminal_mark = None
        bch = scope["ticker"].get("BCH")
        gate = None
        if bch is not None:
            nav = scope["account"]
            bch_pct = bch["value"] / nav
            bch_size = truncate(abs(bch_pct - 0.2) * nav / bch["price"],
                                scope["tradeInfo"]["BCH"]["amountSize"])
            gate = {"weight": bch_pct, "amount": str(bch_size),
                    "size_times_existing_value": str(bch_size * D(str(bch["value"]))),
                    "side": "SELL" if bch_pct > 0.2 else "BUY"}
        return {
            "latency_us": self.latency, "starting_cash": str(self.start_cash),
            "opening_holdings": {c: str(v) for c, v in self.start_positions.items()},
            "opening_bid_ask_mids": {c: str(v) for c, v in self.opening.items()},
            "opening_mark_usdt": str(self.start_equity),
            "elapsed_polls": self.completed, "stop": stop, "final_bch_gate": gate,
            "source_first_profit_number": self.metrics[0] if self.metrics else None,
            "original_order_calls": self.events, "retained_cash_usdt": str(self.cash),
            "retained_holdings": {c: str(v) for c, v in self.positions.items()},
            "terminal_unrealized_mark_usdt": terminal_mark,
            "sampled_mid_mark_max_dd_pct": str(self.drawdown),
            "sampled_mid_mark_max_dd_usdt": str(self.abs_drawdown),
        }


def main():
    source = BASE / "4925.md"
    assert sha(source) == SOURCE_DIGEST
    code = source.read_text(encoding="utf-8").split("\u0060\u0060\u0060 python", 1)[1].split("\u0060\u0060\u0060", 1)[0]
    metadata, rules, metadata_evidence = validate_metadata()
    tapes = {}
    data = {}
    for coin in SYMBOLS:
        tapes[coin], data[coin] = parse_archive(coin)
    funded = dict.fromkeys(SYMBOLS, 2000) | {"USDT": 2000}
    cash = dict.fromkeys(SYMBOLS, 0) | {"USDT": 10000}
    runs = {f"funded_{d // 1000}ms": OfflineHost(tapes, metadata, rules, d, funded).run(code)
            for d in LATENCIES}
    skewed = funded | {'ETH': 1850, 'LTC': 2150}
    for d in LATENCIES:
        runs[f'funded_initial_eth_ltc_drift_{d // 1000}ms'] = OfflineHost(tapes, metadata, rules, d, skewed).run(code)
    runs["cash_only"] = OfflineHost(tapes, metadata, rules, LATENCIES[0], cash).run(code)
    assert not runs["cash_only"]["original_order_calls"]
    output = {
        "coverage": [{"ids": [4925],
                      "status": "Pending · exact default basket requires unavailable historical live wallet and crashes on actionable BCH",
                      "source": "https://www.fmz.com/strategy/329093",
                      "scope": "Unchanged GCC source offline against four Binance Spot top-of-book archives, January 1 2022 UTC. No real orders. No completed authored portfolio liquidation or verified historical operator account."}],
        "results": [],
        "source": {"url": "https://www.fmz.com/strategy/329093", "sha256": SOURCE_DIGEST,
                   "original_arguments": ARGUMENTS, "host": "offline FMZ host; virtual backtest still exits"},
        "model": {
            "window": "2022-01-01T00:01:00Z through 2022-01-01T23:59:58Z or first unresolved state",
            "basis": "10k hypothetical seed wallet from prior Round 63 funding fixture. 2k opening mark per coin plus 2k USDT, or 10k USDT cash-only. A separately disclosed directional branch witness starts ETH 1.5 points below target and LTC 1.5 points above (ETH 1850 USDT, LTC 2150 USDT; remaining opening capital unchanged). Book synchronized by receiver time and latest quote within 15 seconds. Initialization is a position fixture, not a historical fill.",
            "clock": "Fixed 2-second poll grid proxies unknown synchronous network response durations. Use 100 ms main order arrival, with 0/250 ms sensitivity. Sequential calls within one poll share that poll's latency time coordinate. Multiple same-poll fills are a local capacity calculation and do not prove operator round-trip timing.",
            "fill": "Fill only fully marketable quantities supported by contemporaneous displayed top-level quantity. Halt rather than fabricate deeper, partial, or resting fills. Reject violated archived price, quantity, and min notional filters and insufficient balance. Five-minute PERCENT_PRICE and actual gateway order lifecycle remain unobserved.",
            "fees": "Declared regular-user 10 bps taker model, charged in received asset. No fee discount or commission evidence for original account. Fees from modeled fills only.",
            "terminal": "No terminal liquidation in the strategy. Equity is sampled gross-bid/ask-mid mark before any terminal disposal and includes modeled inflow/outflow fees. Published Funding reports initial cash, artificially crediting 8k in the funded fixture.",
        },
        "metadata": metadata_evidence, "book_archives": data, "cases": runs,
        "source_links": {"publisher_comment_and_code": "https://www.fmz.com/strategy/329093",
                         "distinct_upstream": "https://www.fmz.com/strategy/322357",
                         "quote_archive_docs": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
                         "binance_rest_quotes": "https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market#symbol-order-book-ticker",
                         "binance_fees": "https://www.binance.com/en-GB/support/faq/how-to-calculate-binance-spot-trading-fees-e85d6e703b874674840122196b89780a",
                         "fmz_precision": "https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision"},
    }
    path = BASE / "fmz-native-round93-4925-funding-basket.json"
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({n: {"polls": r["elapsed_polls"], "stop": r["stop"],
                          "calls": r["original_order_calls"][:4],
                          "num_calls": len(r["original_order_calls"])}
                      for n, r in runs.items()}, indent=2))


if __name__ == "__main__":
    main()
