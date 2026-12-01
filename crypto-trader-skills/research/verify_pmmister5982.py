"""Verify PMMister's source-defined opening admission on public spot history."""

import argparse
import ast
import asyncio
import csv
import gzip
import hashlib
import json
import re
import textwrap
import typing
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from logging import getLogger
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pydantic
from pydantic_core.core_schema import ValidationInfo

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
REPORT = "nonpine-round65-hummingbot-pmmister-5982.json"
DAY = 1793491200
US = 1_000_000
ASSETS = ("BTC", "ETH")
SOURCES = {
    "pmm_mister.py": (
        "controllers/generic/pmm_mister.py",
        "aa531b172e5ee0933a3110eb399c39e5a54cbcb7503a1d9febd78bdc6d568da3",
    ),
    "utils_common.py": (
        "hummingbot/strategy_v2/utils/common.py",
        "878e6598793af9406ee6817c6950d1fbed0b2fd59aef1f44a04e3a8f45d81b00",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "position_executor.py": (
        "hummingbot/strategy_v2/executors/position_executor/position_executor.py",
        "09aef3092e616822568272e2b75181267913240398779f4cf57791cddae60c09",
    ),
    "position_data_types.py": (
        "hummingbot/strategy_v2/executors/position_executor/data_types.py",
        "54f4b904726db51de8ce7e0221f4c09e46b780aeb0b1dac15f7465fa246a563f",
    ),
    "position_executor_simulator.py": (
        "hummingbot/strategy_v2/backtesting/executors_simulator/position_executor_simulator.py",
        "3084ae202f3a5ac77b9ffa5384736874e15251789f4ef1e0a4c9bf3882a64e69",
    ),
    "controller_base.py": (
        "hummingbot/strategy_v2/controllers/controller_base.py",
        "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "binance_exchange.py": (
        "hummingbot/connector/exchange/binance/binance_exchange.py",
        "6a88ef4dfbe2dc53f3cf7f465b76454daa7626fc81822147928cb4f21e5d41f7",
    ),
    "exchange_py_base.py": (
        "hummingbot/connector/exchange_py_base.py",
        "f566952170cce7dd3305d7e5f218d32c512bba4adba52b7c2b82e021d59501e9",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
}
META = {
    "archive-20261027.json": (
        "https://web.archive.org/web/20261027043505id_/https://api.binance.com/api/v3/exchangeInfo",
        "90355786536a76470afefd3e6017f7395adda81d64f42099ac0690ec23b74e2f",
    ),
    "archive-20261116.json": (
        "https://web.archive.org/web/20261116023608id_/https://data-api.binance.vision/api/v3/exchangeInfo",
        "4bf70a6933a53f961aaf901a31f142f6d4a8b2c0f19f1a906ffb5fec1b5445a3",
    ),
}
QUOTES = {
    "BTC": "9ce90899c3c354c6dadaf0bb6410a041f3c56cc8cff6c5669c34ac5fc1f072f6",
    "ETH": "e1107e13034ea47afdb7c28327ba8d4d17f2031d9b757e31676406a4f66b6fe8",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(path, expected):
    raw = path.read_bytes()
    assert digest(raw) == expected, path.name
    return raw


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def find(block, name):
    return next(
        node
        for node in block
        if getattr(node, "name", None) == name
        or (
            isinstance(node, ast.Assign)
            and any(getattr(x, "id", None) == name for x in node.targets)
        )
        or (
            isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name
        )
    )


def bind(nodes, file, env):
    import __future__

    exec(  # noqa: S102 - read-only exact methods pinned by SHA.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            file,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        env,
    )


class CloseType(Enum):
    TIME_LIMIT = "TIME_LIMIT"
    TAKE_PROFIT = "TAKE_PROFIT"
    STOP_LOSS = "STOP_LOSS"
    TRAILING_STOP = "TRAILING_STOP"
    INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"


class ControllerBase:
    def __init__(self, config, provider):
        self.config = config
        self.market_data_provider = provider
        self.executors_info = []
        self.positions_held = []

    def logger(self):
        return getLogger("pmmister5982")


def runtime(primary, shared):
    env = {
        **globals(),
        "Field": pydantic.Field,
        "defaultdict": defaultdict,
        "ConfigDict": pydantic.ConfigDict,
        "field_validator": pydantic.field_validator,
        "BaseModel": pydantic.BaseModel,
        "ValidationInfo": ValidationInfo,
        "List": list,
        "Union": typing.Union,
        "Optional": typing.Optional,
        "ConnectorPair": SimpleNamespace,
        "CreateExecutorAction": SimpleNamespace,
        "StopExecutorAction": SimpleNamespace,
        "OrderExecutorConfig": SimpleNamespace,
        "PositionExecutorConfig": SimpleNamespace,
        "TripleBarrierConfig": SimpleNamespace,
        "TrackedOrder": SimpleNamespace,
        "ExecutorSimulation": SimpleNamespace,
        "OrderCandidate": SimpleNamespace,
        "PerpetualOrderCandidate": SimpleNamespace,
        "s_decimal_0": Decimal(0),
    }
    tree, raw = {}, {}
    for name, (_, sha) in SOURCES.items():
        path = primary / name if (primary / name).is_file() else shared / name
        raw[name] = checked(path, sha)
        if name.endswith(".py"):
            tree[name] = ast.parse(raw[name], filename=name)

    def members(file, parent, *names):
        body = find(tree[file].body, parent).body if parent else tree[file].body
        return [find(body, name) for name in names]

    def load(file, parent, *names):
        bind(members(file, parent, *names), file, env)

    load(
        "trade_common.py",
        None,
        "TradeType",
        "PositionAction",
        "PositionSide",
        "PositionMode",
        "OrderType",
        "PriceType",
    )
    load("utils_common.py", None, "parse_comma_separated_list", "parse_enum_value")
    for filename, class_name, fields, base in (
        ("client_config.py", "BaseClientModel", ("model_config",), "BaseModel"),
        (
            "controller_base.py",
            "ControllerConfigBase",
            ("model_config", "id", "total_amount_quote"),
            "BaseClientModel",
        ),
    ):
        header = ast.ClassDef(
            name=class_name,
            bases=[ast.Name(id=base, ctx=ast.Load())],
            keywords=[],
            body=members(filename, class_name, *fields),
            decorator_list=[],
            type_params=[],
        )
        bind([ast.fix_missing_locations(header)], filename, env)
    load("pmm_mister.py", None, "PMMisterConfig", "PMMister")
    env["PMMisterConfig"].model_rebuild(_types_namespace=env)
    load(
        "position_executor.py",
        "PositionExecutor",
        "place_open_order",
        "validate_sufficient_balance",
    )
    load("exchange_py_base.py", "ExchangePyBase", "_create_order")
    load("position_executor_simulator.py", "PositionExecutorSimulator", "simulate")
    # Venue Cython methods use Python Decimal operands. Port only their exact bodies
    # to Python-callable definitions, retaining identical floor and NaN behavior.
    cython = raw["connector_base.pyx"].decode()
    for name, parameters in (
        ("c_quantize_order_price", "self, trading_pair, price"),
        ("c_quantize_order_amount", "self, trading_pair, amount"),
    ):
        code = re.search(
            r"^    cdef object " + name + r"\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
            cython,
            re.MULTILINE,
        )
        function = f"def {name}({parameters}):\n" + textwrap.indent(
            textwrap.dedent(code.group(1)), "    "
        )
        bind(ast.parse(function).body, "connector_base.pyx", env)

    position_data = members(
        "position_data_types.py",
        "TripleBarrierConfig",
        "stop_loss",
        "time_limit",
        "trailing_stop",
    )
    assert [node.value.value for node in position_data] == [None, None, None]
    env["TripleBarrierConfig"] = lambda **kwargs: SimpleNamespace(
        stop_loss=None, time_limit=None, **kwargs
    )
    rules_method = members(
        "binance_exchange.py", "BinanceExchange", "_format_trading_rules"
    )[0]
    assert '["MIN_NOTIONAL", "NOTIONAL"]' in ast.unparse(rules_method).replace("'", '"')
    env["source_lines"] = {
        "allocation": members(
            "pmm_mister.py", "PMMisterConfig", "get_spreads_and_amounts_in_quote"
        )[0].lineno,
        "flat_position_gating": members(
            "pmm_mister.py", "PMMister", "_get_executable_levels"
        )[0].lineno,
        "position_executor_submission": members(
            "position_executor.py", "PositionExecutor", "place_open_order"
        )[0].lineno,
        "connector_admission": members(
            "exchange_py_base.py", "ExchangePyBase", "_create_order"
        )[0].lineno,
        "venue_filter_parser": rules_method.lineno,
        "candle_simulation": members(
            "position_executor_simulator.py", "PositionExecutorSimulator", "simulate"
        )[0].lineno,
    }
    return env


def metadata(folder):
    captures = {}
    for name, (url, sha) in META.items():
        data = json.loads(checked(folder / name, sha))
        filters = {
            row["symbol"]: {
                rule["filterType"]: rule
                for rule in row["filters"]
                if rule["filterType"] in {"PRICE_FILTER", "LOT_SIZE", "NOTIONAL"}
            }
            for row in data["symbols"]
            if row["symbol"] in {asset + "USDT" for asset in ASSETS}
            and row["status"] == "TRADING"
        }
        assert len(filters) == 2
        captures[name] = {
            "url": url,
            "sha256": sha,
            "server_time": utc(data["serverTime"] / 1000),
            "symbol_count": len(data["symbols"]),
            "filter_evidence": filters,
        }
    before, after = captures.values()
    assert before["server_time"] < utc(DAY) < after["server_time"]
    assert before["filter_evidence"] == after["filter_evidence"]
    return captures, before["filter_evidence"]


class Spot:
    def __init__(self, env, pair, filters):
        self.env = env
        self.pair = pair
        self.as_of = None
        self.mid = None
        self.failure = None
        self.submission = None
        self._order_tracker = SimpleNamespace(active_orders={})
        self._trading_rules = {
            pair: SimpleNamespace(
                min_order_size=Decimal(filters["LOT_SIZE"]["minQty"]),
                min_base_amount_increment=Decimal(filters["LOT_SIZE"]["stepSize"]),
                min_price_increment=Decimal(filters["PRICE_FILTER"]["tickSize"]),
                min_notional_size=Decimal(filters["NOTIONAL"]["minNotional"]),
            )
        }
        self.quantize_order_price = env["c_quantize_order_price"].__get__(self)
        self.quantize_order_amount = env["c_quantize_order_amount"].__get__(self)

    def get_connector(self, venue):
        assert venue == "binance"
        return self

    def initialize_rate_sources(self, pairs):
        assert len(pairs) == 1
        assert (
            pairs[0].connector_name == "binance" and pairs[0].trading_pair == self.pair
        )

    def get_price_by_type(self, venue, pair, mode):
        assert (
            venue == "binance"
            and pair == self.pair
            and mode is self.env["PriceType"].MidPrice
        )
        return self.mid

    def time(self):
        return self.as_of

    def c_get_order_size_quantum(self, trading_pair, _amount):
        return self._trading_rules[trading_pair].min_base_amount_increment

    def c_get_order_price_quantum(self, trading_pair, _price):
        return self._trading_rules[trading_pair].min_price_increment

    def start_tracking_order(self, order_id, **order):
        self._order_tracker.active_orders[order_id] = order

    def supported_order_types(self):
        return list(self.env["OrderType"])

    def _update_order_after_failure(self, order_id, trading_pair, exception):
        self.failure = self._order_tracker.active_orders.pop(order_id), str(exception)
        assert trading_pair == self.pair

    async def _place_order_and_process_update(self, *, order, **_opts):
        self.submission = order
        self._order_tracker.active_orders.clear()


class Provider:
    def __init__(self, spot):
        self.spot = spot

    def __getattr__(self, name):
        return getattr(self.spot, name)

    def quantize_order_amount(self, connector, pair, amount):
        assert connector == "binance"
        return self.spot.quantize_order_amount(pair, amount)


def book(path, pair):
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        previous = 0
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance" and row["symbol"] == pair.replace(
                "-", ""
            )
            receipt, event = int(row["local_timestamp"]), int(row["timestamp"])
            assert previous <= receipt and event <= receipt
            previous = receipt
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            assert 0 < bid <= ask
            yield receipt, bid, ask


def config(env, pair, **settings):
    return env["PMMisterConfig"](
        id="public-spot-fixture", trading_pair=pair, **settings
    )


def explicit_config(env, pair):
    return config(
        env,
        pair,
        buy_spreads="0.0005",
        sell_spreads="0.0005",
        buy_amounts_pct="1",
        sell_amounts_pct="1",
        position_side="BUY",
    )


async def proposal(ctl, spot, at, bid, ask):
    spot.as_of = at
    spot.mid = (bid + ask) / 2
    await ctl.update_processed_data()
    return ctl.determine_executor_actions()


async def admission(env, spot, data, capture_executor=False):
    assert data.side in (env["TradeType"].BUY, env["TradeType"].SELL)
    order_type = data.triple_barrier_config.open_order_type
    assert order_type is env["OrderType"].LIMIT_MAKER
    spot.failure = spot.submission = None
    if capture_executor:
        staged = {}
        data.id = "native-position-witness"

        def place_order(**order):
            staged.update(order)
            return "only-offline"

        def approve_full_candidate(venue, candidates):
            assert venue == "binance"
            return candidates

        host = SimpleNamespace(
            config=data,
            place_order=place_order,
            entry_price=data.entry_price,
            logger=lambda: getLogger("pmmister5982"),
            is_perpetual=False,
            adjust_order_candidates=approve_full_candidate,
        )
        await env["validate_sufficient_balance"](host)
        env["place_open_order"](host)
        assert staged["position_action"] is env["PositionAction"].OPEN
        assert staged["amount"] == data.amount and staged["price"] == data.entry_price
        price, amount = staged["price"], staged["amount"]
    else:
        price, amount = data.entry_price, data.amount

    await env["_create_order"](
        spot,
        data.side,
        "public-witness-local",
        data.trading_pair,
        amount,
        order_type,
        price,
    )
    if spot.failure:
        order, exception = spot.failure
        assert "is lower than minimum notional size" in exception, exception
        assert spot.submission is None
        result = "below_minimum_notional"
    else:
        order = spot.submission
        assert order
        exception = None
        result = "would_enter_submission_path"
    return {
        "side": data.side.name,
        "price_before_tick_rounding": str(price),
        "price_after_tick_rounding": str(order["price"]),
        "quantity": str(order["amount"]),
        "notional": str(order["price"] * order["amount"]),
        "admission": result,
        "connector_reason": exception,
    }


async def scan(env, asset, quotes_path, filters):
    pair = asset + "-USDT"
    ticker = quotes_path / (asset + "USDT.csv.gz")
    checked(ticker, QUOTES[asset])
    updates = book(ticker, pair)
    upcoming = next(updates)
    spot = Spot(env, pair, filters)
    runtime = env["PMMister"](explicit_config(env, pair), Provider(spot))
    sides = env["TradeType"]
    cfg = runtime.config
    assert cfg.get_spreads_and_amounts_in_quote(sides.BUY)[1] == [5]
    assert cfg.get_spreads_and_amounts_in_quote(sides.SELL)[1] == [5]
    assert cfg.total_amount_quote == 100 and cfg.portfolio_allocation == Decimal("0.1")
    assert cfg.min_skew == 1 and cfg.position_side is sides.BUY
    assert cfg.global_tp_enabled is False and cfg.global_sl_enabled is False
    latest, first, book_count, max_age = None, None, 0, 0
    result = Counter()
    min_notional, max_notional = None, Decimal(0)
    for tick in range(DAY + 1, DAY + 86400):
        while upcoming and upcoming[0] <= tick * US:
            latest = upcoming
            upcoming = next(updates, None)
            book_count += 1
        received, bid, ask = latest
        max_age = max(max_age, tick * US - received)
        actions = await proposal(runtime, spot, tick, bid, ask)
        result["control_ticks"] += 1
        [action] = actions
        executor = action.executor_config
        assert (
            executor.side is sides.BUY
            and executor.triple_barrier_config.take_profit == Decimal("0.0001")
        )
        outcome = await admission(env, spot, executor, capture_executor=first is None)
        result[outcome["admission"]] += 1
        value = Decimal(outcome["notional"])
        min_notional = value if min_notional is None else min(value, min_notional)
        max_notional = max(value, max_notional)
        if first is None:
            first = {
                "timestamp": utc(tick),
                "bid": str(bid),
                "ask": str(ask),
                **outcome,
            }

    assert result["below_minimum_notional"] == result["control_ticks"] == 86399
    assert max_notional < 5
    return {
        "first_snapshot": first,
        "decision_count": result,
        "book_updates_observed": book_count,
        "maximum_observed_quote_age_us": max_age,
        "venue_admission_minimum_usdt": "5",
        "result_minimum_notional_usdt": str(min_notional),
        "result_maximum_notional_usdt": str(max_notional),
    }


async def native_witness(env, asset, filters, first):
    pair = asset + "-USDT"
    bid, ask = Decimal(first["bid"]), Decimal(first["ask"])
    spot = Spot(env, pair, filters)
    provider = Provider(spot)
    omitted = config(env, pair)
    broken = env["PMMister"](omitted, provider)
    error = None
    try:
        await proposal(broken, spot, DAY + 1, bid, ask)
    except TypeError as exc:
        error = str(exc)
    assert error == "unsupported operand type(s) for +: 'int' and 'str'"
    assert omitted.buy_amounts_pct == "1" and omitted.sell_amounts_pct == "1"
    assert omitted.buy_spreads == "0.0005" and omitted.sell_spreads == "0.0005"
    assert omitted.position_side == "BUY"
    fixed = env["PMMister"](explicit_config(env, pair), provider)
    base = Decimal(50) / spot.mid
    fixed.positions_held = [
        SimpleNamespace(
            trading_pair=pair,
            connector_name="binance",
            amount_quote=Decimal(50),
            amount=base,
            breakeven_price=spot.mid,
            cum_fees_quote=Decimal(0),
            realized_pnl_quote=Decimal(0),
            unrealized_pnl_quote=Decimal(0),
            volume_traded_quote=Decimal(0),
        )
    ]
    actions = await proposal(fixed, spot, DAY + 1, bid, ask)
    assert len(actions) == 2
    balanced_outcomes = [
        await admission(env, spot, action.executor_config, capture_executor=True)
        for action in actions
    ]
    assert [item["side"] for item in balanced_outcomes] == ["BUY", "SELL"]
    assert all(
        item["admission"] == "below_minimum_notional" for item in balanced_outcomes
    )

    buy = actions[0].executor_config
    raw_price = float(buy.entry_price)
    ticks = [DAY + 1, DAY + 61, DAY + 121]
    hypothetical = [raw_price + 1, raw_price - 1, raw_price + 1]
    frame = pd.DataFrame({"timestamp": ticks, "close": hypothetical}, index=ticks)
    fake_fill = env["simulate"](None, frame, buy, 0.0002)
    assumed_fill = float(
        fake_fill.executor_simulation.loc[DAY + 61, "filled_amount_quote"]
    )
    assert 0 < assumed_fill < 5

    counterfactual_symbol = SimpleNamespace(**vars(buy))
    counterfactual_symbol.amount *= 2
    guard = await admission(env, spot, counterfactual_symbol)
    assert guard["admission"] == "would_enter_submission_path"
    return {
        "omitted_input_field_types": {
            field: type(getattr(omitted, field)).__name__
            for field in (
                "buy_amounts_pct",
                "sell_amounts_pct",
                "buy_spreads",
                "sell_spreads",
                "position_side",
            )
        },
        "omitted_input_first_error": {"type": "TypeError", "message": error},
        "synthetic_balanced_position_pct": "0.5",
        "balanced_first_market_snapshot": balanced_outcomes,
        "native_simulator_would_assume_subminimum_fill_quote": assumed_fill,
        "native_simulator_fixture_kind": "Isolated synthetic candle prices around the first actual public-book order limit. No fills or profit were claimed.",
        "admissible_control_witness": "Twice the authored order amount reached only the intercepted local submission function. No live orders.",
        "admissible_control_order": guard,
    }


async def build(primary, shared):
    env = runtime(primary, shared)
    captures, rules = metadata(primary)
    historical, native = {}, {}
    for asset in ASSETS:
        filters = rules[asset + "USDT"]
        historical[asset] = await scan(env, asset, shared / "quotes", filters)
        native[asset] = await native_witness(
            env, asset, filters, historical[asset]["first_snapshot"]
        )
        print(
            asset,
            historical[asset]["decision_count"],
            historical[asset]["result_maximum_notional_usdt"],
            flush=True,
        )

    return {
        "coverage": [
            [
                5982,
                "Pending · PMMister default config and Binance spot admission proven",
                "The exact controller fails when it evaluates omitted allocation weights. Explicit numeric-equivalent settings budget 5 USDT per level. All 172,798 flat-state BTC/ETH decisions using Binance books and bracketed spot filters were rejected by the original connector as below minimum notional after quantization. The candle simulator accepts a synthetic example of the same rejected order. Historical viable configuration, fills, and P&L remain unavailable.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "pinned_commit_utc": "2026-11-18T13:29:45Z",
        "pinned_source": {
            name: {"url": GITHUB + where, "sha256": sha}
            for name, (where, sha) in SOURCES.items()
        },
        "archive_filters": captures,
        "historical_quotes": {
            asset: {
                "sha256": sha,
                "url": f"https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/{asset}USDT.csv.gz",
            }
            for asset, sha in QUOTES.items()
        },
        "protocol_sources": {
            "binance_spot_filters": "https://developers.binance.com/docs/binance-spot-api-docs/filters",
            "data_quote_schema": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
            "pmm_controller_position_hold": "https://hummingbot.org/release-notes/2.5.0/#pmm-controller-and-positionsheld",
        },
        "scope": {
            "authored_spot_pair": "BTC-USDT",
            "ETH": "Same configuration with only the market changed to ETH-USDT.",
            "date": "2026-11-01T00:00:01Z to 2026-11-01T23:59:59Z, sampled each second by archive local receive time",
            "filters": "Independent complete original-wayback captures bracket the market day. Both returned BTC and ETH TRADING with identical price, quantity and NOTIONAL rule objects. Exact market-day metadata was not located. The pinned source revision is later than this sample.",
            "startup_exposure": "Full-day analysis evaluates empty controller-held positions and no successful order path. Assumed sufficient spot cash isolates admission. Native book top observations cannot establish a private exchange account, available tier, fills or allocation.",
            "amount": "100 USDT inherited portfolio value times 10% allocation, normalized across one equal weight each side, is 5 USDT per proposed level before spot price and amount rounding. The strategy does not redistribute the unused sell half when flat.",
            "parameters": {
                "spread_each_side": "0.0005",
                "min_base_pct": "0.30",
                "target_base_pct": "0.50",
                "max_base_pct": "0.70",
                "min_skew": "1",
                "take_profit": "0.0001",
                "open_order_type": "LIMIT_MAKER",
                "take_profit_order_type": "LIMIT_MAKER",
                "refresh_seconds": 30,
                "cooldown_seconds_per_side": 60,
                "position_effectivization_seconds_per_side": 120,
                "global_sl_enabled": False,
                "global_tp_enabled": False,
                "position_profit_protection": False,
                "leverage_field": 20,
                "spot_leverage_used_in_budget_candidate": False,
            },
            "method": "Pinned classes and methods were executed unchanged. Cython quantizer bodies were re-expressed as callable Python syntax with identical Decimal arithmetic. The outer host supplies quote, venue rules and local protocol callbacks. A control with doubled order amount reaches only the intercepted submission path. No credential, user ledger, actual send or fill inference.",
        },
        "source_lines": env["source_lines"],
        "causal_market_admission": historical,
        "native_controller_and_simulator_witness": native,
        "runtime": {"pandas": pd.__version__, "pydantic": pydantic.__version__},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--shared", type=Path, default=ROOT.parent / "hummingbot5983")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    data = asyncio.run(build(args.inputs, args.shared))
    result = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    path = ROOT / REPORT
    if args.build:
        path.write_bytes(result)
    else:
        assert path.read_bytes() == result
    print(path.name, digest(result))


if __name__ == "__main__":
    main()
