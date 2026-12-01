"""Execute Hummingbot's V1 perpetual market maker in isolated public-data fixtures."""

import argparse
import ast
import asyncio
import builtins
import csv
import gzip
import hashlib
import io
import json
import logging
import re
import textwrap
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from itertools import chain
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase
from zipfile import ZipFile

import yaml

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
PACKAGE = "hummingbot/strategy/perpetual_market_making/"
TEST = "test/hummingbot/strategy/perpetual_market_making/"
DAY = 1793491200
US = 1_000_000
REPORT = "nonpine-round66-hummingbot-perpetual-pmm-5996.json"
SOURCES = {
    "start.py": (
        PACKAGE + "start.py",
        "23bb1b075f349cc269603731788f2ed44ef4a80148377d364c68cf0b693a8972",
    ),
    "perpetual_market_making.py": (
        PACKAGE + "perpetual_market_making.py",
        "8386f15e58b4890f5ad0fc46c49f4992c21ad63d7997eccb25e4f065ef9c48e6",
    ),
    "perpetual_market_making_config_map.py": (
        PACKAGE + "perpetual_market_making_config_map.py",
        "d88c6578416a83a9256788d58fc89cadba7afdaccea620039fd79e1b8a5b00ae",
    ),
    "data_types.py": (
        PACKAGE + "data_types.py",
        "77138d49b5b36e51be60a145ff51d3bdd3c4a977a481594cbc70212f07971b35",
    ),
    "strategy-template.yml": (
        "hummingbot/templates/conf_perpetual_market_making_strategy_TEMPLATE.yml",
        "474fc116d3c9b4494cde9bc814f17380a4ee8214f96e7cc500a4123235f87609",
    ),
    "test_perpetual_market_making.py": (
        TEST + "test_perpetual_market_making.py",
        "5bfbe786657fd9044fc4ea3e8df330ac3d825a3edc15f5eac0a90b02ba28fddb",
    ),
    "test_perpetual_market_making_start.py": (
        TEST + "test_perpetual_market_making_start.py",
        "4ddef0ed9ec5920822fc7531337c92377bf0b1ac969049f27aa612fb29c6a880",
    ),
    "configure_tests.py": (
        "test/hummingbot/strategy/__init__.py",
        "39e3d5dcedf981c6dae4f83ad5e3d657fc74d25dd4e8dc8dd1f4be0c475d5a49",
    ),
    "market_trading_pair_tuple.py": (
        "hummingbot/strategy/market_trading_pair_tuple.py",
        "3b4567defd1847e7a7a11b5dc4cbe8dbc4d6b97d55db8f080cb5551471a4219b",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "config_validators.py": (
        "hummingbot/client/config/config_validators.py",
        "1d1886a6dc74cd238da9f3eaa222ae09dd78a393c17cbd5e21154808bf034408",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "exchange_base.pyx": (
        "hummingbot/connector/exchange_base.pyx",
        "59f690bb28a57eebc3f2285fc2fd14e05d833ec81c130cbd20db0f011b658ad2",
    ),
    "exchange_py_base.py": (
        "hummingbot/connector/exchange_py_base.py",
        "f566952170cce7dd3305d7e5f218d32c512bba4adba52b7c2b82e021d59501e9",
    ),
    "binance_exchange.py": (
        "hummingbot/connector/exchange/binance/binance_exchange.py",
        "6a88ef4dfbe2dc53f3cf7f465b76454daa7626fc81822147928cb4f21e5d41f7",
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
MARKET_HASH = {
    "BTCUSDT": {
        "quotes": "d06e2c9e412b2de4b38c1880a515a7cf85a9aea4c02966fa5f900762e155788b",
        "trades": "c7f849fc2fcad5d090883163b1ec7817b4c2804662ebaedd85e3df7689e9aff5",
        "funding_zip": "984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2",
        "trade_copy": "635a750afca5659cf7848487a1a8105e9dd8a38ce57254689b77ee7ec596efc4",
        "funding_api": "d9e6a7662117a982345a3ee81ca0467cde29783502a36ef219ea89d5ea05679a",
    },
    "ETHUSDT": {
        "quotes": "798bbed224a71fef1e4ece89d2c5255d6cd0526efd43c01d1f55b3b4a26cec7b",
        "trades": "3beed8f03701f718bc43c75b922e3b117591d724eff05b60fab3d702c499596a",
        "funding_zip": "6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd",
        "trade_copy": "4379645aa8e5c0172a284e3d138629bcb1348296b10bf794f1fb9ff98a5627bb",
        "funding_api": "537ad8d20c1f2ca42c30d50faa13fb285fd4312a31a18ae4706922e4f19bb1a1",
    },
}
RULE_FILE = "binance-futures-rules-20261031.json"
RULE_URL = "https://web.archive.org/web/20261031014945id_/https://fapi.binance.com/fapi/v1/exchangeInfo"
RULE_SHA = "eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    assert sha(data) == expected, path.name
    return data


def when(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def item(nodes, name):
    return next(
        n
        for n in nodes
        if getattr(n, "name", None) == name
        or (
            isinstance(n, ast.Assign)
            and any(getattr(k, "id", None) == name for k in n.targets)
        )
    )


def bind(nodes, filename, ns):
    import __future__

    exec(  # noqa: S102 - exact publisher source pinned by SHA.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        ns,
    )


class NetworkStatus(Enum):
    CONNECTED = "CONNECTED"


class ConnectorInfo:
    @staticmethod
    def get_derivative_names():
        return {"binance_perpetual"}

    @staticmethod
    def get_exchange_names():
        return {"binance"}


class Spot:
    """Generic spot-equivalent startup fixture with no perpetual API."""

    ready = True
    network_status = NetworkStatus.CONNECTED


class Perp(Spot):
    def __init__(self, pair, rules, price_type):
        self.asset = pair
        self.rules = rules
        self.price_type = price_type
        self.account_positions = {}
        self.bid = self.ask = None
        self.mode_changes = []
        self.leverage_changes = []
        self.budget_checker = self

    def set_leverage(self, pair, leverage):
        assert pair == self.asset
        self.leverage_changes.append(leverage)

    def set_position_mode(self, mode):
        self.mode_changes.append(mode.name)

    def get_mid_price(self, pair):
        assert pair == self.asset
        return (self.bid + self.ask) / 2

    def get_price_by_type(self, pair, kind):
        assert kind is self.price_type.MidPrice
        return self.get_mid_price(pair)

    def get_price(self, pair, is_buy):
        assert pair == self.asset
        return self.ask if is_buy else self.bid

    def c_get_order_price_quantum(self, pair, _price):
        assert pair == self.asset
        return Decimal(self.rules["tick"])

    def c_get_order_size_quantum(self, pair, _amount):
        assert pair == self.asset
        return Decimal(self.rules["step"])

    @staticmethod
    def adjust_candidates(candidates, *, all_or_none):
        assert all_or_none and all(c.is_maker and c.leverage == 5 for c in candidates)
        return candidates


class Candidate(SimpleNamespace):
    def __init__(self, pair, is_maker, order_type, side, amount, price, leverage):
        super().__init__(
            trading_pair=pair,
            is_maker=is_maker,
            order_type=order_type,
            order_side=side,
            amount=amount,
            price=price,
            leverage=leverage,
        )


class StrategyBase:
    def __init__(self):
        self.current_timestamp = 0
        self.created = []
        self.canceled = []
        self.capture = []

    def add_markets(self, markets):
        self.active_markets = markets

    def record(self, market, amount, side, order_type, price, position_action):
        order = SimpleNamespace(
            client_order_id=f"local-order-{len(self.created)}",
            quantity=amount,
            is_buy=side,
            price=price,
            order_type=order_type,
            position_action=position_action,
            born=self.current_timestamp,
        )
        self.created.append(order)
        self._sb_order_tracker.market_pair_to_active_orders.setdefault(
            market, []
        ).append(order)
        return order.client_order_id

    def buy_with_specific_market(self, market, amount, **kwargs):
        return self.record(market, amount, True, **kwargs)

    def sell_with_specific_market(self, market, amount, **kwargs):
        return self.record(market, amount, False, **kwargs)

    def cancel_order(self, market, order_id):
        live = self._sb_order_tracker.market_pair_to_active_orders[market]
        [order] = [order for order in live if order.client_order_id == order_id]
        self._sb_order_tracker.market_pair_to_active_orders[market] = [
            order for order in live if order.client_order_id != order_id
        ]
        self.canceled.append((self.current_timestamp, order))

    def notify_hb_app(self, message):
        self.capture.append(message)


def runtime(folder):
    def import_settings(name, *args, **kwargs):
        if name == "hummingbot.client.settings":
            return SimpleNamespace(AllConnectorSettings=ConnectorInfo)
        return builtins.__import__(name, *args, **kwargs)

    env = {
        **globals(),
        "__builtins__": {**vars(builtins), "__import__": import_settings},
        "required_exchanges": set(),
        "ExchangeBase": Spot,
        "IsolatedAsyncioWrapperTestCase": IsolatedAsyncioTestCase,
        "NamedTuple": NamedTuple,
        "StrategyPyBase": StrategyBase,
        "ConfigVar": lambda **kwargs: SimpleNamespace(
            value=None, **({"default": None} | kwargs)
        ),
        "chain": chain,
        "PerpetualOrderCandidate": Candidate,
        "PerpetualMarketMakingOrderTracker": lambda: SimpleNamespace(
            market_pair_to_active_orders={}
        ),
        "s_decimal_NaN": Decimal("NaN"),
    }
    sources, trees = {}, {}
    for name, (_, digest) in SOURCES.items():
        data = checked(folder / name, digest)
        sources[name] = data
        if name.endswith(".py"):
            trees[name] = ast.parse(data, filename=name)

    def load(file, *names, parent=None):
        nodes = (
            trees[file].body if parent is None else item(trees[file].body, parent).body
        )
        bind([item(nodes, name) for name in names], file, env)

    load(
        "trade_common.py",
        "OrderType",
        "TradeType",
        "PriceType",
        "PositionMode",
        "PositionAction",
    )
    load("data_types.py", "PriceSize", "Proposal")
    load("market_trading_pair_tuple.py", "MarketTradingPairTuple")
    load("configure_tests.py", "assign_config_default")
    load(
        "config_validators.py",
        "validate_bool",
        "validate_decimal",
        "validate_derivative",
        "validate_exchange",
        "validate_int",
        "validate_market_trading_pair",
    )
    maps = "perpetual_market_making_config_map.py"
    bind(
        [n for n in trees[maps].body if isinstance(n, (ast.FunctionDef, ast.Assign))],
        maps,
        env,
    )
    env["c_map"] = env["perpetual_market_making_config_map"]
    load(
        "perpetual_market_making.py",
        "NaN",
        "s_decimal_zero",
        "s_decimal_neg_one",
        "PerpetualMarketMakingStrategy",
    )
    load("start.py", "start")
    consts = (
        "TIME_IN_FORCE_GTC",
        "TIME_IN_FORCE_GTX",
        "ORDER_URL",
        "POST_ORDER_LIMIT_ID",
    )
    load("binance_perpetual_constants.py", *consts)
    env["CONSTANTS"] = SimpleNamespace(**{name: env[name] for name in consts})
    load(
        "binance_perpetual_derivative.py",
        "_place_order",
        parent="BinancePerpetualDerivative",
    )
    env["strategy_start"] = SimpleNamespace(start=env["start"])
    load("test_perpetual_market_making_start.py", "PerpetualMarketMakingStartTest")
    for filename in (
        "binance_exchange.py",
        "exchange_py_base.py",
        "exchange_base.pyx",
        "connector_base.pyx",
    ):
        assert b"def set_leverage(" not in sources[filename]
        assert b"def set_position_mode(" not in sources[filename]
    original = sources["connector_base.pyx"].decode()
    for variable in ("price", "amount"):
        method_name = "c_quantize_order_" + variable
        body = re.search(
            r"^    cdef object " + method_name + r"\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
            original,
            re.MULTILINE,
        )
        code = (
            f"def quantize_order_{variable}(self, trading_pair, {variable}):\n"
            + textwrap.indent(textwrap.dedent(body.group(1)), "    ")
        )
        bind(ast.parse(code).body, "connector_base.pyx", env)
        setattr(Perp, "quantize_order_" + variable, env["quantize_order_" + variable])
    return env, sources, trees


async def startup_checks(env, source, trees):
    cfg = env["c_map"]
    app = env["PerpetualMarketMakingStartTest"]()
    app.setUp()
    assert cfg["derivative"].value == "binance"
    assert cfg["derivative"].validator("binance").startswith("Invalid derivative")
    assert cfg["derivative"].validator("binance_perpetual") is None
    await app.test_strategy_creation()
    assert app.strategy._position_mode.name == "ONEWAY" and app.strategy._leverage == 5
    assert not app.log_errors
    assert not app.strategy._position_mode_ready
    try:
        app.strategy.start(None, DAY)
    except AttributeError as exc:
        spot_start_error = str(exc)
    else:
        raise AssertionError(
            "Clock startup should call the unavailable leverage setter."
        )
    assert "set_leverage" in spot_start_error

    for tick in range(1, 10):
        app.strategy.current_timestamp = DAY + tick
        app.strategy.tick(DAY + tick)
    assert not app.strategy.created
    app.strategy.current_timestamp = DAY + 10
    try:
        app.strategy.tick(DAY + 10)
    except AttributeError as exc:
        unsupported = str(exc)
    else:
        raise AssertionError(
            "The spot startup fixture should lack the perpetual setter."
        )
    assert "set_leverage" in unsupported

    template = yaml.safe_load(source["strategy-template.yml"])
    assert template["template_version"] == 6
    assert all(
        value is None for name, value in template.items() if name != "template_version"
    )
    required = [
        name
        for name in (
            "derivative",
            "market",
            "leverage",
            "bid_spread",
            "ask_spread",
            "order_refresh_time",
            "order_amount",
        )
        if cfg[name].default is None
    ]
    assert len(required) == 7
    mock_tests = trees["test_perpetual_market_making.py"]
    mock_test = item(mock_tests.body, "PerpetualMarketMakingTests")
    class_parameters = ast.unparse(item(mock_test.body, "setUpClass"))
    entry_parameters = ast.unparse(item(mock_test.body, "setUp"))
    assert "COINALPHA-HBOT" in class_parameters
    assert (
        "bid_spread=Decimal('0.5')" in entry_parameters
        and "ask_spread=Decimal('0.4')" in entry_parameters
    )
    assert (
        "leverage=10" in entry_parameters
        and "order_amount=Decimal('100')" in entry_parameters
    )
    details = {
        "published_template_version": 6,
        "template_trading_fields_null": True,
        "required_commands_and_parameters_without_defaults": required,
        "actual_venue_field_in_upstream_start_test": "binance",
        "upstream_start_test_pair": "ETH-USDT",
        "upstream_start_test_passes_exact_constructor_assertions": True,
        "spot_rejected_by_normal_perpetual_connector_validator": True,
        "spot_fixture_orders_before_position_mode_confirmation": 0,
        "strategy_clock_start_error_in_spot_fixture": spot_start_error,
        "tenth_tick_error_in_spot_fixture": unsupported,
        "start_test_settings": {
            "position_mode": app.strategy._position_mode.name,
            "leverage": str(app.strategy._leverage),
            "bid_spread": str(app.strategy._bid_spread),
            "ask_spread": str(app.strategy._ask_spread),
            "order_amount_in_base_units": str(app.strategy._order_amount),
            "order_refresh_time_seconds": app.strategy._order_refresh_time,
            "order_refresh_tolerance": str(app.strategy._order_refresh_tolerance_pct),
            "stop_loss_spread": str(app.strategy._stop_loss_spread),
            "stop_loss_slippage_buffer": str(app.strategy._stop_loss_slippage_buffer),
            "long_profit_taking_spread": str(app.strategy._long_profit_taking_spread),
            "short_profit_taking_spread": str(app.strategy._short_profit_taking_spread),
            "filled_order_delay_seconds": app.strategy._filled_order_delay,
        },
        "separate_execution_unit_fixture": {
            "pair": "COINALPHA-HBOT",
            "test_clock_start": "2019-01-01T00:00:00+00:00",
            "reference_price": 100,
            "leverage": 10,
            "bid_spread": "0.5",
            "ask_spread": "0.4",
            "quantity_base": "100",
            "fixture_paper_prices_and_positions_only": True,
        },
    }
    return details


def venue_rules(folder):
    root = json.loads(checked(folder / RULE_FILE, RULE_SHA))
    assert root["serverTime"] // 1000 < DAY
    rules = {}
    for pair in MARKET_HASH:
        row = next(row for row in root["symbols"] if row["symbol"] == pair)
        filtered = {rule["filterType"]: rule for rule in row["filters"]}
        assert row["status"] == "TRADING" and row["contractType"] == "PERPETUAL"
        rules[pair] = {
            "tick": filtered["PRICE_FILTER"]["tickSize"],
            "step": filtered["LOT_SIZE"]["stepSize"],
            "minimum_qty": filtered["LOT_SIZE"]["minQty"],
            "minimum_notional": filtered["MIN_NOTIONAL"]["notional"],
        }
    return {
        "filename": RULE_FILE,
        "url": RULE_URL,
        "sha256": RULE_SHA,
        "server_time": when(root["serverTime"] / 1000),
        "archive_timestamp": "2026-10-31T01:49:45+00:00",
        "rules": rules,
    }


def zip_checked(filename, digest):
    checked(filename, digest)
    assert filename.with_name(filename.name + ".CHECKSUM").read_text().split() == [
        digest,
        filename.name,
    ]
    return ZipFile(filename)


def funding(folder, symbol):
    hashes = MARKET_HASH[symbol]
    rates = json.loads(
        checked(folder / f"{symbol}-funding.json", hashes["funding_api"])
    )
    path = folder / f"{symbol}-fundingRate-2026-11.zip"
    with (
        zip_checked(path, hashes["funding_zip"]) as archived,
        archived.open(path.stem + ".csv") as source,
    ):
        rows = list(csv.DictReader(io.TextIOWrapper(source, encoding="ascii")))
    day_start, day_end = DAY * 1000, (DAY + 86400) * 1000
    selected = [
        (int(row["calc_time"]), Decimal(row["last_funding_rate"]))
        for row in rows
        if day_start <= int(row["calc_time"]) < day_end
    ]
    assert len(rates) == len(selected) == 3
    assert selected == [(r["fundingTime"], Decimal(r["fundingRate"])) for r in rates]
    assert all(r["symbol"] == symbol and Decimal(r["markPrice"]) > 0 for r in rates)
    return [
        {
            "time": when(r["fundingTime"] / 1000),
            "settled_rate": r["fundingRate"],
            "settlement_mark": r["markPrice"],
            "archive_rate_crosschecked": True,
        }
        for r in rates
    ]


def quotes(folder, symbol):
    path = folder / f"{symbol}-quotes.csv.gz"
    checked(path, MARKET_HASH[symbol]["quotes"])
    with gzip.open(path, "rt", encoding="ascii", newline="") as raw:
        previous = 0
        for row in csv.DictReader(raw):
            local, event = int(row["local_timestamp"]), int(row["timestamp"])
            assert row["symbol"] == symbol and row["exchange"] == "binance-futures"
            assert previous <= local and event <= local
            previous = local
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            assert 0 < bid <= ask
            yield local, event, bid, ask


def prints(folder, symbol, archive_stats):
    path = folder / f"{symbol}-trades-2026-11-01.zip"
    with (
        zip_checked(path, MARKET_HASH[symbol]["trades"]) as archive,
        archive.open(path.stem + ".csv") as data,
    ):
        raw = csv.DictReader(io.TextIOWrapper(data, encoding="ascii"))
        last_id, last_at = None, 0
        for row in raw:
            ident = int(row["id"])
            at = int(row["time"]) * 1000
            assert DAY * US <= at < (DAY + 86400) * US
            assert last_id is None or ident > last_id
            if last_id is not None and ident > last_id + 1:
                archive_stats["trade_id_gaps"] += 1
                archive_stats["trade_id_slots_skipped"] += ident - last_id - 1
            assert at >= last_at
            last_id, last_at = ident, at
            qty, px = Decimal(row["qty"]), Decimal(row["price"])
            buys_are_maker = row["is_buyer_maker"]
            assert buys_are_maker in {"true", "false"}
            yield ident, at, buys_are_maker == "true", px, qty


def verified_prints(folder, symbol, stats):
    official = prints(folder, symbol, stats)
    path = folder / f"{symbol}-tardis-trades.csv.gz"
    checked(path, MARKET_HASH[symbol]["trade_copy"])
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:

        def copied():
            prior = 0
            for row in csv.DictReader(stream):
                ident = int(row["id"])
                event = int(row["timestamp"])
                receive = int(row["local_timestamp"])
                assert ident > prior and row["side"] in {"buy", "sell"}
                assert row["symbol"] == symbol and row["exchange"] == "binance-futures"
                prior = ident
                yield (
                    ident,
                    event,
                    row["side"] == "sell",
                    Decimal(row["price"]),
                    Decimal(row["amount"]),
                    receive,
                )

        copy = copied()
        extra = next(copy, None)
        for record in official:
            while extra is not None and extra[0] < record[0]:
                stats["collector_only_rows"] += 1
                extra = next(copy, None)
            if extra is not None and extra[0] == record[0]:
                assert record == extra[:5], (symbol, record, extra)
                stats["fully_reconciled_trade_rows"] += 1
                stats["collector_precedes_event_rows"] += int(extra[5] < extra[1])
                extra = next(copy, None)
            else:
                stats["official_only_rows"] += 1
            yield record
        stats["collector_only_rows"] += int(extra is not None) + sum(1 for _ in copy)
        stats["official_only_rows"] += 0


async def wire_witness(env):
    requests = []

    async def exchange_symbol_associated_to_pair(trading_pair):
        return trading_pair.replace("-", "")

    async def record_request(**kwargs):
        requests.append(kwargs["data"])
        return {"orderId": 1, "updateTime": DAY * 1000}

    host = SimpleNamespace(
        position_mode=env["PositionMode"].ONEWAY,
        exchange_symbol_associated_to_pair=exchange_symbol_associated_to_pair,
        _api_post=record_request,
    )
    for order_type, position_action in (
        ("LIMIT", "OPEN"),
        ("LIMIT", "CLOSE"),
        ("LIMIT_MAKER", "OPEN"),
    ):
        await env["_place_order"](
            host,
            "offline-fixture",
            "ETH-USDT",
            Decimal(1),
            env["TradeType"].SELL,
            env["OrderType"][order_type],
            Decimal(2250),
            env["PositionAction"][position_action],
        )
    opening, closing, maker_control = requests
    assert opening["timeInForce"] == closing["timeInForce"] == "GTC"
    assert closing["reduceOnly"] == "true" and "reduceOnly" not in opening
    assert maker_control["timeInForce"] == "GTX"
    return {
        "normal_open": opening,
        "oneway_exit": closing,
        "contrast_control_post_only": maker_control,
        "api_transport": "Intercepted locally, no account, credentials, or network",
    }


async def make_derivative_fixture(env, symbol, rules):
    trading_pair = symbol.removesuffix("USDT") + "-USDT"
    host = Perp(trading_pair, rules, env["PriceType"])
    app = env["PerpetualMarketMakingStartTest"]()
    app.setUp()
    env["c_map"]["derivative"].value = "binance_perpetual"
    env["c_map"]["market"].value = trading_pair
    app.markets = {"binance_perpetual": host}
    await env["start"](app)
    assert not app.log_errors
    strategy = app.strategy
    strategy.start(None, DAY)
    for current in range(DAY + 1, DAY + 11):
        strategy.current_timestamp = current
        strategy.tick(current)
    assert not strategy.created
    assert host.leverage_changes == [Decimal(5), Decimal(5)] and host.mode_changes == [
        "ONEWAY"
    ]
    strategy.did_change_position_mode_succeed(
        SimpleNamespace(position_mode=env["PositionMode"].ONEWAY)
    )
    assert strategy._position_mode_ready
    return strategy, host


def check_exit_defaults(strategy, host, position_mode, close_action):
    """Use a synthetic holding around a historical quote to observe only submitted intent."""
    tick = Decimal(host.rules["tick"])
    position = SimpleNamespace(amount=Decimal(1), entry_price=host.ask + tick)
    stop = strategy.stop_loss_proposal(position_mode, [position])
    [sell] = stop.sells
    assert not stop.buys
    expected = host.quantize_order_price(
        host.asset, position.entry_price * Decimal("0.995")
    )
    assert sell.price == expected
    strategy.execute_orders_proposal(stop, close_action)
    result = strategy.created[-1]
    assert result.order_type.name == "LIMIT" and result.position_action.name == "CLOSE"
    strategy._sb_order_tracker.market_pair_to_active_orders.clear()
    strategy._exit_orders.clear()
    profit = strategy.profit_taking_proposal(
        position_mode, [SimpleNamespace(amount=Decimal(1), entry_price=host.bid - tick)]
    )
    [take] = profit.sells
    assert take.price == host.bid - tick
    return {
        "held_long_amount": "1",
        "losing_position_entry_fixture": str(position.entry_price),
        "stop_even_at_zero_percent_setting": True,
        "stop_limit_price_with_point_five_pct_buffer": str(sell.price),
        "take_profit_price_of_separate_winning_long_fixture": str(take.price),
        "close_order_type": result.order_type.name,
        "held_inventory_is_synthetic": True,
    }


def eligible(order, event, px, liquidity, is_quote, quantity=None):
    if event <= order.born * US:
        return None
    gap = (px - order.price) * (1 if order.is_buy else -1)
    key = "closest_quote_gap_usdt" if is_quote else "closest_print_gap_usdt"
    liquidity[key] = min(gap, liquidity.get(key, gap))
    if gap > 0:
        return None
    tag = "quote" if is_quote else "print"
    liquidity[tag + "_at_or_beyond"] += 1
    if gap < 0:
        liquidity[tag + "_strict_through"] += 1
        if quantity is not None and quantity >= order.quantity:
            liquidity["strict_print_at_least_one_base_unit"] += 1
    return gap


def first_of(first, at, stamp):
    return (at, stamp) if first is None or at < first[0] else first


async def scan(env, folder, symbol, rules):
    strategy, host = await make_derivative_fixture(env, symbol, rules)
    archive_stats = Counter()
    books = quotes(folder, symbol)
    trades = verified_prints(folder, symbol, archive_stats)
    quote, trade = next(books), next(trades)
    counts, eligibility, age, beginning = Counter(), Counter(), Counter(), []
    first_interaction = None
    observed_id_first = trade[0]
    observed_id_last = observed_id_first
    current = position_utc = None
    for tick in range(DAY + 11, DAY + 86400):
        cutoff = tick * US
        active = {order.is_buy: order for order in strategy.active_orders}
        while quote and quote[0] <= cutoff:
            _recv, event, bid, ask = quote
            current = quote
            counts["quote_records"] += 1
            for side, touch in ((True, ask), (False, bid)):
                if side in active:
                    gap = eligible(active[side], event, touch, eligibility, True)
                    if gap is not None:
                        first_interaction = first_of(
                            first_interaction,
                            event,
                            {
                                "type": "opposite_quote",
                                "side": "BUY" if side else "SELL",
                                "price": str(touch),
                            },
                        )
            quote = next(books, None)
        while trade and trade[1] <= cutoff:
            ident, event, bid_is_maker, price, qty = trade
            observed_id_last = ident
            counts["trade_records"] += 1
            if bid_is_maker in active:
                gap = eligible(
                    active[bid_is_maker], event, price, eligibility, False, qty
                )
                if gap is not None:
                    first_interaction = first_of(
                        first_interaction,
                        event,
                        {
                            "type": "opposing_aggressor",
                            "trade_id": ident,
                            "side": "BUY" if bid_is_maker else "SELL",
                            "price": str(price),
                            "quantity": str(qty),
                        },
                    )
            trade = next(trades, None)
        assert current is not None
        receive, _, host.bid, host.ask = current
        assert receive <= cutoff
        counts["maximum_causal_quote_age_us"] = max(
            counts["maximum_causal_quote_age_us"], cutoff - receive
        )
        strategy.current_timestamp = tick
        before_created, before_stopped = len(strategy.created), len(strategy.canceled)
        strategy.tick(tick)
        counts["control_ticks"] += 1
        for order in strategy.created[before_created:]:
            counts["order_intents"] += 1
            counts["buy_intents" if order.is_buy else "sell_intents"] += 1
            assert order.quantity == 1
            assert (
                order.order_type is env["OrderType"].LIMIT
                and order.position_action is env["PositionAction"].OPEN
            )
            assert order.price < host.ask if order.is_buy else order.price > host.bid
            fair = host.get_mid_price(host.asset) * (
                Decimal("0.99") if order.is_buy else Decimal("1.02")
            )
            assert order.price == host.quantize_order_price(host.asset, fair)
            assert order.quantity >= Decimal(
                rules["minimum_qty"]
            ) and order.price * order.quantity >= Decimal(rules["minimum_notional"])
            if len(beginning) < 2:
                beginning.append(
                    {
                        "time": when(tick),
                        "bid": str(host.bid),
                        "ask": str(host.ask),
                        "mid": str(host.get_mid_price(host.asset)),
                        "side": "BUY" if order.is_buy else "SELL",
                        "limit": str(order.price),
                        "amount": str(order.quantity),
                        "strategy_type": order.order_type.name,
                    }
                )
                position_utc = tick
        for canceled_at, order in strategy.canceled[before_stopped:]:
            age[str(canceled_at - order.born)] += 1
            counts["canceled_intents"] += 1

    assert position_utc and counts["order_intents"] == counts["canceled_intents"] + len(
        strategy.active_orders
    )
    counts["shadow_active_at_end"] = len(strategy.active_orders)
    counts["final_partial_second_print_records_outside_decision_loop"] = int(
        trade is not None
    ) + sum(1 for _ in trades)
    counts["final_partial_second_quote_records_outside_decision_loop"] = int(
        quote is not None
    ) + sum(1 for _ in books)
    for key in (
        "quote_at_or_beyond",
        "quote_strict_through",
        "print_at_or_beyond",
        "print_strict_through",
        "strict_print_at_least_one_base_unit",
    ):
        eligibility[key] += 0

    witness, witness_host = await make_derivative_fixture(env, symbol, rules)
    witness_host.bid = Decimal(beginning[0]["bid"])
    witness_host.ask = Decimal(beginning[0]["ask"])
    witness.current_timestamp = position_utc
    exit_witness = check_exit_defaults(
        witness, witness_host, env["PositionMode"].ONEWAY, env["PositionAction"].CLOSE
    )
    first_receipt = None
    if first_interaction is not None:
        at, event = first_interaction
        first_receipt = {"time": when(at / US), **event}
    return {
        "native_control_ticks_and_tape_records": counts,
        "full_daily_archive_trade_reconciliation": archive_stats,
        "observed_first_and_last_trade_ids": [observed_id_first, observed_id_last],
        "cancellation_ages_seconds": age,
        "observed_price_interaction_with_shadow_quotes": {
            k: str(v) if isinstance(v, Decimal) else v for k, v in eligibility.items()
        },
        "first_price_interaction": first_receipt,
        "first_order_intents": beginning,
        "exit_protocol_from_synthetic_long_at_first_historical_book": exit_witness,
    }


def market_files():
    files = {}
    for symbol, hashes in MARKET_HASH.items():
        funding_url = f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={symbol}&startTime=1793491200000&endTime=1793577599999"
        base = "https://data.binance.vision/data/futures/um"
        pair_sources = (
            (
                "quotes",
                f"{symbol}-quotes.csv.gz",
                f"https://datasets.tardis.dev/v1/binance-futures/quotes/2026/11/01/{symbol}.csv.gz",
            ),
            (
                "trades",
                f"{symbol}-trades-2026-11-01.zip",
                f"{base}/daily/trades/{symbol}/{symbol}-trades-2026-11-01.zip",
            ),
            (
                "trade_copy",
                f"{symbol}-tardis-trades.csv.gz",
                f"https://datasets.tardis.dev/v1/binance-futures/trades/2026/11/01/{symbol}.csv.gz",
            ),
            ("funding_api", f"{symbol}-funding.json", funding_url),
            (
                "funding_zip",
                f"{symbol}-fundingRate-2026-11.zip",
                f"{base}/monthly/fundingRate/{symbol}/{symbol}-fundingRate-2026-11.zip",
            ),
        )
        files.update(
            (name, {"url": url, "sha256": hashes[kind]})
            for kind, name, url in pair_sources
        )
    return files


async def report(folder):
    env, sources, trees = runtime(folder)
    startup = await startup_checks(env, sources, trees)
    wire = await wire_witness(env)
    rule = venue_rules(folder)
    records = {}
    for symbol, rules in rule["rules"].items():
        records[symbol] = {
            "settled_funding": funding(folder, symbol),
            "conditional_venue_replay": await scan(env, folder, symbol, rules),
        }
        print(
            symbol,
            records[symbol]["conditional_venue_replay"][
                "native_control_ticks_and_tape_records"
            ],
            records[symbol]["conditional_venue_replay"][
                "observed_price_interaction_with_shadow_quotes"
            ],
            flush=True,
        )

    return {
        "coverage": [
            [
                5996,
                "Pending · exact V1 startup and dated BTC/ETH perp shadow",
                "The only ETH startup fixture bypasses derivative validation and uses Binance spot. The strategy does not initialize on that spot-equivalent host. The verified conditional Binance USD-M replay preserves its size and spreads, matches exact dated futures books, trade prints and cross-checked funding, and logs price eligibility without creating or assuming actual fills. A viable author deployment and net outcomes remain unverified.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "pinned_commit_utc": "2026-11-18T13:29:45Z",
        "source_files": {
            name: {"url": GITHUB + source, "sha256": digest}
            for name, (source, digest) in SOURCES.items()
        },
        "public_tape_files": market_files(),
        "venue_precision_metadata": rule,
        "publisher_startup_and_fixture_checks": startup,
        "binance_wire_intercept": wire,
        "causal_public_tape": records,
        "scope": {
            "conditional_scope": "The ETH starter test's spot connector is explicitly replaced with Binance USD-M. The BTC scope also substitutes the asset. Other numeric parameters are unchanged, including a full 1 base unit per order, 5x, 60-second refresh and 1%/2% bid/ask. Published position balances and capital are unspecified. We provide an identified offline budget pass-through and start flat.",
            "causal_market_order_assumptions": "Quotes are available only after the archived local receipt timestamp. Official trades are indexed by exchange execution timestamp and strictly increasing IDs. A pinned independent collector tape is reconciled to each observed trade ID. Discontinuities are recorded and prevent a complete tape claim. Comparison starts strictly after virtual order creation. The native strategy sets one-second control ticks from 00:00:11–23:59:59Z. Every order and cancellation is locally acknowledged immediately. Orders remain unfilled for an explicit shadow scope, where tape price eligibility is measured. The source config uses ordinary LIMIT and filters crossing orders at decision time.",
            "funding": "Three actual settled rates per symbol are joined exactly between official monthly archive and official timestamp-limited funding endpoint. Marks are from the funding endpoint. Conditional shadow has no executed positions. Funding is market data only, with no claimed cash-flow and no estimated fee tier.",
            "historical_filters": "The exchange filter endpoint was captured on October 31 with earlier serverTime. Its lot/tick/minimum are used for the November 1 market tape. This is a dated adjacent rules witness, not a historical order admission or margin receipt.",
            "coverage_missing": "No published market-valid BTC/ETH deployment, starting margin, per-order account fills, fee regime, cancellations, traded-position funding, or realized portfolio provided. An illustrative PAXG GRVT setup and COINALPHA-HBOT tests cannot attribute BTC/ETH P&L.",
        },
        "public_references": {
            "publisher_strategy": "https://hummingbot.org/strategies/v1-strategies/perpetual-market-making/",
            "publisher_partially_specified_grvt_example": "https://hummingbot.org/blog/trading-on-grvt-with-hummingbot-a-complete-bot-development-guide/#setting-up-perpetual_market_making",
            "publisher_demo": "https://www.youtube.com/watch?v=IclhZWtKiSA",
            "binance_funding_api": "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
            "binance_public_trade_archive": "https://github.com/binance/binance-public-data",
            "tardis_quote_schema": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
        },
        "runtime": {"pyyaml": yaml.__version__},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    answer = asyncio.run(report(args.inputs))
    raw = (json.dumps(answer, ensure_ascii=False, indent=2) + "\n").encode()
    path = ROOT / REPORT
    if args.build:
        path.write_bytes(raw)
    else:
        assert path.read_bytes() == raw
    print(path.name, sha(raw))


if __name__ == "__main__":
    main()
