"""Run exact FMZ #4629 offline guards and a full-basket quote diagnostic."""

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
from urllib.parse import parse_qs

from bs4 import BeautifulSoup
import pandas
import requests

from collect_index4629 import END_US, FILE_SHA, FMZ_URL, GIT_BLOB, REV, SOURCE_URL, START_US, SYMBOLS, sha


REPORT = "fmz-native-round74-4629-index-hedge.json"
MANIFEST_SHA = "7dd2ca206d65efa478bdd99d0a5f98181f96c1a27a9d43e86363aea2a3c44ad9"
CODE_SHA = "eb429c868590b130a968bfde09e3b32552a9f9405a64b48ea7d2c97031e53484"


def source(folder):
    raw = (folder / "4629.md").read_bytes()
    assert sha(raw) == FILE_SHA
    assert hashlib.sha1(f"blob {len(raw)}\x00".encode() + raw).hexdigest() == GIT_BLOB
    content = raw.decode("utf-8")
    code = re.search(r"``` python\s+([\s\S]+?)\n```", content).group(1).strip()
    assert sha(code.encode()) == CODE_SHA
    f = BeautifulSoup((folder / "fmz-322094.html").read_bytes(), "html.parser")
    texts = [pre.get_text().strip() for pre in f.select("pre") if "WinRateData" in pre.get_text()]
    assert texts == [code], "FMZ and GitHub executable content diverged"
    table = re.findall(r"^\|([A-Za-z]+)\|([^|]+)\|[^|]+\|$", content, re.M)
    defaults = {
        k: v if k == "TradeSymbols" else v.lower() == "true" if v.lower() in ("true", "false") else int(v)
        for k, v in table if k != "Argument"
    }
    assert defaults["TradeSymbols"].split(",") == list(SYMBOLS) and not defaults["MockTrading"]
    mods = ast.parse(code)
    imports = [alias.name for item in mods.body if isinstance(item, ast.Import) for alias in item.names]
    assert imports == ["time", "requests", "math", "pandas"]
    assert not any(isinstance(node, ast.Name) and node.id == "pd" for node in ast.walk(mods))
    return compile(code, "4629.md:python", "exec"), defaults, imports


def trunc(value, places=0):
    return float(Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_DOWN))


class Runtime:
    """An isolated captured-call adapter. It has no network or account implementation."""

    def __init__(self, code, defaults, *, virtual=False, mock=None):
        self.code, self.defaults = code, defaults
        self.logs, self.get_calls, self.private_calls, self.sent_order_intents = [], [], [], []
        self.state, self.time = {}, START_US / 1_000_000
        self.snapshot = {}
        self.symbol_info = [
            {"symbol": symbol + "USDT", "filters": [{"tickSize": "0.01"}, {"minQty": "0.001", "stepSize": "0.001"}]}
            for symbol in SYMBOLS
        ]
        self.scope = {
            **defaults, "__builtins__": {**vars(builtins), "__import__": self.safe_import},
            "IsVirtual": lambda: virtual, "Log": lambda *args: self.logs.append(args),
            "exchange": SimpleNamespace(GetName=lambda: self.capture("GetName", "Futures_Binance"),
                                        GetLabel=lambda: "offline-fixture",
                                        Go=self.record_order_intent,
                                        Log=lambda *args: self.private_calls.append("Log")),
            "Sleep": lambda duration: self.logs.append(("Sleep", duration)), "_N": trunc, "_G": self.get_set,
            "LOG_TYPE_BUY": "BUY", "LOG_TYPE_SELL": "SELL",
        }
        if mock is not None:
            self.scope["MockTrading"] = mock

    def capture(self, function, value):
        self.private_calls.append(function)
        return value

    def add_call(self, url):
        allowed = {
            "https://fapi.binance.com/fapi/v1/exchangeInfo": {"symbols": self.symbol_info},
            "https://fapi.binance.com/fapi/v1/ticker/bookTicker": list(self.snapshot.values()),
        }
        self.get_calls.append(url)
        return SimpleNamespace(json=lambda: allowed[url])

    def safe_import(self, name, *_args, **_kwargs):
        return {"time": SimpleNamespace(time=lambda: self.time), "math": math,
                "requests": SimpleNamespace(get=self.add_call), "pandas": pandas}[name]

    def get_set(self, key, *values):
        if values:
            self.state[key] = values[0]
        return self.state.get(key)

    def record_order_intent(self, mode, api, method, route, params):
        assert (mode, api, method, route) == ("IO", "api", "POST", "/fapi/v1/order")
        self.sent_order_intents.append({k: v[0] for k, v in parse_qs(params).items()})
        return SimpleNamespace(wait=lambda: None)

    def load(self):
        exec(self.code, self.scope)  # SHA-pinned source uses isolated adapters above.

    def init(self):
        self.load()
        self.call("init")

    def call(self, name, *args):
        return self.scope[name](*args)


def captured_quotes(folder):
    manifest = (folder / "archive-quotes-manifest.json").read_bytes()
    assert sha(manifest) == MANIFEST_SHA
    receipts = json.loads(manifest)
    assert set(receipts) == set(SYMBOLS)
    records, clocks = {}, {}
    for symbol in SYMBOLS:
        data = (folder / f"{symbol}.csv").read_bytes()
        assert sha(data) == receipts[symbol]["bounded_slice_sha256"]
        records[symbol] = rows = list(csv.DictReader(io.StringIO(data.decode())))
        assert len(rows) == receipts[symbol]["rows"]
        assert all(Decimal(r["ask_price"]) > Decimal(r["bid_price"]) > 0 for r in rows)
        clocks[symbol] = times = [int(row["local_timestamp"]) for row in rows]
        assert START_US <= times[0] < START_US + 5_000_000 and times[-1] <= END_US
        assert times == sorted(times)
    return receipts, records, clocks


def capture_snapshot(records, clocks, now):
    snapshot, age = {}, {}
    for symbol in SYMBOLS:
        index = bisect_right(clocks[symbol], now) - 1
        assert index >= 0
        row = records[symbol][index]
        snapshot[symbol] = {"symbol": row["symbol"], "bidPrice": row["bid_price"], "askPrice": row["ask_price"],
                            "bidQty": row["bid_amount"], "askQty": row["ask_amount"]}
        age[symbol] = now - clocks[symbol][index]
    return snapshot, age


def guards(code, defaults, initial_snapshot):
    native = Runtime(code, defaults, virtual=True)
    try:
        native.load()
    except SystemExit:
        assert len(native.logs) == 1
    else:
        raise AssertionError("native backtest mode must stop during module load")
    assert not native.get_calls and not native.private_calls and not native.sent_order_intents

    mock = Runtime(code, defaults, mock=True)
    mock.init()
    mock.snapshot = initial_snapshot
    mock.call("UpdateAccount")
    mock.call("UpdateTick")
    mock.call("Process")
    assert "InitPrice" not in mock.state and mock.scope["Index"] == 1
    assert mock.scope["assets"]["USDT"]["update_time"] == 0
    assert all(mock.scope["assets"][s]["btc_diff"] == 0 for s in SYMBOLS) and not mock.sent_order_intents

    control = Runtime(code, defaults)
    control.init()
    assets = control.scope["assets"]
    # A valid long BTC state below equity stop, using fixture-only signed-account fields.
    assets["USDT"].update(init_balance=1_000, margin_balance=700)
    assets["BTC"].update(ask_price=60001, bid_price=60000, ask_value=600.01, bid_value=600.0, amount=0.01)
    control.scope["UpdateAccount"] = lambda: None
    control.scope["UpdateTick"] = lambda: None
    control.call("StopLoss")
    assert assets["BTC"]["amount"] == 0.01 and not control.sent_order_intents

    # Source's own freshness test compares seconds with epoch milliseconds.
    assets["USDT"]["update_time"] = int((control.time - 600) * 1000)
    control.scope["IceValue"] = 100  # Only this branch fixture crosses its synthetic minimum.
    control.time += 0.125
    result = control.call("Trade", "BTC", "BUY", 100)
    assert result is builtins.id
    assert control.sent_order_intents[0]["timeInForce"] == "IOC"
    assert "." in control.sent_order_intents[0]["timestamp"]
    assert control.state["tradeNumber"] == 1 and control.state["sellNumber"] == 1 and "buyNumber" not in control.state
    return {
        "native_virtual_exit_before_inputs": True, "mock_default_is_false": not defaults["MockTrading"],
        "mock_branch_init_price_count": 0, "mock_branch_account_update_timestamp": 0, "mock_branch_orders": 0,
        "stop_fixture": {"threshold_cash": 800, "snapshot_equity": 700, "btc_size_before_and_after": 0.01, "close_intents": 0},
        "ten_minute_stale_fixture_ioc_intent": control.sent_order_intents[0],
        "none_response_still_counts_attempt": True, "buy_attempt_increments_sell_counter": True,
        "trade_return_is_python_id_function": True,
    }


def market_diagnostic(code, defaults, records, clocks):
    r = Runtime(code, defaults)
    r.init()
    intended, age, indexes, awake_ms = [], Counter(), [], []
    r.scope["Trade"] = lambda symbol, side, value: intended.append({
        "utc_time": datetime.fromtimestamp(r.time, UTC).isoformat(), "symbol": symbol, "side": side,
        "target_gap_usdt": round(value, 6), "spread": r.snapshot[symbol],
    })
    for now in range(START_US + 5_000_000, END_US + 1, defaults["Interval"] * 1_000_000):
        r.time = now / 1_000_000
        r.snapshot, age_snapshot = capture_snapshot(records, clocks, now)
        for symbol, observed_age in age_snapshot.items():
            age[symbol] = max(age[symbol], observed_age)
        previous = r.scope["UpdateBasePriceTime"]
        r.call("UpdateTick")
        indexes.append(r.scope["Index"])
        if r.scope["UpdateBasePriceTime"] != previous:
            awake_ms.append(r.scope["UpdateBasePriceTime"])
        assert len(r.state["InitPrice"]) == len(SYMBOLS)
        r.call("Process")
    assert len(indexes) == 192 and len(awake_ms) == 191
    assert all(b - a == 5000 for a, b in zip(awake_ms, awake_ms[1:]))
    assert not r.sent_order_intents
    capacity = {}
    for symbol in ("BTC", "ETH"):
        relevant = [row for row in intended if row["symbol"] == symbol]
        notionals = []
        for row in relevant:
            side = "ask" if row["side"] == "BUY" else "bid"
            quote = row["spread"]
            notionals.append(Decimal(quote[side + "Price"]) * Decimal(quote[side + "Qty"]))
        capacity[symbol] = {
            "intent_count": len(relevant),
            "minimum_displayed_crossing_liquidity_usdt": str(min(notionals)),
            "intent_clocks_with_at_least_ice_value_displayed": sum(value >= defaults["IceValue"] for value in notionals),
            "smallest_positive_displayed_base_amount": str(min(
                Decimal(row[field]) for row in records[symbol] for field in ("ask_amount", "bid_amount")
                if Decimal(row[field]) > 0
            )),
        }
    return {
        "start_with_complete_causal_bbo_utc": datetime.fromtimestamp((START_US + 5_000_000) / 1_000_000, UTC).isoformat(),
        "final_decision_utc": datetime.fromtimestamp(END_US / 1_000_000, UTC).isoformat(),
        "asof_source_clock": "Tardis local_timestamp (receipt time)", "observation_count": len(indexes),
        "source_base_price_update_interval_literal": 60,
        "source_ema_update_count_after_initialization": len(awake_ms), "min_index": min(indexes), "max_index": max(indexes),
        "max_bbo_age_us_by_symbol": dict(age),
        "intent_count_by_source_symbol": dict(Counter(row["symbol"] for row in intended)),
        "intent_count_by_source_side": dict(Counter(row["side"] for row in intended)),
        "major_symbol_liquidity_witnesses": capacity,
        "first_intents": intended[:12], "last_intents": intended[-5:],
        "intent_count": len(intended), "actual_orders": len(r.sent_order_intents),
        "adapter_scope": "Exact portfolio index and intent functions on true quotes with zero holdings for diagnostics. Market route uses arrived L1 as-of each five-second tick. Trade is a recorder strictly before order-size/trading-rule checks. Synthetic init filters only create the source dictionaries. No sizing, fills, fees, P&L or exit valuation is simulated.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, required=True)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    code, defaults, imports = source(args.folder)
    receipts, records, clocks = captured_quotes(args.folder)
    first, _ = capture_snapshot(records, clocks, START_US + 5_000_000)
    native = guards(code, defaults, first)
    diag = market_diagnostic(code, defaults, records, clocks)
    proof = {
        "coverage": [[4629, "Pending · Native backtest exits and authored equity stop cannot close",
                      f"FMZ 322094 matches pinned GitHub Python. Real 24-market USD-M quotes support 192 causal decisions with {diag['intent_count']} unfilled intent diagnostics. Native IsVirtual exits, MockTrading omits state, and the equity stop sends no exit orders. Dated original lot/margin constraints and matched portfolio lifecycle required."]],
        "results": [], "strategy_id": 4629, "publication": "2021-10-08",
        "sources": {"publisher": FMZ_URL, "github_pinned_raw": SOURCE_URL,
                    "archive_docs": "https://docs.tardis.dev/historical-data-details/binance-futures",
                    "binance_public_filter_archive_discussion": "https://github.com/binance/binance-public-data/issues/539#issuecomment-6974858141",
                    "fmz_backtest": "https://www.fmz.com/user-guide/backtesting-system/overview-and-starting-a-backtest",
                    "fmz_private_state": "https://www.fmz.com/syntax-guide/fun/market/exchange.getrawjson",
                    "fmz_entry": "https://www.fmz.com/user-guide/strategy-entry-functions"},
        "pinned_revision": REV, "pinned_document_sha256": FILE_SHA,
        "git_blob_sha1": GIT_BLOB, "published_executable_sha256": CODE_SHA, "source_imports": imports,
        "successful_local_dependency_imports": {"pandas": pandas.__version__, "requests": requests.__version__},
        "defaults": defaults, "guard_diagnostics": native, "archive_manifest_sha256": MANIFEST_SHA,
        "archive_quote_rows_total": sum(receipt["rows"] for receipt in receipts.values()),
        "historical_tape": receipts, "market_intent_diagnostic": diag,
        "liquidity_scope": "The displayed BBO witness is from the causal decision clock. It cannot establish live entry/exit fills or historical order minimums. The replay still needs original filters, matched signed-account state, fills, and a publisher-supported close rule for scoring.",
    }
    data = (json.dumps(proof, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    if args.write:
        (args.folder / REPORT).write_bytes(data)
    else:
        assert (args.folder / REPORT).read_bytes() == data
    print("Verified", proof["archive_quote_rows_total"], "quote rows across", len(SYMBOLS), "markets,",
          diag["intent_count"], "diagnostic intents. SHA256", sha(data))


if __name__ == "__main__":
    main()
