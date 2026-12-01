"""Reproduce Hummingbot V1 Hedge decisions with publisher fixture balances."""

import argparse
import ast
import asyncio
import builtins
import csv
import gzip
import hashlib
import json
import logging
import math
import re
import textwrap
import typing
import unittest
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pydantic
import yaml

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
DAY = 1793491200
MICROS = 1_000_000
PAIR = "BTC-USDT"
REPORT = "nonpine-round66-hummingbot-hedge-5994.json"
STRATEGY_PATH = "hummingbot/strategy/hedge/"
TEST_PATH = "test/hummingbot/strategy/hedge/"
SOURCES = {
    "start.py": (
        STRATEGY_PATH + "start.py",
        "dd18b885369ec38bb145c8d224edfb86ca8f809d79865f70627f0c01a97261ac",
    ),
    "hedge.py": (
        STRATEGY_PATH + "hedge.py",
        "4762efd08d224c71e7495459d4e15c52d637f4ab65f0a6a7dc84515b23ed77b5",
    ),
    "hedge_config_map_pydantic.py": (
        STRATEGY_PATH + "hedge_config_map_pydantic.py",
        "dcc449ca7ade9ed2e166306f518fe0f10789a54aecf0204d76bf772a86a61509",
    ),
    "test_config.yml": (
        TEST_PATH + "test_config.yml",
        "4ac2a8941f79b612c69163f75330eee9ad210da16bf4aa2f51e6793e7ad4a0bb",
    ),
    "test_hedge.py": (
        TEST_PATH + "test_hedge.py",
        "37e4c7427f3cea904d35f83a5c5f0520152224b8f1c337f647d7252624ecaab3",
    ),
    "mock_perp_connector.py": (
        "test/mock/mock_perp_connector.py",
        "1214f1337b17cba10883d094682efa6bc165a4eac10148d69411f13cc8f3c768",
    ),
    "mock_paper_exchange.pyx": (
        "hummingbot/connector/test_support/mock_paper_exchange.pyx",
        "c55fcbdd87c727386599f101a7dc9579bb5733880c752480126077ea61c3919c",
    ),
    "market_trading_pair_tuple.py": (
        "hummingbot/strategy/market_trading_pair_tuple.py",
        "3b4567defd1847e7a7a11b5dc4cbe8dbc4d6b97d55db8f080cb5551471a4219b",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "strategy_config_data_types.py": (
        "hummingbot/client/config/strategy_config_data_types.py",
        "b3f6fb8dc007f4e48aec3060bccce8c705da072cffae9987060f3767723c3d57",
    ),
    "config_validators.py": (
        "hummingbot/client/config/config_validators.py",
        "1d1886a6dc74cd238da9f3eaa222ae09dd78a393c17cbd5e21154808bf034408",
    ),
    "strategy_utils.py": (
        "hummingbot/strategy/utils.py",
        "75bb29dcabfeae0eade421b7fb348c68ffc427d52a107d49efbeec586f76720a",
    ),
    "position.py": (
        "hummingbot/connector/derivative/position.py",
        "c729c589757443a873e52b200276017831570ec36f869e097244ef1796de11f7",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "binance_perpetual_constants.py": (
        "hummingbot/connector/derivative/binance_perpetual/binance_perpetual_constants.py",
        "87b01351593360da9d61ccc97cad94b781949d6332c8b371693d105b1e38d100",
    ),
    "binance_perpetual_derivative.py": (
        "hummingbot/connector/derivative/binance_perpetual/binance_perpetual_derivative.py",
        "38aa4dd903f184c1cfeeb2c43114964494975d45cd77b383a7bab9b391876edd",
    ),
}
MARKET = {
    "kucoin": (
        "kucoin-quotes.csv.gz",
        "kucoin",
        "BTC-USDT",
        "83b8411b681d4d3d68e998e0fd46a0f7b5dc4d85caff314ede209fad613ae7d5",
    ),
    "binance": (
        "binance-spot-quotes.csv.gz",
        "binance",
        "BTCUSDT",
        "9ce90899c3c354c6dadaf0bb6410a041f3c56cc8cff6c5669c34ac5fc1f072f6",
    ),
    "binance_perpetual": (
        "binance-futures-quotes.csv.gz",
        "binance-futures",
        "BTCUSDT",
        "d06e2c9e412b2de4b38c1880a515a7cf85a9aea4c02966fa5f900762e155788b",
    ),
}
RULES = (
    "binance-futures-rules-20261031.json",
    "https://web.archive.org/web/20261031014945id_/https://fapi.binance.com/fapi/v1/exchangeInfo",
    "eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1",
)
NAMES = ("kucoin", "binance", "binance_perpetual", "bybit_perpetual_testnet")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(path, expected):
    raw = path.read_bytes()
    assert sha(raw) == expected, path.name
    return raw


def utc(second):
    return datetime.fromtimestamp(second, UTC).isoformat()


def element(block, name):
    return next(
        node
        for node in block
        if getattr(node, "name", None) == name
        or (
            isinstance(node, ast.Assign)
            and any(getattr(x, "id", None) == name for x in node.targets)
        )
    )


def bind(nodes, filename, env):
    import __future__

    exec(  # noqa: S102 - immutable public source compiled with an offline host.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        env,
    )


class ExchangeInfo:
    @staticmethod
    def get_connector_settings():
        return NAMES

    @staticmethod
    def get_derivative_names():
        return {"binance_perpetual", "bybit_perpetual_testnet"}


class NetworkStatus(Enum):
    CONNECTED = "CONNECTED"
    NOT_CONNECTED = "NOT_CONNECTED"


class OrderCandidate(SimpleNamespace):
    position_close = False


class PerpetualOrderCandidate(OrderCandidate):
    pass


class BudgetFixture:
    """Expose the requested candidate without assuming trading account receipts."""

    @staticmethod
    def adjust_candidate(order, *, all_or_none):
        assert all_or_none is False
        return order


class Market:
    def __init__(self, name, fee_schema=None):
        self.name = name
        self.fee_schema = fee_schema
        self.ready = True
        self.network_status = NetworkStatus.CONNECTED
        self.balances = {}
        self._account_positions = {}
        self._leverage = {}
        self.mode_calls = []
        self.leverage_calls = []
        self.cancel_calls = []
        self.budget_checker = BudgetFixture()
        self.mid = Decimal(100)
        self.tick = Decimal("0.1")
        self.step = Decimal("0.001")

    @property
    def account_positions(self):
        return self._account_positions

    def set_balanced_order_book(self, **details):
        self.mid = Decimal(details["mid_price"])

    def set_balance(self, asset, value):
        self.balances[asset] = Decimal(str(value))

    def get_balance(self, asset):
        return self.balances.get(asset, Decimal(0))

    def get_mid_price(self, pair):
        assert pair == PAIR
        return self.mid

    def set_leverage(self, pair, leverage):
        self.leverage_calls.append([pair, leverage])
        self._leverage[pair] = leverage

    def get_leverage(self, pair):
        return self._leverage[pair]

    def set_position_mode(self, mode):
        self.mode_calls.append(mode.name)

    def cancel(self, pair, order_id):
        self.cancel_calls.append([pair, order_id])

    def c_get_order_price_quantum(self, pair, value):
        assert pair == PAIR
        return self.tick

    def c_get_order_size_quantum(self, pair, value):
        assert pair == PAIR
        return self.step


class StrategyPyBase:
    def __init__(self):
        self.order_tracker = SimpleNamespace(
            active_limit_orders=[], start=lambda *_: None
        )
        self.current_timestamp = 0
        self.intent = []

    def add_markets(self, markets):
        self.active_markets = sorted(markets, key=lambda m: m.name)

    def notify_hb_app(self, msg):
        pass

    def buy_with_specific_market(self, market_pair, amount, **kwargs):
        self.intent.append((True, market_pair, amount, kwargs))

    def sell_with_specific_market(self, market_pair, amount, **kwargs):
        self.intent.append((False, market_pair, amount, kwargs))


class Clock:
    def __init__(self, *_):
        pass

    def add_iterator(self, *args):
        pass

    def backtest_til(self, *_):
        pass


def runtime(folder):
    env = {
        **globals(),
        "MAX_CONNECTOR": 5,
        "AllConnectorSettings": ExchangeInfo,
        "BaseModel": pydantic.BaseModel,
        "ConfigDict": pydantic.ConfigDict,
        "Field": pydantic.Field,
        "field_validator": pydantic.field_validator,
        "Union": typing.Union,
        "Dict": dict,
        "List": list,
        "Literal": typing.Literal,
        "NamedTuple": typing.NamedTuple,
        "ExchangeBase": Market,
        "math": math,
        "unittest": unittest,
        "ClientConfigAdapter": lambda x: x,
        "ClientConfigMap": object,
        "ClockMode": SimpleNamespace(BACKTEST="BACKTEST"),
        "s_decimal_NaN": Decimal("nan"),
    }
    trees, source = {}, {}
    for name, (_, digest) in SOURCES.items():
        source[name] = checked(folder / name, digest)
        if name.endswith(".py"):
            trees[name] = ast.parse(source[name], filename=name)

    def apply(file, *names, parent=None):
        items = trees[file].body
        if parent is not None:
            items = element(items, parent).body
        bind([element(items, name) for name in names], file, env)

    apply(
        "trade_common.py",
        "OrderType",
        "TradeType",
        "PositionMode",
        "PositionSide",
        "PositionAction",
    )
    apply("client_config.py", "ClientConfigEnum")
    base = element(
        element(trees["client_config.py"].body, "BaseClientModel").body, "model_config"
    )
    bind(
        [
            ast.fix_missing_locations(
                ast.ClassDef(
                    name="BaseClientModel",
                    bases=[ast.Name(id="BaseModel", ctx=ast.Load())],
                    keywords=[],
                    body=[base],
                    decorator_list=[],
                    type_params=[],
                )
            )
        ],
        "client_config.py",
        env,
    )

    validator_file = "config_validators.py"

    # The real app strategy registry allows exactly this pinned strategy name in this harness.
    def import_registry(name, *args, **kwargs):
        if name == "hummingbot.client.settings":
            return SimpleNamespace(STRATEGIES=["hedge"])
        return builtins.__import__(name, *args, **kwargs)

    env["__builtins__"] = {**vars(builtins), "__import__": import_registry}
    apply(validator_file, "validate_bool", "validate_strategy")
    apply("strategy_config_data_types.py", "BaseStrategyConfigMap")
    apply(
        "hedge_config_map_pydantic.py",
        "ExchangeEnum",
        "get_field",
        "MAX_CONNECTOR",
        "EmptyMarketConfigMap",
        "MarketConfigMap",
        "market_config_map",
        "HedgeConfigMap",
    )
    for cls in ("EmptyMarketConfigMap", "MarketConfigMap", "HedgeConfigMap"):
        env[cls].model_rebuild(_types_namespace=env)
    apply("position.py", "Position")
    apply("market_trading_pair_tuple.py", "MarketTradingPairTuple")
    apply("strategy_utils.py", "order_age")
    apply("hedge.py", "hedge_logger", "HedgeStrategy")
    apply("start.py", "start")
    mock_prop = element(
        element(trees["mock_perp_connector.py"].body, "MockPerpConnector").body, "name"
    )
    bind([mock_prop], "mock_perp_connector.py", env)
    mock_name = env["name"].fget(None)
    assert (
        mock_name == "mock_perp_connector"
        and mock_name not in ExchangeInfo.get_derivative_names()
    )
    mock_paper = re.search(
        r"^    def name\(self\) -> str:\n        return [\"']([^\"']+)",
        source["mock_paper_exchange.pyx"].decode(),
        re.MULTILINE,
    ).group(1)
    assert mock_paper not in ExchangeInfo.get_derivative_names()
    env["MockPaperExchange"] = lambda: Market(mock_paper)
    env["MockPerpConnector"] = lambda **kwargs: Market(mock_name, fee_schema=kwargs)
    apply("test_hedge.py", "HedgeConfigMapPydanticTest")
    real_name = element(
        element(
            trees["binance_perpetual_derivative.py"].body, "BinancePerpetualDerivative"
        ).body,
        "name",
    )
    apply("binance_perpetual_constants.py", "EXCHANGE_NAME")
    env["CONSTANTS"] = SimpleNamespace(EXCHANGE_NAME=env["EXCHANGE_NAME"])
    bind([real_name], "binance_perpetual_derivative.py", env)
    assert env["name"].fget(None) == "binance_perpetual"

    cython = source["connector_base.pyx"].decode()
    for function, parameter in (("price", "price"), ("amount", "amount")):
        name = "c_quantize_order_" + function
        match = re.search(
            r"^    cdef object " + name + r"\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
            cython,
            re.MULTILINE,
        )
        code = (
            f"def quantize_order_{function}(self, trading_pair, {parameter}):\n"
            + textwrap.indent(textwrap.dedent(match.group(1)), "    ")
        )
        bind(ast.parse(code).body, "connector_base.pyx", env)
        setattr(Market, "quantize_order_" + function, env["quantize_order_" + function])
    return env, source, trees


class App:
    def __init__(self, config):
        self.strategy_config_map = config
        self.markets, self.initializations = {}, []

    async def initialize_markets(self, initialize_markets):
        self.initializations.extend(initialize_markets)
        self.markets.update((venue, Market(venue)) for venue, _ in initialize_markets)


async def startup_checks(env, data):
    config = env["HedgeConfigMap"]
    try:
        config()
    except pydantic.ValidationError as exc:
        required = [item["loc"][0] for item in exc.errors()]
    else:
        raise AssertionError("An empty config should need the hedge venue and markets.")
    assert required == ["hedge_connector", "hedge_markets"]

    minimal = {"hedge_connector": "binance_perpetual", "hedge_markets": [PAIR]}
    disabled = {f"connector_{number}": "n" for number in range(5)}
    omitted_issues = {}
    for label, payload, expected in (
        ("optional_monitor_slots", minimal, AttributeError),
        ("hedge_offsets", minimal | disabled, TypeError),
    ):
        app = App(config(**payload))
        try:
            await env["start"](app)
        except expected as exc:
            omitted_issues[label] = {"type": type(exc).__name__, "message": str(exc)}
        else:
            raise AssertionError(label)
    assert "connector" in omitted_issues["optional_monitor_slots"]["message"]
    assert "Decimal" in omitted_issues["hedge_offsets"]["message"]

    authored = yaml.safe_load(data)
    startup_cfg = config(**authored)
    app = App(startup_cfg)
    await env["start"](app)
    assert app.initializations == [
        ("bybit_perpetual_testnet", [PAIR]),
        ("binance", [PAIR]),
    ]
    assert startup_cfg.enable_auto_set_position_mode is False
    assert app.strategy._enable_auto_set_position_mode is True
    app.strategy.start(None, DAY)
    mocked_perp = app.markets["bybit_perpetual_testnet"]
    assert mocked_perp.mode_calls == ["ONEWAY"] and mocked_perp.leverage_calls == [
        [PAIR, 1]
    ]
    return {
        "missing_required_settings": required,
        "omitted_pydantic_defaults_startup": omitted_issues,
        "authored_test_config_yml": authored,
        "yaml_has_published_inventory_amounts": False,
        "config_flag_auto_set_position_mode": startup_cfg.enable_auto_set_position_mode,
        "strategy_flag_after_original_start_adapter": app.strategy._enable_auto_set_position_mode,
        "intercepted_exchange_leverage_calls": mocked_perp.leverage_calls,
        "intercepted_exchange_mode_calls": mocked_perp.mode_calls,
    }


def test_fixture(env):
    case = env["HedgeConfigMapPydanticTest"]()
    case.setUp()
    return case


def from_fixture(env, case, value_mode, real_names=False):
    funds = case.markets
    if real_names:
        for identifier, market in funds.items():
            market.name = identifier
    case.config_map.value_mode = value_mode
    pairs = case.market_trading_pairs
    strategy = env["HedgeStrategy"](
        case.config_map,
        [pairs["binance_perpetual"]],
        [pairs["kucoin"], pairs["binance"]],
        case.offsets,
    )
    return strategy


def price_signal(strategy, value_mode):
    if value_mode:
        return strategy.get_hedge_direction_and_value()
    return strategy.get_hedge_direction_and_amount_by_asset(
        strategy._hedge_market_pairs[0], strategy._market_pairs
    )


def original_fixture_checks(env):
    exact = test_fixture(env)
    exact.test_offsets()  # Original publisher assertions end to end for the chosen test.
    case = test_fixture(env)
    policy = case.config_map
    funds = case.markets["binance_perpetual"]
    assert case.start_timestamp == 1546300800
    assert funds.account_positions[PAIR].amount == Decimal(-1)
    assert case.markets["kucoin"].get_balance("BTC") == Decimal(1)
    assert case.markets["binance"].get_balance("BTC") == Decimal("0.5")
    assert funds.get_balance("USDT") == Decimal(100000)
    mock = from_fixture(env, case, True)
    assert not mock.is_derivative(case.market_trading_pairs["binance_perpetual"])
    assert price_signal(mock, True) == (False, Decimal(150))
    assert price_signal(mock, False) == (False, Decimal("1.5"))
    actual = from_fixture(env, case, True, real_names=True)
    assert actual.is_derivative(case.market_trading_pairs["binance_perpetual"])
    assert price_signal(actual, True) == (False, Decimal(50))
    assert price_signal(actual, False) == (False, Decimal("0.5"))
    actual.start(None, DAY)
    actual.current_timestamp = DAY + 59
    actual.tick(DAY + 59)
    assert not actual.intent
    actual.order_tracker.active_limit_orders = [
        (
            funds,
            SimpleNamespace(
                creation_timestamp=(DAY + 60) * MICROS,
                is_buy=False,
                quantity=Decimal("0.5"),
                trading_pair=PAIR,
                price=Decimal(98),
                client_order_id="fixture-only",
            ),
        )
    ]
    actual.current_timestamp = DAY + 64
    actual.tick(DAY + 64)
    assert not funds.cancel_calls and not actual.intent
    actual.current_timestamp = DAY + 65
    actual.tick(DAY + 65)
    assert funds.cancel_calls == [[PAIR, "fixture-only"]] and not actual.intent
    return {
        "original_test_offsets_assertions": "pass in source-bound mock host",
        "clock_start": utc(case.start_timestamp),
        "simulated_equal_book_mid_usdt": "100",
        "portfolio": {
            "kucoin_spot_btc": "1",
            "binance_spot_btc": "0.5",
            "binance_perpetual_position_btc": "-1",
            "binance_perpetual_position_type": "BOTH in ONEWAY mode",
            "binance_perpetual_fixture_collateral_usdt": "100000",
            "binance_perpetual_fixture_entry_price_usdt": "95",
        },
        "hedge_ratio": str(policy.hedge_ratio),
        "interval_seconds": policy.hedge_interval,
        "price_buffer_fraction": str(policy.slippage),
        "leverage_setting": policy.hedge_leverage,
        "default_internal_active_order_age_seconds": actual._max_order_age,
        "mock_hedge_connector_name": "mock_perp_connector",
        "mock_value_signal_usdt_sell": "150",
        "recognized_derivative_value_signal_usdt_sell": "50",
        "mock_amount_signal_btc_sell_with_zero_offsets": "1.5",
        "recognized_derivative_amount_signal_btc_sell": "0.5",
        "cancel_at_five_seconds_then_skip_current_tick": True,
    }


def venue_rules(path):
    name, url, digest = RULES
    data = json.loads(checked(path / name, digest))
    item = next(row for row in data["symbols"] if row["symbol"] == "BTCUSDT")
    assert item["contractType"] == "PERPETUAL" and item["status"] == "TRADING"
    assert data["serverTime"] / 1000 < DAY
    filters = {f["filterType"]: f for f in item["filters"]}
    return {
        "url": url,
        "sha256": digest,
        "server_time": utc(data["serverTime"] / 1000),
        "captured_at": "2026-10-31T01:49:45+00:00",
        "symbol": "BTCUSDT",
        "min_notional": filters["MIN_NOTIONAL"]["notional"],
        "price_tick": filters["PRICE_FILTER"]["tickSize"],
        "lot_step": filters["LOT_SIZE"]["stepSize"],
        "min_qty": filters["LOT_SIZE"]["minQty"],
    }


def quotes(folder, ident):
    name, venue, symbol, digest = MARKET[ident]
    path = folder / name
    checked(path, digest)
    with gzip.open(path, "rt", encoding="ascii", newline="") as data:
        last = 0
        for row in csv.DictReader(data):
            assert row["exchange"] == venue and row["symbol"] == symbol
            at, received = int(row["timestamp"]), int(row["local_timestamp"])
            assert at <= received and last <= received
            last = received
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            bid_size, ask_size = Decimal(row["bid_amount"]), Decimal(row["ask_amount"])
            assert 0 < bid <= ask and min(bid_size, ask_size) > 0
            yield received, bid, ask, bid_size, ask_size


def market_replay(env, folder, rule):
    case = test_fixture(env)
    strategies = {
        "value": from_fixture(env, case, True, real_names=True),
        "amount": from_fixture(env, case, False, real_names=True),
    }
    futures = case.markets["binance_perpetual"]
    futures.tick = Decimal(rule["price_tick"])
    futures.step = Decimal(rule["lot_step"])
    samples = {venue: quotes(folder, venue) for venue in MARKET}
    following = {venue: next(stream) for venue, stream in samples.items()}
    latest = {}
    rows, quote_counts, ages = {}, Counter(), Counter()
    totals = {mode: Counter() for mode in strategies}
    bounds = {mode: {} for mode in strategies}
    witnesses = {mode: {} for mode in strategies}
    for strategy in strategies.values():
        strategy.start(None, DAY)
    for tick in range(DAY + 60, DAY + 86400, 60):
        for venue, stream in samples.items():
            while following[venue] and following[venue][0] <= tick * MICROS:
                latest[venue] = following[venue]
                quote_counts[venue] += 1
                following[venue] = next(stream, None)
            recv, bid, ask, bid_size, ask_size = latest[venue]
            assert recv <= tick * MICROS
            ages[venue] = max(ages[venue], tick * MICROS - recv)
            case.markets[venue].mid = (bid + ask) / 2
            rows[venue] = {
                "local_time": utc(recv / MICROS),
                "bid": str(bid),
                "ask": str(ask),
                "bid_size": str(bid_size),
                "ask_size": str(ask_size),
                "mid": str(case.markets[venue].mid),
            }

        for mode, strategy in strategies.items():
            strategy.intent.clear()
            strategy.current_timestamp = tick
            direction, exposure = price_signal(strategy, mode == "value")
            expected_exposure = (
                case.markets["kucoin"].mid
                + Decimal("0.5") * case.markets["binance"].mid
                - futures.mid
            )
            assert exposure == (
                expected_exposure if mode == "value" else Decimal("0.5")
            )
            strategy.tick(tick)
            [(is_buy, pair, amount, params)] = strategy.intent
            assert direction == is_buy is False
            assert pair.trading_pair == PAIR and pair.market is futures
            order_price = params["price"]
            assert (
                params["order_type"].name == "LIMIT"
                and params["position_action"].name == "OPEN"
            )
            price = futures.quantize_order_price(PAIR, order_price)
            amount_q = futures.quantize_order_amount(PAIR, amount)
            unrounded = exposure / futures.mid if mode == "value" else exposure
            assert amount_q <= unrounded
            expected_price = futures.mid * Decimal("0.98")
            assert price == expected_price // futures.tick * futures.tick
            assert amount_q >= Decimal(rule["min_qty"]) and price * amount_q >= Decimal(
                rule["min_notional"]
            )
            if mode == "amount":
                assert amount_q == Decimal("0.5")
            _, hedge_bid, _, hedge_bid_size, _ = latest["binance_perpetual"]
            totals[mode]["proposed"] += 1
            totals[mode]["sell"] += 1
            totals[mode]["limit_crossed_public_best_bid"] += int(price <= hedge_bid)
            totals[mode]["crossed_public_best_bid_and_size_sufficient"] += int(
                price <= hedge_bid and hedge_bid_size >= amount_q
            )
            for key, value in (
                (
                    "signed_quote_exposure_usdt",
                    exposure if mode == "value" else exposure * futures.mid,
                ),
                ("amount_btc", amount_q),
                ("rounded_limit_usdt", price),
            ):
                lo, hi = bounds[mode].get(key, (value, value))
                bounds[mode][key] = min(lo, value), max(hi, value)
            rec = {
                "decision_utc": utc(tick),
                "quote_books": dict(rows),
                "side": "SELL",
                "amount_btc": str(amount_q),
                "rounded_limit_usdt": str(price),
                "unrounded_order_amount_btc": str(unrounded),
                "observed_top_bid_covers_qty": hedge_bid_size >= amount_q,
            }
            witnesses[mode].setdefault("first", rec)
            witnesses[mode]["last"] = rec

    assert all(result["proposed"] == 1439 for result in totals.values())
    return {
        "quote_rows_consumed_through_235900_utc": quote_counts,
        "maximum_age_of_reference_in_microseconds": ages,
        "decision_totals_by_mode": totals,
        "decision_bounds_by_mode": {
            mode: {
                name: {"min": str(lo), "max": str(hi)}
                for name, (lo, hi) in info.items()
            }
            for mode, info in bounds.items()
        },
        "first_last_witnesses": witnesses,
    }


async def report(folder):
    env, source, trees = runtime(folder)
    published = original_fixture_checks(env)
    startup = await startup_checks(env, source["test_config.yml"])
    rule = venue_rules(folder)
    replay = market_replay(env, folder, rule)
    return {
        "coverage": [
            [
                5994,
                "Pending · author inventory fixture tested on three causal BTC books",
                "The exact native test treats its mock perpetual as spot and omits the seeded short. Actual named-connector logic on the same mock inventory and real Binance/KuCoin books yielded 1,439 independent BTC hedge intents for each mode. The separately published Bybit testnet YAML lacks inventory; original startup omits its auto-mode flag. Published deployment, real portfolio path, costs and return metrics remain unavailable.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "pinned_commit_utc": "2026-11-18T13:29:45Z",
        "source_files": {
            name: {"url": GITHUB + where, "sha256": digest}
            for name, (where, digest) in SOURCES.items()
        },
        "book_files": {
            name: {
                "url": f"https://datasets.tardis.dev/v1/{venue}/quotes/2026/11/01/{symbol}.csv.gz",
                "sha256": digest,
            }
            for name, venue, symbol, digest in MARKET.values()
        },
        "external_sources": {
            "hummingbot_manual": "https://hummingbot.org/strategies/v1-strategies/hedge/",
            "publisher_revamp_pr": "https://github.com/hummingbot/hummingbot/pull/5628",
            "binance_perpetual_launch_description": "https://www.binance.com/en/blog/all/421499824684900979",
            "kucoin_archive_instruments": "https://docs.tardis.dev/historical-data-details/kucoin",
            "quote_schema": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
        },
        "exact_source_lines": {
            "startup": element(trees["start.py"].body, "start").lineno,
            "value": element(
                element(trees["hedge.py"].body, "HedgeStrategy").body,
                "get_hedge_direction_and_value",
            ).lineno,
            "amount": element(
                element(trees["hedge.py"].body, "HedgeStrategy").body,
                "get_hedge_direction_and_amount_by_asset",
            ).lineno,
            "test_fixture": element(
                element(trees["test_hedge.py"].body, "HedgeConfigMapPydanticTest").body,
                "setUp",
            ).lineno,
        },
        "public_test_fixture": published,
        "startup_protocol": startup,
        "venue_precision_witness": {"filename": RULES[0], **rule},
        "causal_book_replay": replay,
        "limitations": {
            "market_date": "2026-11-01, 00:01:00 to 23:59:00 UTC at publisher's 60-second interval. The Nov 18 pinned source revision was applied retrospectively. Quotes use archive local receipt times and no forward values.",
            "capital_and_order_protocol": "Held quantities are the official unit test's constant inputs, never account receipts. Each timestamp re-evaluates the unchanged portfolio and no active orders, so proposed orders do not compound. The market host routes candidates through the exact strategy's budget interface with a pass-through fixture; leverage is a test input. Touching a displayed bid on a causal snapshot is price evidence only, with no matching, fee or funding inference.",
            "metadata": "The exact day metadata was unavailable. Futures tick/lot/minimum rules use the original reference endpoint preserved by Wayback on 2026-10-31. The archived serverTime predates the capture and market window.",
            "authored_test_clock": "The unit test begins 2019-01-01 with an artificial $100 BTC mid. Binance says its first BTC perpetual product launched September 2019. The unit-test date cannot be a dated venue-execution sample. The published configuration YAML uses Bybit testnet, supplies no inventory, and is not substituted with Binance mainnet history.",
            "eth_missing": "The publisher describes an illustrative proxy short on ETH against a random-token basket. The catalogue lacks a dated ETH venue, input portfolio and its quantities or cash-flow and funding history. The independently verified three-venue BTC fixture does not establish the ETH portfolio.",
        },
        "runtime": {
            "pydantic": pydantic.__version__,
            "pyyaml": yaml.__version__,
            "pandas": pd.__version__,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    evidence = asyncio.run(report(args.inputs))
    raw = (json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode()
    outfile = ROOT / REPORT
    if args.build:
        outfile.write_bytes(raw)
    else:
        assert outfile.read_bytes() == raw
    print(outfile.name, sha(raw))
    print(evidence["causal_book_replay"]["decision_totals_by_mode"])


if __name__ == "__main__":
    main()
