"""Replay the signed-off FMZ source on public 2021 books in an offline host."""

import argparse
import builtins
import calendar
import csv
import gzip
import hashlib
import json
import re
import time
import traceback
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
INPUT = ROOT.parent / "root-source"
SYMBOLS = ("BTC", "ETH", "BCH", "LTC")
DAY = 1638316800000000
STEP = 2000000
COUNT = 43200
INFO = "https://api.binance.com/api/v1/exchangeInfo"
BOOK = "https://api.binance.com/api/v3/ticker/bookTicker"
TARDIS = "https://datasets.tardis.dev/v1/binance/book_snapshot_5/2021/12/01/"
SOURCE_SHA = "57d89c3870303002ea4a70f4af9ca251aaf28e15f0b88bf953da9da7b17b93ad"
SCRIPT_SHA = "528a604c678c088031523daaede74da05ffd8fc282ec198b2504b0ab6c440fb3"
REPORT = "fmz-native-round63-4925-full-basket.json"
SIDECAR = "fmz-4925-archived-metadata-evidence.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def when(us):
    return datetime.fromtimestamp(us / 1_000_000, UTC)


def trunc(value, digits):
    return float(
        Decimal(str(value)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_DOWN)
    )


class PublisherParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open_code = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "pre":
            self.open_code = True

    def handle_endtag(self, tag):
        if tag == "pre":
            self.open_code = False

    def handle_data(self, data):
        if self.open_code:
            self.parts.append(data)


def load_source(folder):
    raw = (folder / "4925.md").read_bytes()
    assert sha(raw) == SOURCE_SHA
    doc = raw.decode("utf-8")
    code = doc.split("``` python", 1)[1].split("```", 1)[0].strip() + "\n"
    publisher = PublisherParser()
    publisher.feed((folder / "fmz-329093.html").read_text(encoding="utf-8"))
    assert "".join(publisher.parts).strip() + "\n" == code
    assert sha(code.encode()) == SCRIPT_SHA
    names = {
        "symbols": str,
        "percent": str,
        "slip": float,
        "delta": float,
        "Interval": int,
        "LogInterval": int,
        "init_fund": int,
    }
    args = {}
    for name, type_ in names.items():
        (value,) = re.findall(r"^\|" + name + r"\|([^|]+)\|", doc, re.MULTILINE)
        args[name] = type_(value)
    assert args["symbols"].split(",") == list(SYMBOLS) and args["Interval"] == 2
    return compile(code, "fmz-publisher-4925.py", "exec"), args


def capture_archive(folder):
    captures = {}
    wanted = (
        (
            "v1_sep2020",
            "20200928061624",
            "v1",
            "7038ad7369a4c9f8a292984d21464f094de80b289a17ec76705e1f8a18e0c64f",
        ),
        (
            "v1_apr2021",
            "20210420233247",
            "v1",
            "1b1eceb9df6cfa9fbd45b2fa9be66a3103d28cf1e2577588e67675b861696771",
        ),
        (
            "v3_nov2021",
            "20211121030201",
            "v3",
            "210683ab16830557ed21ebd884b730651b892bb375bb1051a9ad3f56e659daab",
        ),
        (
            "v1_jan2022",
            "20220124072845",
            "v1",
            "2583a0c15812c51ea41fad66fcb2f512d2fd7dc29f278c5bbdce8bd38a5d439f",
        ),
    )
    for name, stamp, version, digest in wanted:
        raw = (
            folder / (name + (".full.json" if version == "v3" else ".prefix"))
        ).read_bytes()
        assert sha(raw) == digest
        text = raw.decode("utf-8")
        offset = text.index('"symbols":[') + len('"symbols":[')
        observed = int(re.search(r'"serverTime":([0-9]+)', text[:offset]).group(1))
        archive_date = (
            datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC).timestamp()
            * 1000
        )
        assert abs(observed - archive_date) < 86400000
        decoder = json.JSONDecoder()
        records = {}
        count = 0
        while offset < len(text) and text[offset] != "]":
            try:
                item, next_offset = decoder.raw_decode(text, offset)
            except json.JSONDecodeError:
                break
            count += 1
            symbol = item["symbol"]
            if symbol.removesuffix("USDT") in SYMBOLS and symbol.endswith("USDT"):
                assert item["status"] == "TRADING"
                filters = item["filters"]
                assert [f["filterType"] for f in filters[:3]] == [
                    "PRICE_FILTER",
                    "PERCENT_PRICE",
                    "LOT_SIZE",
                ]
                records[symbol] = {
                    "symbol": symbol,
                    "status": item["status"],
                    "filters": filters,
                    "record_sha256": sha(text[offset:next_offset].encode()),
                    "byte_offsets": [offset, next_offset],
                }
            offset = next_offset + int(text[next_offset : next_offset + 1] == ",")
        assert len(records) == 4
        tail_truncated = text[offset : offset + 1] != "]"
        assert tail_truncated == (version == "v1")
        captures[name] = {
            "url": f"https://web.archive.org/web/{stamp}id_/https://api.binance.com/api/{version}/exchangeInfo",
            "capture": stamp,
            "cached_body_sha256": digest,
            "cached_bytes": len(raw),
            "server_time_ms": observed,
            "complete_object_count": count,
            "tail_truncated": tail_truncated,
            "basket": records,
        }

    def rules(key):
        return {
            symbol: {
                "tick_size": row["filters"][0]["tickSize"],
                "min_qty": row["filters"][2]["minQty"],
                "qty_step": row["filters"][2]["stepSize"],
            }
            for symbol, row in captures[key]["basket"].items()
        }

    assert rules("v1_jan2022") == rules("v3_nov2021")
    return captures, rules("v3_nov2021")


def load_books(folder):
    tape = {}
    sources = {}
    for coin in SYMBOLS:
        path = folder / (coin + "USDT.csv.gz")
        offset = 0
        first = previous = latest_age = count = same_timestamp = 0
        latest = None
        sampled = []
        with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
            rows = csv.reader(stream)
            assert next(rows)[:8] == [
                "exchange",
                "symbol",
                "timestamp",
                "local_timestamp",
                "asks[0].price",
                "asks[0].amount",
                "bids[0].price",
                "bids[0].amount",
            ]
            for row in rows:
                assert row[:2] == ["binance", coin + "USDT"]
                event, received = int(row[2]), int(row[3])
                assert received >= previous and event <= received
                count += 1
                same_timestamp += int(event == received)
                first = first or received
                while offset < COUNT and DAY + offset * STEP < received:
                    sampled.append(latest)
                    if latest is not None:
                        latest_age = max(latest_age, DAY + offset * STEP - latest[0])
                    offset += 1
                latest = (received, row[4], row[6], row[5], row[7], event)
                previous = received
        while offset < COUNT:
            assert latest is not None
            sampled.append(latest)
            latest_age = max(latest_age, DAY + offset * STEP - latest[0])
            offset += 1
        tape[coin] = sampled
        sources[coin] = {
            "archive_url": TARDIS + path.name,
            "sha256": sha(path.read_bytes()),
            "records": count,
            "first_receive_us": first,
            "last_receive_us": previous,
            "largest_sample_age_us": latest_age,
            "equal_event_receive_time_records": same_timestamp,
        }
    ready = [i for i in range(COUNT) if all(tape[c][i] is not None for c in SYMBOLS)]
    for i in ready:
        for coin in SYMBOLS:
            received, ask, bid, qty_a, qty_b, event = tape[coin][i]
            assert event <= received <= DAY + i * STEP
            assert (
                Decimal(ask) >= Decimal(bid) > 0
                and Decimal(qty_a) > 0
                and Decimal(qty_b) > 0
            )
    assert ready == list(range(ready[0], COUNT))
    return tape, sources, ready


class EndOfFixture(Exception):
    pass


class Host:
    def __init__(self, tape, ready, metadata, cash, opening_marks, mode):
        self.tape = tape
        self.cursor, self.last = ready[0], ready[-1]
        self.completed = 0
        self.metadata = metadata
        self.cash = cash
        self.mode = mode
        self.holdings = {}
        for coin, mark in zip(SYMBOLS, opening_marks, strict=True):
            _stamp, ask, bid, *_ = self.tape[coin][self.cursor]
            self.holdings[coin] = mark / ((float(ask) + float(bid)) / 2)
        self.persisted = {}
        self.currencies = []
        self.precisions = []
        self.intents = []
        self.profits = []
        self.requests = {INFO: 0, BOOK: 0}

    def get(self, url):
        self.requests[url] += 1
        if url == INFO:
            return SimpleNamespace(json=lambda: {"symbols": self.metadata})
        assert url == BOOK
        values = []
        for coin in SYMBOLS:
            _, ask, bid, ask_q, bid_q, _ = self.tape[coin][self.cursor]
            values.append(
                {
                    "symbol": coin + "USDT",
                    "askPrice": ask,
                    "bidPrice": bid,
                    "askQty": ask_q,
                    "bidQty": bid_q,
                }
            )
        return SimpleNamespace(json=lambda: values)

    def GetName(self):
        return "Binance"

    def GetAccount(self):
        return {
            "Balance": self.cash,
            "Info": {
                "balances": [
                    {"asset": name, "free": repr(qty), "locked": "0"}
                    for name, qty in {**self.holdings, "USDT": self.cash}.items()
                ]
            },
        }

    def SetCurrency(self, symbol):
        self.currencies.append(symbol)

    def SetPrecision(self, price_precision, qty_precision):
        self.precisions.append([price_precision, qty_precision])

    def buy(self, quote, qty):
        self.submit("BUY", quote, qty)

    def sell(self, quote, qty):
        self.submit("SELL", quote, qty)

    def submit(self, side, quote, qty):
        self.intents.append(
            {
                "symbol": self.currencies[-1],
                "side": side,
                "original_quote": quote,
                "qty": qty,
                "venue_price_precision": self.precisions[-1][0],
                "venue_qty_precision": self.precisions[-1][1],
            }
        )
        raise EndOfFixture

    def timestamp(self):
        return (DAY + self.cursor * STEP) / 1_000_000

    def sleep(self, millis):
        assert millis == 2000
        self.completed += 1
        if self.cursor == self.last:
            raise EndOfFixture
        self.cursor += 1

    def D(self):
        return datetime.fromtimestamp(self.timestamp(), UTC).strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    def G(self, key, *args):
        if args:
            self.persisted[key] = args[0]
        return self.persisted.get(key)

    def evaluate(self, code, args):
        def native_import(name, *values, **options):
            if name == "requests":
                return self
            if name == "time":
                return SimpleNamespace(
                    time=self.timestamp, mktime=calendar.timegm, strptime=time.strptime
                )
            assert name in {"json", "math", "_strptime"}, name
            return builtins.__import__(name, *values, **options)

        self.Buy = self.buy
        self.Sell = self.sell
        scope = {
            **args,
            "__builtins__": {**vars(builtins), "__import__": native_import},
            "exchange": self,
            "_N": trunc,
            "_D": self.D,
            "_G": self.G,
            "Sleep": self.sleep,
            "IsVirtual": lambda: self.mode == "virtual",
            "LogProfit": self.profits.append,
            "Log": lambda *_: None,
            "LogStatus": lambda *_: None,
            "SetErrorFilter": lambda *_: None,
        }
        try:
            exec(code, scope)  # noqa: S102 - exact publisher code verified by SHA, with offline-only imports.
            scope["init"]()
            scope["main"]()
        except (SystemExit, KeyError, EndOfFixture) as error:
            stop = {"error": type(error).__name__}
            if isinstance(error, KeyError):
                stop.update(
                    {
                        "argument": error.args[0],
                        "python_source_line": traceback.extract_tb(error.__traceback__)[
                            -1
                        ].lineno,
                    }
                )
        total = scope.get("account", 0)
        bch = scope.get("ticker", {}).get("BCH")
        gate = {}
        if total > 0 and bch is not None:
            bch_pct = bch["value"] / total
            q = trunc(
                abs(bch_pct - 0.2) * total / bch["price"],
                scope["tradeInfo"]["BCH"]["amountSize"],
            )
            gate = {
                "bch_weight": bch_pct,
                "bch_qty": q,
                "quantity_times_existing_holdings_value": q * bch["value"],
            }
        return {
            "stop": stop,
            "stop_utc": datetime.fromtimestamp(self.timestamp(), UTC).isoformat(),
            "completed_polls": self.completed,
            "requests": self.requests,
            "set_currency_calls": self.currencies,
            "set_precision_calls": self.precisions,
            "order_intents": self.intents,
            "confirmed_fills": 0,
            "source_BCH_trade_filter": scope.get("tradeInfo", {}).get("BCH"),
            "source_static_precision_has_BCH": "BCH" in scope.get("p_dic", {}),
            "starting_cash_recorded_as_Funding": self.persisted.get("Funding"),
            "first_publisher_reported_profit_number": self.profits[0]
            if self.profits
            else None,
            "last_portfolio_mark": total,
            "BCH_gate_context": gate,
        }


def assert_outcomes(results, ready):
    virtual = results["fmz_virtual"]
    cash = results["cash_only"]
    assert virtual["stop"] == {"error": "SystemExit"}
    assert sum(virtual["requests"].values()) == 0
    assert cash["completed_polls"] == len(ready)
    assert cash["starting_cash_recorded_as_Funding"] == 10000
    assert cash["requests"] == {INFO: 1, BOOK: len(ready)}
    assert not cash["set_currency_calls"] and not cash["order_intents"]
    for name in ("bch_overweight", "bch_underweight"):
        item = results[name]
        assert item["stop"]["error"] == "KeyError" and item["stop"]["argument"] == "BCH"
        assert item["set_currency_calls"] == ["BCH_USDT"]
        assert not item["set_precision_calls"] and not item["order_intents"]
        assert item["BCH_gate_context"]["quantity_times_existing_holdings_value"] > 10
    sell = results["bch_overweight"]["stop"]["python_source_line"]
    buy = results["bch_underweight"]["stop"]["python_source_line"]
    assert (sell, buy) == (163, 172)
    assert results["balanced_funds"]["completed_polls"] == len(ready)
    assert not results["balanced_funds"]["order_intents"]
    assert (
        abs(results["balanced_funds"]["first_publisher_reported_profit_number"] - 8000)
        <= 0.002
    )


def file_output(name, content, build):
    raw = (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    file = ROOT / name
    if build:
        file.write_bytes(raw)
    else:
        assert file.read_bytes() == raw, name
    return sha(raw)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=INPUT)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--archives", type=Path, default=ROOT)
    ns = parser.parse_args()
    code, default = load_source(ns.inputs)
    metadata, rules = capture_archive(ns.archives)
    tape, sources, ready = load_books(ns.inputs / "binance4925")
    rows = list(metadata["v1_jan2022"]["basket"].values())
    offline = "production_shaped_offline"
    fixtures = {
        "fmz_virtual": (10000, [0, 0, 0, 0], "virtual"),
        "cash_only": (10000, [0, 0, 0, 0], offline),
        "balanced_funds": (2000, [2000, 2000, 2000, 2000], offline),
        "bch_overweight": (1000, [2000, 2000, 3000, 2000], offline),
        "bch_underweight": (3000, [2000, 2000, 1000, 2000], offline),
    }
    out = {
        name: Host(tape, ready, rows, *fixture).evaluate(code, default)
        for name, fixture in fixtures.items()
    }
    assert_outcomes(out, ready)
    meta_sha = file_output(SIDECAR, metadata, ns.build)
    report = package(default, ready, sources, rules, fixtures, out, meta_sha)
    file_output(REPORT, report, ns.build)
    print(
        "Verified original FMZ source and archive evidence for",
        len(ready),
        "full-basket dated polls.",
    )
    for case, result in out.items():
        print(
            case,
            result["completed_polls"],
            result["stop"],
            result["first_publisher_reported_profit_number"],
        )


def package(arguments, ready, sources, rules, fixtures, runtime, meta_sha):
    return {
        "coverage": [
            [
                4925,
                "Pending · exact full-basket source reaches BCH precision failure",
                "Archived Binance v1 and v3 exchange-info validate the original four-market filters. In the date-matched host, cash-only enters no positions and either funded BCH branch fails at the missing precision key before submission. The publisher script also explicitly exits in native FMZ backtests. Deployed wallet and corrected source remain unverified.",
            ]
        ],
        "results": [],
        "strategy_publication": "https://www.fmz.com/strategy/329093",
        "publisher_revision": "2021-12-04 20:53:35 (publisher-local timezone unspecified)",
        "catalogue_commit": "7853bb2bf262c4567ac238d3552d97f0e50cb801",
        "source_markdown_sha256": SOURCE_SHA,
        "matching_publisher_and_export_code_sha256": SCRIPT_SHA,
        "authored_arguments": arguments,
        "market": {
            "venue": "Binance spot",
            "basket": list(SYMBOLS),
            "archive": "Tardis book_snapshot_5",
            "market_date_utc": "2021-12-01",
            "poll_seconds": 2,
            "complete_basket_polls": len(ready),
            "first_complete_poll": when(DAY + ready[0] * STEP).isoformat(),
            "last_complete_poll": when(DAY + ready[-1] * STEP).isoformat(),
            "inputs": sources,
        },
        "archived_rules": rules,
        "accounts_fixture": {
            name: {
                "initial_cash_usdt": state[0],
                "opening_marks_usdt": dict(zip(SYMBOLS, state[1], strict=True)),
                "host_mode": state[2],
            }
            for name, state in fixtures.items()
        },
        "runtime_observations": runtime,
        "archive_evidence_file": SIDECAR,
        "archive_evidence_sha256": meta_sha,
        "scope": {
            "historical_exchange_info": "Binance announced a plan to retire v1 by Q1 2020. Actual legacy-route captures returned dated exchange-info JSON in September 2020, April 2021 and January 2022. The four relevant objects are intact before the Wayback truncation. The complete November 21 v3 and January 24 v1 objects agree on the decision-driving filters and positions. Exact December 1 v1 body was not located. The production-shaped offline test delivers a bounded projection of the relevant preserved v1 objects.",
            "market_and_wallet": "This is a same-era replay of the full four-asset basket with explicit account fixtures and latest causal book snapshots. The published exact Python and its original defaults are executed unchanged. The host stops at any order intent and makes no fills. The private deployed balance, resting orders, operating delays and receipt history are unavailable.",
            "funding_metric": "With init_fund set to -1, the source bases Funding on starting free cash. The 10,000 USDT opening mark with 2,000 USDT cash reports 8,000 USDT before any activity. This metric reflects existing fixtures, not earned P&L. Portfolio win rate, P&L and drawdown remain unmeasured.",
        },
        "sources": {
            "FMZ_entry_order": "https://www.fmz.com/user-guide/strategy-entry-functions",
            "FMZ_rounding": "https://www.fmz.com/syntax-guide",
            "Binance_legacy_retirement_plan": "https://github.com/binance/binance-spot-api-docs/blob/master/CHANGELOG.md#2019-11-13",
            "Binance_Aug2021_precision_change": "https://www.binance.com/en/support/announcement/detail/6925d618ab6b47e2936cc4614eaad64b",
            "Tardis_CSV_spec": "https://docs.tardis.dev/downloadable-csv-files/data-types",
        },
    }


if __name__ == "__main__":
    main()
