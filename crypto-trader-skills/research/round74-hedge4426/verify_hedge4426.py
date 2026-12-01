"""Verify FMZ #4426 source scope and diagnose its full authored Binance basket offline."""

import argparse
import ast
from bisect import bisect_right
import builtins
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal, ROUND_DOWN
import hashlib
import io
import json
import math
from pathlib import Path
import re
from types import SimpleNamespace

from bs4 import BeautifulSoup
import requests

from collect_hedge4426 import END_US, FILE_SHA, FMZ_PAGE, GIT_BLOB, NOTEBOOKS, PIN, REV, START_US, SYMBOLS, sha


REPORT = "fmz-native-round74-4426-altcoin-hedge.json"
CODE_SHA = "aa44c3f467a23427ddf05ede88bbd3d8d4740a4f838e220c6c37a974c7b97fc8"
MANIFEST_SHA = "050b6e17faf15f486513e06e5d7be8e0bfcc6ed9385712573c1d65bc8bd551ea"


def source(folder):
    blob = (folder / "4426.md").read_bytes()
    assert sha(blob) == FILE_SHA
    assert hashlib.sha1(f"blob {len(blob)}\x00".encode() + blob).hexdigest() == GIT_BLOB
    markdown = blob.decode()
    code = re.search(r"``` python\s+([\s\S]+?)\n```", markdown).group(1).strip()
    assert sha(code.encode()) == CODE_SHA
    page = BeautifulSoup((folder / "fmz-201963.html").read_bytes(), "html.parser")
    assert [x.get_text().strip() for x in page.select("pre") if "WinRateData" in x.get_text()] == [code]
    table = re.findall(r"^\|([A-Za-z_]+)\|([^|]+)\|[^|]+\|$", markdown, re.M)
    defaults = {
        name: value if name == "Trade_symbols" else value == "true" if value in ("true", "false") else int(value)
        for name, value in table if name != "Argument"
    }
    assert defaults["Trade_symbols"].split(",") == list(SYMBOLS[:-1])
    return compile(code, "4426.md:python", "exec"), defaults


def notebooks(folder):
    research = {}
    for name, (source_url, digest) in NOTEBOOKS.items():
        raw = (folder / name).read_bytes()
        assert sha(raw) == digest
        research[name] = (source_url, json.loads(raw)["cells"])
    first = lambda n: "".join(research["fmz-5294.ipynb"][1][n]["source"])
    second = lambda n: "".join(research["fmz-5364.ipynb"][1][n]["source"])
    market_assignment = next(node for node in ast.parse(first(3)).body if isinstance(node, ast.Assign))
    linked_alts = set(ast.literal_eval(market_assignment.value)) - {"LINK", "XTZ", "BCH", "ETH"}
    assert linked_alts == set(SYMBOLS[:-1])
    assert all(fragment in first(43) for fragment in (
        "trade_value = 300", "round(diff/0.01,1)", "commission=0.0005", "e.Buy(symbol, price", "e.Sell(symbol, price",
    ))
    assert "e.Buy('BTC', price" in first(49) and "e.Sell('BTC', price" in first(49)
    assert ".ewm(alpha=0.05)" in second(22) and "trade_value = 300" in second(22)
    return {
        "original_reference": "https://www.fmz.com/digest-topic/5294",
        "refinement": "https://www.fmz.com/digest-topic/5364",
        "notebook_urls": {k: v[0] for k, v in research.items()},
        "notebook_sha256s": {k: v[1] for k, v in NOTEBOOKS.items()},
        "scope": "The cited paper's 0-based cell 43 uses the same 19 tradable alts, $300 per 1% deviation, same-row price fills and 0.05% simulated fees. Cell 49 adds an explicit BTC hedge. Follow-up cell 22 applies EMA with alpha 0.05. The target live script uses $50 per 1%, $20 order cap, alpha .001 and separately consumes account and order-cancel state. Notebook results cannot score this row.",
    }


def truncate(value, places=0):
    return float(Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_DOWN))


class Runtime:
    """Offline adapters for exact source. Exchange methods only capture calls."""

    def __init__(self, code, defaults, *, virtual=False, alias=False):
        self.code = code
        self.now = START_US / 1_000_000
        self.calls, self.logs, self.get_calls = [], [], []
        self.state, self.snapshot = {}, {}
        exchange = SimpleNamespace(
            GetName=lambda: "Futures_Binance", GetLabel=lambda: "historical-capture",
            IO=lambda *values: self.capture("IO", *values),
            SetContractType=lambda value: self.capture("SetContractType", value),
            SetDirection=lambda value: self.capture("SetDirection", value),
            Buy=lambda *values: self.capture("Buy", *values, result=701),
            Sell=lambda *values: self.capture("Sell", *values, result=702),
            CancelOrder=lambda value: self.capture("CancelOrder", value),
        )
        self.scope = {
            **defaults, "__builtins__": {**vars(builtins), "__import__": self.allowed_import},
            "IsVirtual": lambda: virtual, "Log": lambda *values: self.logs.append(values),
            "exchange": exchange, "_G": self.get_set, "_N": truncate,
            "Sleep": lambda value: self.capture("Sleep", value),
        }
        if alias:
            self.scope["false"] = False

    def capture(self, name, *args, result=None):
        self.calls.append((name, *args))
        return result

    def get_set(self, key, *values):
        if values:
            self.state[key] = values[0]
        return self.state.get(key)

    def archive_get(self, url):
        self.get_calls.append(url)
        catalogue = [{"baseAsset": s, "filters": [{"tickSize": "0.000001"}, {"minQty": "0.001", "stepSize": "0.001"}]}
                     for s in SYMBOLS]
        fixtures = {"https://fapi.binance.com/fapi/v1/exchangeInfo": {"symbols": catalogue},
                    "https://fapi.binance.com/fapi/v1/ticker/bookTicker": list(self.snapshot.values())}
        return SimpleNamespace(json=lambda: fixtures[url])

    def allowed_import(self, name, *_args, **_kwargs):
        return {"time": SimpleNamespace(time=lambda: self.now), "math": math,
                "requests": SimpleNamespace(get=self.archive_get)}[name]

    def load(self):
        exec(self.code, self.scope)  # pinned code sees only offline adapters on this path.

    def init(self):
        self.load()
        self.call("init")

    def call(self, fn, *args):
        return self.scope[fn](*args)


def capture_error(kind, callback):
    try:
        callback()
    except kind as exc:
        return exc
    raise AssertionError(f"expected {kind.__name__}")


def guards(code, defaults):
    pinned = Runtime(code, defaults, virtual=True)
    assert capture_error(NameError, pinned.load).name == "false"
    assert not pinned.get_calls and not pinned.calls
    aliased = Runtime(code, defaults, virtual=True, alias=True)
    capture_error(SystemExit, aliased.load)
    assert not aliased.get_calls and not aliased.calls and len(aliased.logs) == 1
    trade_evidence = {}
    for side, order in (("buy", "Buy"), ("sell", "Sell")):
        run = Runtime(code, defaults, alias=True)
        run.init()
        assets = run.scope["assets"]
        assets["USDT"].update(update_time=int(run.now * 1000))
        assets["DASH"].update(ask_price=100.01, bid_price=100, bid_value=100, ask_value=100.01, amount=1)
        issue = capture_error(AttributeError, lambda: run.call("trade", "DASH", side, 100))
        assert issue.name == side + "Number"
        assert [row[0] for row in run.calls] == ["IO", "SetContractType", "SetDirection", order, "CancelOrder"]
        assert run.state["tradeNumber"] == 1
        trade_evidence[side] = {"captured_calls": run.calls, "raised_after_cancel": str(issue)}
    stop = Runtime(code, defaults, alias=True)
    stop.init()
    assets = stop.scope["assets"]
    assets["USDT"].update(update_time=int(stop.now * 1000), init_balance=1000, margin_balance=700)
    assets["DASH"].update(ask_price=100.01, bid_price=100, bid_value=100, ask_value=100.01, amount=1)
    stop.scope.update(updateAccount=lambda: None, updateTick=lambda: None)
    err = capture_error(AttributeError, lambda: stop.call("stopLoss"))
    assert err.name == "sellNumber" and stop.scope["Ice_value"] == 20
    assert stop.calls[-2] == ("Sell", 100, 0.2, "DASH")
    assert stop.calls[-1] == ("CancelOrder", 702)
    return {
        "ordinary_python_boot": "NameError: false",
        "compatibility_alias_native_backtest_exit_before_market_or_orders": True,
        "trade_error_evidence": trade_evidence,
        "stop_diagnostic": {"account_equity": 700, "equity_stop": 800, "position_size_fixture": 1,
                            "attempted_base_before_order_cancel_and_failure": 0.2, "actual_global_order_cap_usdt": 20,
                            "stop_local_200_usdt_does_not_change_trade_cap": True},
    }


def market(folder, code, defaults):
    manifest = (folder / "archive-quotes-manifest.json").read_bytes()
    assert sha(manifest) == MANIFEST_SHA
    receipts = json.loads(manifest)
    assert set(receipts) == set(SYMBOLS)
    reads, clocks = {}, {}
    for symbol in SYMBOLS:
        blob = (folder / f"{symbol}.csv").read_bytes()
        assert sha(blob) == receipts[symbol]["bounded_slice_sha256"]
        rows = list(csv.DictReader(io.StringIO(blob.decode())))
        assert len(rows) == receipts[symbol]["rows"]
        reads[symbol] = rows
        clocks[symbol] = [int(row["local_timestamp"]) for row in rows]
        assert clocks[symbol] == sorted(clocks[symbol]) and clocks[symbol][-1] <= END_US
    runtime = Runtime(code, defaults, alias=True)
    runtime.init()
    assert runtime.scope["symbols"] == list(SYMBOLS) and runtime.scope["trade_symbols"] == list(SYMBOLS[:-1])
    intents, indexes, ema_updates = [], [], []
    runtime.scope["trade"] = lambda symbol, side, value: intents.append({
        "symbol": symbol, "side": side, "target_gap_usdt": round(value, 6),
        "utc": datetime.fromtimestamp(runtime.now, UTC).isoformat(),
        "decision_bbo": runtime.snapshot[symbol],
    })
    clock_step = defaults["Interval"] * 1_000_000
    latest_required_start = max(times[0] for times in clocks.values())
    first_complete = START_US + max(1, (latest_required_start - START_US + clock_step - 1) // clock_step) * clock_step
    largest_age = 0
    for clock in range(first_complete, END_US + 1, clock_step):
        runtime.now = clock / 1_000_000
        for symbol in SYMBOLS:
            index = bisect_right(clocks[symbol], clock) - 1
            assert index >= 0
            largest_age = max(largest_age, clock - clocks[symbol][index])
            row = reads[symbol][index]
            assert Decimal(row["ask_price"]) > Decimal(row["bid_price"]) > 0
            runtime.snapshot[symbol] = {"symbol": row["symbol"], "askPrice": row["ask_price"], "bidPrice": row["bid_price"],
                                        "askSize": row["ask_amount"], "bidSize": row["bid_amount"]}
        prior = runtime.scope["update_base_price_time"]
        runtime.call("updateTick")
        if runtime.scope["update_base_price_time"] != prior:
            ema_updates.append(runtime.scope["update_base_price_time"])
        indexes.append(runtime.scope["index"])
        runtime.call("onTick")
    assert all(r["symbol"] in SYMBOLS[:-1] for r in intents) and not runtime.calls
    assert all(b - a == 65_000 for a, b in zip(ema_updates, ema_updates[1:]))
    return {
        "archive_manifest_sha256": MANIFEST_SHA, "market_receipts": receipts,
        "rows": sum(r["rows"] for r in receipts.values()), "configured_trade_symbols": list(SYMBOLS[:-1]),
        "benchmark_only": "BTCUSDT", "eth_in_authored_scope": False, "btc_in_algo_execution_scope": False,
        "polls": len(indexes), "ema_updates": len(ema_updates), "ema_interval_ms_after_first": 65000,
        "received_clock_first_complete_us": first_complete, "received_clock_end_us": END_US, "max_quote_age_us": largest_age,
        "index_range": [min(indexes), max(indexes)], "captured_candidate_count": len(intents),
        "candidates_by_side": dict(Counter(row["side"] for row in intents)),
        "candidates_by_tradable_symbol": dict(Counter(row["symbol"] for row in intents)),
        "first_candidates": intents[:6],
        "scope": "Source updateTick/onTick run in an isolated alias-enabled zero-holdings harness with synthetic rule metadata for initialization only. Every quote was already received at the deterministic decision clock. Records show pre-size strategy intents; order placement, fill eligibility and realized performance are outside this diagnostic.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    code, defaults = source(args.folder)
    native, reference = guards(code, defaults), notebooks(args.folder)
    data = market(args.folder, code, defaults)
    report = {
        "coverage": [[4426, "Pending · Authored BTC benchmark and altcoin execution scope verified",
                      f"Published basket trades 19 altcoins. BTC is denominator and ETH is absent. {data['rows']:,} dated quotes and {data['polls']} causal decisions verified. Native backtest exits after a Python compatibility alias. The strategy also raises after its first order/cancel path. The referenced notebook's BTC branch is separate."]],
        "results": [], "strategy_id": 4426, "created": "2020-04-24", "last_modified_export": "2020-05-02 23:34:14",
        "github_revision": REV, "github_git_blob_sha1": GIT_BLOB, "source_document_sha256": FILE_SHA,
        "matching_executable_sha256": CODE_SHA, "defaults": defaults,
        "sources": {"github_pinned": PIN, "fmz_publisher": FMZ_PAGE,
                    "historical_book_docs": "https://docs.tardis.dev/historical-data-details/binance-futures",
                    "fmz_virtual_guard": "https://www.fmz.com/user-guide/backtesting-system/overview-and-starting-a-backtest",
                    "fmz_account_json": "https://www.fmz.com/syntax-guide/fun/market/exchange.getrawjson"},
        "installed_requests_version": requests.__version__, "source_guard_diagnostics": native,
        "publisher_research_comparison": reference, "historical_market_diagnostic": data,
        "remaining_scope": "A BTC/ETH execution configuration independently published for this exact strategy, source-supported final lifecycle and archived position/order and fee inputs. The examined 19-asset configuration remains an altcoin research case.",
    }
    saved = (json.dumps(report, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    target = args.folder / REPORT
    if args.write:
        target.write_bytes(saved)
    else:
        assert target.read_bytes() == saved
    print("Verified #4426", data["rows"], "quotes,", data["polls"], "decisions,", data["captured_candidate_count"], "intents. SHA-256", sha(saved))


if __name__ == "__main__":
    main()
