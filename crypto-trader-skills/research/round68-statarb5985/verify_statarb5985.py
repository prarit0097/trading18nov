"""Source-bound StatArb signal, quote and connector-admission witness."""

import argparse
import ast
import asyncio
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
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pydantic
import sklearn
from sklearn.linear_model import LinearRegression

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GH = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
REPORT = "nonpine-round68-hummingbot-stat-arb-5985.json"
DAY = 1793491200
US = 1_000_000
V2 = "hummingbot/strategy_v2/"
CONNECTOR = "hummingbot/connector/"
SOURCES = {
    "stat_arb.py": (
        "controllers/generic/stat_arb.py",
        "8f2d70b2cb39a20a2d4ba6cffff6442adcb3578ef79023ce970eb1da08645aa3",
    ),
    "controller_base.py": (
        V2 + "controllers/controller_base.py",
        "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "backtesting_engine_base.py": (
        V2 + "backtesting/backtesting_engine_base.py",
        "850265b79f666c0df3e66ed4677b7156d81c413813b4559c8b526260abcfa308",
    ),
    "backtesting_data_provider.py": (
        V2 + "backtesting/backtesting_data_provider.py",
        "e1060d4bc0d32621aa7d58f87f37a649a609fe7dff9ed997bc4038533b9478e7",
    ),
    "position_executor.py": (
        V2 + "executors/position_executor/position_executor.py",
        "09aef3092e616822568272e2b75181267913240398779f4cf57791cddae60c09",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "connector_base.pyx": (
        CONNECTOR + "connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "exchange_py_base.py": (
        CONNECTOR + "exchange_py_base.py",
        "f566952170cce7dd3305d7e5f218d32c512bba4adba52b7c2b82e021d59501e9",
    ),
    "perpetual_derivative_py_base.py": (
        CONNECTOR + "perpetual_derivative_py_base.py",
        "330ce8b40deb1f6d7e08b5515a37ec737ea247650b870406ed4d4e0b98e5fa2e",
    ),
    "binance_perpetual_derivative.py": (
        CONNECTOR + "derivative/binance_perpetual/binance_perpetual_derivative.py",
        "38aa4dd903f184c1cfeeb2c43114964494975d45cd77b383a7bab9b391876edd",
    ),
}
MARKET = {
    "BTC": {
        "candles": "20caedd6ab76f4f03ee8707bd0c4cfe97104f86a5a05a019e75062ee6e918a3c",
        "quotes": "d06e2c9e412b2de4b38c1880a515a7cf85a9aea4c02966fa5f900762e155788b",
        "funding_zip": "984610400ab023b5f275c6cb8fcc748270d56738524f70809111349d462fe6d2",
        "funding_api": "d9e6a7662117a982345a3ee81ca0467cde29783502a36ef219ea89d5ea05679a",
    },
    "ETH": {
        "candles": "01cc6cc4bfd0db00866f3061f0c232ed53727896971638ff4a49ffba60fb53e1",
        "quotes": "798bbed224a71fef1e4ece89d2c5255d6cd0526efd43c01d1f55b3b4a26cec7b",
        "funding_zip": "6ae184c75e02e5f3e58daa7d540d83a1dcbd56cc029d89070dc03830b2bc51bd",
        "funding_api": "537ad8d20c1f2ca42c30d50faa13fb285fd4312a31a18ae4706922e4f19bb1a1",
    },
}
RULES = (
    "binance-futures-rules-20261031.json",
    "https://web.archive.org/web/20261031014945id_/https://fapi.binance.com/fapi/v1/exchangeInfo",
    "eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified(path, digest):
    data = path.read_bytes()
    assert sha(data) == digest, path.name
    return data


def stamp(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def item(nodes, name):
    return next(
        node
        for node in nodes
        if getattr(node, "name", None) == name
        or (
            isinstance(node, ast.Assign)
            and any(getattr(t, "id", None) == name for t in node.targets)
        )
        or (
            isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name
        )
    )


def bind(nodes, filename, env):
    import __future__

    exec(  # noqa: S102 - executes exact SHA-pinned controller and host methods.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        env,
    )


def host_class(new_name, base, methods):
    return ast.fix_missing_locations(
        ast.ClassDef(
            name=new_name,
            bases=[ast.Name(id=base, ctx=ast.Load())],
            keywords=[],
            body=methods,
            decorator_list=[],
            type_params=[],
        )
    )


class ConnectorPair(pydantic.BaseModel):
    connector_name: str
    trading_pair: str


class ControllerBase:
    def __init__(self, config, market_data_provider, actions_queue=None):
        self.config = config
        self.market_data_provider = market_data_provider
        self.actions_queue = actions_queue
        self.positions_held = []
        self.executors_info = []

    def logger(self):
        return logging.getLogger("statarb5985")


class CaptureConnector:
    def __init__(self, rules, order_types):
        self._trading_rules = rules
        self.order_types = order_types
        self._order_tracker = SimpleNamespace(active_orders={})
        self.mode_calls, self.leverage_calls = [], []
        self.failure = self.would_submit = None

    def set_position_mode(self, val):
        self.mode_calls.append(val.name)

    def set_leverage(self, pair, val):
        self.leverage_calls.append([pair, val])

    def c_get_order_price_quantum(self, pair, _price):
        return self._trading_rules[pair].min_price_increment

    def c_get_order_size_quantum(self, pair, _amount):
        return self._trading_rules[pair].min_base_amount_increment

    def start_tracking_order(self, order_id, **kwargs):
        self._order_tracker.active_orders[order_id] = kwargs

    def supported_order_types(self):
        return list(self.order_types)

    def _update_order_after_failure(self, order_id, trading_pair, exception):
        row = self._order_tracker.active_orders.pop(order_id)
        assert row["trading_pair"] == trading_pair
        self.failure = (row, str(exception))

    async def _place_order_and_process_update(self, *, order, **kwargs):
        assert kwargs["position_action"].name == "OPEN"
        self.would_submit = order
        self._order_tracker.active_orders.clear()


def runtime(folder):
    env = {
        **globals(),
        "Enum": Enum,
        "BaseModel": pydantic.BaseModel,
        "ConfigDict": pydantic.ConfigDict,
        "Field": pydantic.Field,
        "TripleBarrierConfig": SimpleNamespace,
        "CreateExecutorAction": SimpleNamespace,
        "StopExecutorAction": SimpleNamespace,
        "OrderExecutorConfig": SimpleNamespace,
        "PositionExecutorConfig": SimpleNamespace,
        "PerpetualOrderCandidate": SimpleNamespace,
        "OrderCandidate": SimpleNamespace,
        "TrackedOrder": SimpleNamespace,
        "s_decimal_0": Decimal(0),
        "LinearRegression": LinearRegression,
    }
    trees, raw = {}, {}
    for name, (_, digest) in SOURCES.items():
        raw[name] = verified(folder / name, digest)
        if name.endswith(".py"):
            trees[name] = ast.parse(raw[name], filename=name)

    def pick(name, *members, parent=None):
        nodes = (
            trees[name].body if parent is None else item(trees[name].body, parent).body
        )
        return [item(nodes, member) for member in members]

    def bind_from(name, *members, parent=None):
        bind(pick(name, *members, parent=parent), name, env)

    bind_from(
        "trade_common.py",
        "TradeType",
        "PositionMode",
        "PositionAction",
        "OrderType",
        "PriceType",
    )
    for source, cls, base, names in (
        ("client_config.py", "BaseClientModel", "BaseModel", ("model_config",)),
        (
            "controller_base.py",
            "ControllerConfigBase",
            "BaseClientModel",
            ("model_config", "id", "total_amount_quote"),
        ),
    ):
        bind([host_class(cls, base, pick(source, *names, parent=cls))], source, env)
    bind_from("controller_base.py", "filter_executors", parent="ControllerBase")
    ControllerBase.filter_executors = env["filter_executors"]
    bind_from("stat_arb.py", "StatArbConfig", "StatArb")
    env["StatArbConfig"].model_rebuild(_types_namespace=env)
    bind_from(
        "position_executor.py",
        "validate_sufficient_balance",
        "place_open_order",
        parent="PositionExecutor",
    )
    bind_from(
        "backtesting_engine_base.py", "run_backtesting", parent="BacktestingEngineBase"
    )

    transport_source = raw["connector_base.pyx"].decode()
    for var in ("price", "amount"):
        c_name = "c_quantize_order_" + var
        body = re.search(
            r"^    cdef object " + c_name + r"\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
            transport_source,
            re.MULTILINE,
        )
        py = (
            f"def quantize_order_{var}(self, trading_pair, {var}):\n"
            + textwrap.indent(textwrap.dedent(body.group(1)), "    ")
        )
        bind(ast.parse(py).body, "connector_base.pyx", env)
        setattr(CaptureConnector, f"quantize_order_{var}", env[f"quantize_order_{var}"])
    for source, cls, sup, names in (
        (
            "exchange_py_base.py",
            "ExchangePyBase",
            "CaptureConnector",
            ("_create_order",),
        ),
        (
            "perpetual_derivative_py_base.py",
            "PerpetualDerivativePyBase",
            "ExchangePyBase",
            ("VALID_POSITION_ACTIONS", "_create_order"),
        ),
    ):
        bind([host_class(cls, sup, pick(source, *names, parent=cls))], source, env)

    derivative = item(
        trees["binance_perpetual_derivative.py"].body, "BinancePerpetualDerivative"
    )
    assert (
        isinstance(derivative.bases[0], ast.Name)
        and derivative.bases[0].id == "PerpetualDerivativePyBase"
    )
    assert not any(
        getattr(node, "name", "") == "_create_order" for node in derivative.body
    )
    parser = pick(
        "binance_perpetual_derivative.py",
        "_format_trading_rules",
        parent="BinancePerpetualDerivative",
    )[0]
    assert "'MIN_NOTIONAL'" in ast.unparse(parser)
    assert "get_funding_info" not in raw["stat_arb.py"].decode()
    original = env["StatArbConfig"](id="original")
    assert (
        original.connector_pair_dominant.trading_pair == "SOL-USDT"
        and original.connector_pair_hedge.trading_pair == "POPCAT-USDT"
    )
    assert original.min_amount_quote == 10 and original.total_amount_quote == 100
    return env, trees, original


def market_manifest():
    files = {}
    for asset, digests in MARKET.items():
        symbol = asset + "USDT"
        candles = symbol + "-1m-2026-11-01.zip"
        fund = symbol + "-fundingRate-2026-11.zip"
        quote = symbol + "-quotes.csv.gz"
        api = symbol + "-funding.json"
        archive = "https://data.binance.vision/data/futures/um/"
        for name, url, digest in (
            (
                candles,
                archive + f"daily/klines/{symbol}/1m/{candles}",
                digests["candles"],
            ),
            (
                fund,
                archive + f"monthly/fundingRate/{symbol}/{fund}",
                digests["funding_zip"],
            ),
            (
                quote,
                f"https://datasets.tardis.dev/v1/binance-futures/quotes/2026/11/01/{symbol}.csv.gz",
                digests["quotes"],
            ),
            (
                api,
                f"https://fapi.binance.com/fapi/v1/fundingRate?symbol={symbol}&startTime={DAY * 1000}&endTime={(DAY + 86400) * 1000 - 1}",
                digests["funding_api"],
            ),
        ):
            files[name] = {"url": url, "sha256": digest}
    files[RULES[0]] = {"url": RULES[1], "sha256": RULES[2]}
    return files


def zip_records(folder, filenames, key):
    meta = filenames[key]
    buf = verified(folder / key, meta["sha256"])
    checksum = (folder / (key + ".CHECKSUM")).read_text().split()[0]
    assert checksum == meta["sha256"]
    with ZipFile(io.BytesIO(buf)) as archive:
        assert len(archive.namelist()) == 1
        return list(
            csv.DictReader(io.StringIO(archive.read(archive.namelist()[0]).decode()))
        )


def feed_data(folder, filenames):
    candles, funding, books, counts = {}, {}, {}, {}
    for asset in MARKET:
        symbol = asset + "USDT"
        pair = asset + "-USDT"
        records = zip_records(folder, filenames, symbol + "-1m-2026-11-01.zip")
        np_times = np.array([int(x["open_time"]) // 1000 for x in records])
        assert np.array_equal(np_times, np.arange(DAY, DAY + 86400, 60))
        assert all(int(x["close_time"]) == int(x["open_time"]) + 59999 for x in records)
        assert all(int(x["count"]) > 0 and float(x["close"]) > 0 for x in records)
        candles[pair] = pd.DataFrame(
            {"timestamp": np_times, "close": [float(x["close"]) for x in records]}
        )

        filename = symbol + "-funding.json"
        rates = json.loads(verified(folder / filename, filenames[filename]["sha256"]))
        rate_zip = zip_records(folder, filenames, symbol + "-fundingRate-2026-11.zip")
        checks = {
            int(x["calc_time"]): Decimal(x["last_funding_rate"])
            for x in rate_zip
            if DAY * 1000 <= int(x["calc_time"]) < (DAY + 86400) * 1000
        }
        assert len(rates) == len(checks) == 3
        for entry in rates:
            assert entry["symbol"] == symbol and Decimal(entry["markPrice"]) > 0
            assert checks[int(entry["fundingTime"])] == Decimal(entry["fundingRate"])
        funding[pair] = rates

        filename = symbol + "-quotes.csv.gz"
        verified(folder / filename, filenames[filename]["sha256"])
        points, prev = {}, None
        decisions = iter((DAY + i * 60) * US for i in range(300, 1441))
        decision = next(decisions)
        with gzip.open(folder / filename, "rt", newline="") as source:
            for count, row in enumerate(csv.DictReader(source), start=1):
                timestamp, receipt = int(row["timestamp"]), int(row["local_timestamp"])
                if prev is not None:
                    assert prev[1] <= receipt
                assert row["symbol"] == symbol and row["exchange"] == "binance-futures"
                assert timestamp <= receipt
                while decision is not None and decision < receipt:
                    assert prev is not None
                    points[decision // US] = prev
                    decision = next(decisions, None)
                prev = timestamp, receipt, row["bid_price"], row["ask_price"]
        while decision is not None:
            assert prev[1] <= decision
            points[decision // US] = prev
            decision = next(decisions, None)
        assert len(points) == 1141
        for t, (timestamp, receipt, bid, ask) in points.items():
            assert 0 < Decimal(bid) < Decimal(ask)
            assert timestamp <= receipt <= t * US
        books[pair], counts[pair] = points, count
    return candles, funding, books, counts


class ReplayProvider:
    now = DAY
    lag = "ETH-USDT"
    lag_seconds = 0

    def __init__(self, connector, candles, books):
        self.connector = connector
        self.candles = candles
        self.books = books

    def time(self):
        return self.now

    def get_connector(self, name):
        assert name == "binance_perpetual"
        return self.connector

    def get_candles_df(self, connector_name, trading_pair, interval, max_records):
        self.get_connector(connector_name)
        assert interval == "1m"
        delay = self.lag_seconds if trading_pair == self.lag else 0
        eligible = (self.now - DAY - delay) // 60
        return self.candles[trading_pair].iloc[
            max(0, eligible - max_records) : eligible
        ]

    def get_price_by_type(self, connector_name, trading_pair, price_type):
        self.get_connector(connector_name)
        assert price_type.name == "MidPrice"
        _, _, bid, ask = self.books[trading_pair][self.now]
        return (Decimal(bid) + Decimal(ask)) / 2


async def rule_data(folder):
    metadata = json.loads(verified(folder / RULES[0], RULES[2]))
    use = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "POPCATUSDT"}
    rules = {}
    for raw in metadata["symbols"]:
        if raw["symbol"] in use:
            assert raw["status"] == "TRADING" and raw["contractType"] == "PERPETUAL"
            assert raw["marginAsset"] == "USDT"
            pair = raw["symbol"].replace("USDT", "-USDT")
            filters = {f["filterType"]: f for f in raw["filters"]}
            rules[pair] = SimpleNamespace(
                min_order_size=Decimal(filters["LOT_SIZE"]["minQty"]),
                min_price_increment=Decimal(filters["PRICE_FILTER"]["tickSize"]),
                min_base_amount_increment=Decimal(filters["LOT_SIZE"]["stepSize"]),
                min_notional_size=Decimal(filters["MIN_NOTIONAL"]["notional"]),
            )
    assert set(rules) == {"BTC-USDT", "ETH-USDT", "SOL-USDT", "POPCAT-USDT"}
    assert [
        rules[p].min_notional_size for p in rules if p in ("SOL-USDT", "POPCAT-USDT")
    ] == [5, 5]
    assert rules["BTC-USDT"].min_notional_size == 50
    assert rules["ETH-USDT"].min_notional_size == 20
    return rules, metadata["serverTime"]


async def place(env, connector, config, multiple=1):
    proposal = vars(config).copy()
    proposal["amount"] *= multiple
    proposal["id"] = "witness"
    order = {}

    def capture(**params):
        assert not order
        order.update(params)
        return "offline-order"

    host = SimpleNamespace(
        config=SimpleNamespace(**proposal),
        entry_price=config.entry_price,
        logger=lambda: logging.getLogger("statarb5985"),
        is_perpetual=True,
        adjust_order_candidates=lambda name, candidates: candidates,
        place_order=capture,
    )
    await env["validate_sufficient_balance"](host)
    env["place_open_order"](host)
    assert host._open_order.order_id == "offline-order"
    assert order["order_type"].name == "LIMIT_MAKER"
    assert order["amount"] == proposal["amount"]
    assert order["price"] == config.entry_price
    assert order.pop("connector_name") == "binance_perpetual"
    connector.failure = connector.would_submit = None
    order["trade_type"] = order.pop("side")
    await connector._create_order(order_id="offline-order", **order)
    assert not connector._order_tracker.active_orders
    return connector.failure, connector.would_submit


def utc(second):
    return datetime.fromtimestamp(second, UTC).isoformat()


async def failure_modes(env, trees, config, controller):
    clock = []
    config.__class__.get_controller_class = lambda _: env["StatArb"]
    stub = SimpleNamespace(
        __controller_class_cache=SimpleNamespace(get_or_add=lambda *_: env["StatArb"]),
        backtesting_data_provider=SimpleNamespace(
            update_backtesting_time=lambda *args: clock.extend(args),
            initialize_trading_rules=lambda *_: None,
        ),
    )
    try:
        await env["run_backtesting"](stub, config, DAY, DAY + 86400)
    except AttributeError as error:
        assert "'StatArbConfig' object has no attribute 'connector_name'" in str(error)
        native = str(error)
    else:
        raise AssertionError(
            "Expected native engine to stop before multi-connector initialization"
        )
    assert clock == [DAY, DAY + 86400]

    controller.market_data_provider.now = DAY + 299 * 60
    try:
        await controller.update_processed_data()
    except TypeError as error:
        assert "cannot unpack non-iterable NoneType object" in str(error)
        warmup = str(error)
    else:
        raise AssertionError("Expected raw controller warm-up unpack error")

    engine = item(trees["backtesting_engine_base.py"].body, "BacktestingEngineBase")
    provider = item(
        trees["backtesting_data_provider.py"].body, "BacktestingDataProvider"
    )
    normalizer = ast.unparse(item(provider.body, "get_candles_df"))
    assert "self.start_time" in normalizer and "self.end_time" in normalizer
    engine_base = ast.unparse(engine)
    assert 'row["close_bt"]' in engine_base or "row['close_bt']" in engine_base
    return {
        "engine_config_error": native,
        "controller_short_history_error": warmup,
        "native_candle_window_uses_run_start_and_end": True,
        "native_price_row_single_market": True,
    }


async def evaluate(folder):
    env, trees, original = runtime(folder)
    manifest = market_manifest()
    candles, funding, books, book_counts = feed_data(folder, manifest)
    rules, metadata_clock = await rule_data(folder)
    connector = env["PerpetualDerivativePyBase"](rules, [env["OrderType"].LIMIT_MAKER])
    provider = ReplayProvider(connector, candles, books)
    cfg = env["StatArbConfig"](
        id="btc-eth-diagnostic",
        connector_pair_dominant=ConnectorPair(
            connector_name="binance_perpetual", trading_pair="BTC-USDT"
        ),
        connector_pair_hedge=ConnectorPair(
            connector_name="binance_perpetual", trading_pair="ETH-USDT"
        ),
    )
    assert set(cfg.model_dump()) == set(original.model_dump())
    changed = [k for k, v in cfg.model_dump().items() if v != original.model_dump()[k]]
    assert changed == ["id", "connector_pair_dominant", "connector_pair_hedge"]
    controller = env["StatArb"](cfg, market_data_provider=provider)
    assert (
        controller.theoretical_dominant_quote
        == controller.theoretical_hedge_quote
        == 50
    )
    assert connector.mode_calls == ["HEDGE", "HEDGE"]
    assert connector.leverage_calls == [["BTC-USDT", 20], ["ETH-USDT", 20]]
    diagnostics = await failure_modes(env, trees, cfg, controller)

    count, lag_matrix, first, examples, controls = Counter(), Counter(), {}, {}, []
    admitted, notionals, amounts = (
        Counter(),
        {p: [] for p in books},
        {p: [] for p in books},
    )
    max_age = {
        p: max(t * US - b[1] for t, b in points.items()) for p, points in books.items()
    }
    for i in range(300, 1441):
        now = provider.now = DAY + i * 60
        await controller.update_processed_data()
        data = controller.processed_data
        signal = data["signal"]
        count[signal] += 1
        actions = controller.determine_executor_actions()
        if signal != 0:
            assert len(actions) == 2
            configs = [action.executor_config for action in actions]
            assert [c.side.name for c in configs] == (
                ["BUY", "SELL"] if signal == 1 else ["SELL", "BUY"]
            )
            assert [c.trading_pair for c in configs] == ["BTC-USDT", "ETH-USDT"]
            first_observation = signal not in first
            if first_observation:
                first[signal] = {
                    "decision_utc": utc(now),
                    "z_score": str(data["z_score"]),
                    "ols_beta": float(data["beta"]),
                    "orders": [],
                }
            for c in configs:
                book = books[c.trading_pair][now]
                mid = (Decimal(book[2]) + Decimal(book[3])) / 2
                assert c.amount == cfg.min_amount_quote / mid
                side = 1 if c.side.name == "SELL" else -1
                assert c.entry_price == mid * (1 + side * cfg.quoter_spread)
                failure, accepted = await place(env, connector, c)
                assert accepted is None and failure is not None
                order, reason = failure
                notional = order["price"] * order["amount"]
                notionals[c.trading_pair].append(notional)
                amounts[c.trading_pair].append(c.amount)
                assert (
                    order["amount"] < rules[c.trading_pair].min_order_size
                    or notional < rules[c.trading_pair].min_notional_size
                )
                condition = (
                    "minimum order size"
                    if c.trading_pair == "BTC-USDT"
                    else "minimum notional size"
                )
                assert condition in reason
                admitted[f"{c.trading_pair} rejected {condition}"] += 1
                if first_observation:
                    first[signal]["orders"].append(
                        {
                            "pair": c.trading_pair,
                            "side": c.side.name,
                            "order_type": "LIMIT_MAKER",
                            "bid": book[2],
                            "ask": book[3],
                            "local_receipt_time_us": book[1],
                            "mid": str(mid),
                            "target_price": str(c.entry_price),
                            "base_amount": str(c.amount),
                            "quantized_price": str(order["price"]),
                            "quantized_amount": str(order["amount"]),
                            "quantized_notional": str(notional),
                            "reason": reason,
                        }
                    )
                    failure_control, accepted_control = await place(
                        env, connector, c, multiple=10
                    )
                    assert accepted_control is not None and failure_control is None
                    controls.append(
                        {
                            "pair": c.trading_pair,
                            "would_submit_amount": str(accepted_control["amount"]),
                        }
                    )
        else:
            assert actions == []
        if i > 300:
            provider.lag_seconds = 60
            try:
                _, lag_z = controller.get_spread_and_z_score()
            finally:
                provider.lag_seconds = 0
            lag_signal = int(lag_z > float(cfg.entry_threshold)) - int(
                lag_z < -float(cfg.entry_threshold)
            )
            lag_matrix[signal, lag_signal] += 1
            if signal != lag_signal and not examples:
                examples = {
                    "decision_utc": utc(now),
                    "synchronized_z_score": str(data["z_score"]),
                    "one_bar_lag_eth_z_score": str(lag_z),
                    "synchronized_signal": signal,
                    "one_bar_lag_eth_signal": lag_signal,
                    "newest_btc_bar_open_utc": utc(now - 60),
                    "newest_eth_bar_open_utc_in_lag_fixture": utc(now - 120),
                }

    assert count == {-1: 96, 0: 1039, 1: 6}
    assert admitted == {
        "BTC-USDT rejected minimum order size": 102,
        "ETH-USDT rejected minimum notional size": 102,
    }
    assert len(controls) == 4 and examples
    assert sum(lag_matrix.values()) == 1140
    return {
        "strategy_id": 5985,
        "coverage": [
            [
                5985,
                "pending",
                "The pinned native engine fails on the multi-market configuration. The exact controller with default numeric settings and a BTC/ETH Binance USD-M market substitution rejected all 204 simulated maker openings against the adjacent archived venue filters. A separately sourced executable BTC/ETH setting and closed paired lifecycle remain unverified.",
            ]
        ],
        "results": [],
        "commit": COMMIT,
        "source_files": {
            name: {
                "url": GH + path,
                "raw": f"https://raw.githubusercontent.com/hummingbot/hummingbot/{COMMIT}/{path}",
                "sha256": digest,
            }
            for name, (path, digest) in SOURCES.items()
        },
        "public_market_files": manifest,
        "prior_evidence": "research/hummingbot-round55-native-paths.json",
        "market_data": {
            "day": "2026-11-01 UTC",
            "candles_each_verified": 1440,
            "quotes_input_rows": book_counts,
            "book_sample_clock": "Last observed record with local receipt timestamp <= decision, across venue L1 snapshots only.",
            "synchronized_tick_count": 1141,
            "max_quote_receipt_age_us": max_age,
            "decision_window": [utc(DAY + 300 * 60), utc(DAY + 86400)],
            "candle_clock": "Both legs use candle close <= decision; open timestamp+60 seconds, 300-bar trailing windows.",
            "filter_archive_capture_utc": "2026-10-31T01:49:45Z",
            "filter_server_clock_utc": utc(metadata_clock / 1000),
            "filters": {
                p: {k: str(v) for k, v in vars(rule).items()}
                for p, rule in rules.items()
            },
            "funding_rates_cross_checked_binance_api_and_daily_slice_of_monthly_zip": funding,
        },
        "published_config": original.model_dump(mode="json"),
        "diagnostic_config": cfg.model_dump(mode="json"),
        "diagnostic_assumptions": [
            "Only symbol substitution and ID changed. Original author config trades SOL-USDT/POPCAT-USDT, both $5 archived minimums.",
            "Flat inventory and zero active tracked orders at each minute; every exact proposed order failed the deterministic offline connector gate. Budget check uses pass-through positive amount, isolating venue minima while asserting no account balance or margin.",
            "This is a one-minute closed-bar signal and quote-admission diagnostic. Refresh/cooldown, queue position, fees, liquidation, margin, position and funding cash flows require admitted paired executions, which this witness has none of.",
            "R55 single-market engine limitations remain; the replay attaches deterministic offline scaffolding to the exact hashed methods rather than resuming a live Hummingbot runner.",
            "Reported funding observations are public rates, not cash flows. No funding-adjustment method is called by this pinned controller.",
            "A ten-times-size fixture only confirms that connector test callback is reachable under altered size. It supplies no trade or strategy result.",
        ],
        "diagnostics": diagnostics,
        "synchronized_replay": {
            "signals": {str(k): v for k, v in sorted(count.items())},
            "admission": dict(admitted),
            "admitted_default_orders": 0,
            "original_base_amount_intervals": {
                p: [str(min(v)), str(max(v))] for p, v in amounts.items()
            },
            "quantized_notional_intervals_usdt": {
                p: [str(min(v)), str(max(v))] for p, v in notionals.items()
            },
            "first_by_nonzero_signal": {str(k): v for k, v in sorted(first.items())},
            "larger_size_route_controls": controls,
        },
        "one_closed_eth_bar_delayed_diagnostic": {
            "method": "Both price vectors hold 300 bars, but ETH last bar is delayed exactly 1m. Source slices by vector index without joining on timestamps.",
            "matrix_synchronized_then_lagged_signal": {
                f"{a} -> {b}": n for (a, b), n in sorted(lag_matrix.items())
            },
            "changed_signals": sum(n for (a, b), n in lag_matrix.items() if a != b),
            "first_example": examples,
        },
        "versions": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit-learn": sklearn.__version__,
            "pydantic": pydantic.__version__,
        },
        "qualification_gap": (
            "An attributable published BTC/ETH pair deployment would supply executable quote size/price, both venues and "
            "the inventory/budget convention. A historical audited strategy result also needs synchronized multi-market order "
            "lifecycle, causal fee/funding execution and a supported queue/fill model after admission."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.inputs))
    path = ROOT / REPORT
    blob = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
    if args.build:
        path.write_bytes(blob)
    else:
        assert path.read_bytes() == blob
    print("OK", REPORT, sha(blob))
    replay = report["synchronized_replay"]
    print("signals", replay["signals"], "admission", replay["admission"])
    print(
        "lag changed",
        report["one_closed_eth_bar_delayed_diagnostic"]["changed_signals"],
    )


if __name__ == "__main__":
    main()
