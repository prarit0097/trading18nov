"""Verify pinned Hummingbot BollinGrid paths on causal Binance USD-M candles."""

import argparse
import ast
import asyncio
import csv
import gzip
import hashlib
import importlib.metadata
import io
import json
import logging
import math
import re
import textwrap
import typing
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, DivisionByZero
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pandas_ta
import pydantic
from pydantic_core.core_schema import ValidationInfo

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
REPORT = "nonpine-round68-hummingbot-bollingrid-5965.json"
COMPANION = "nonpine-round68-hummingbot-bollingrid-5965-compatible-workbook.json"
DAY = 1793491200
US = 1_000_000
V2 = "hummingbot/strategy_v2/"
GH = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
SOURCE = {
    "bollingrid.py": (
        "controllers/directional_trading/bollingrid.py",
        "93cb8ef5837ce655579800dbfe45fb2013e4d451fdc22d36364f7bb4ed3960ff",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "controller_base.py": (
        V2 + "controllers/controller_base.py",
        "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    ),
    "directional_trading_controller_base.py": (
        V2 + "controllers/directional_trading_controller_base.py",
        "6ad92a3a2948646dcf7ad2063d2639bc4e353c70b797ed58dc8dd40a781d6856",
    ),
    "grid_executor.py": (
        V2 + "executors/grid_executor/grid_executor.py",
        "db4c0eebc2bc4f011691357f13fad8706cf461ad0b45d8e2b4e71ddd78fa0240",
    ),
    "grid_executor_data.py": (
        V2 + "executors/grid_executor/data_types.py",
        "2be2c43f6bfb8693fe7888db363379b77d7d7dce3861b1ecaf4810794c3ff9bd",
    ),
    "grid_executor_simulator.py": (
        V2 + "backtesting/executors_simulator/grid_executor_simulator.py",
        "05e917c3c1d8770959864b2d04e483c53946111411c890fc6653cb834609d211",
    ),
    "position_executor_data.py": (
        V2 + "executors/position_executor/data_types.py",
        "54f4b904726db51de8ce7e0221f4c09e46b780aeb0b1dac15f7465fa246a563f",
    ),
    "executor_config_base.py": (
        V2 + "executors/data_types.py",
        "9f9c60a70e25e7dee4288bbfcef43a228ffe7e2ae544fd19943e5df4b09a3b1a",
    ),
    "common_utils.py": (
        V2 + "utils/common.py",
        "878e6598793af9406ee6817c6950d1fbed0b2fd59aef1f44a04e3a8f45d81b00",
    ),
    "distributions.py": (
        V2 + "utils/distributions.py",
        "89ea79975024c0e087e97c01f812babf17ff6992b55d2604b5122774cb29f03f",
    ),
    "validation.py": (
        V2 + "executors/validation.py",
        "31ca6612070fdd46816625a93458e1a5e11709ce5a47c7f289f1bcc19999e09b",
    ),
    "executors_model.py": (
        V2 + "models/executors.py",
        "bb567313b858df2f908f7570199ff661b3f353d51fa6692ec40476ddeda584d6",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "backtesting_engine_base.py": (
        V2 + "backtesting/backtesting_engine_base.py",
        "850265b79f666c0df3e66ed4677b7156d81c413813b4559c8b526260abcfa308",
    ),
    "backtesting_data_provider.py": (
        V2 + "backtesting/backtesting_data_provider.py",
        "e1060d4bc0d32621aa7d58f87f37a649a609fe7dff9ed997bc4038533b9478e7",
    ),
    "environment.yml": (
        "setup/environment.yml",
        "db3199e5391973c914d2707693ab44e3e7444843551e0957dd84a0f71ee508a8",
    ),
}
CANDLES = {
    "WLDUSDT": "8c6cccaacf8812404b66800796da8b7240ca8b02b5fc438703a1a9496fc6ac3d",
    "BTCUSDT": "6168b1417396adb02b85640af8cbf1b493382907322e30df96494f6a28084070",
    "ETHUSDT": "e72162c119ad0dcf415e1362479d5710ba913c629b0ccb8334ed73aeca39e681",
}
MARKET = {
    "binance-futures-rules-20261031.json": {
        "url": "https://web.archive.org/web/20261031014945id_/https://fapi.binance.com/fapi/v1/exchangeInfo",
        "sha256": "eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1",
    },
    "ETHUSDT-quotes.csv.gz": {
        "url": "https://datasets.tardis.dev/v1/binance-futures/quotes/2026/11/01/ETHUSDT.csv.gz",
        "sha256": "798bbed224a71fef1e4ece89d2c5255d6cd0526efd43c01d1f55b3b4a26cec7b",
    },
    "ETHUSDT-aggTrades-2026-11-01.zip": {
        "url": "https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2026-11-01.zip",
        "sha256": "0364d84c58b57a79d0ab069611a40b1c17e455587a20cdb17d2c9f814f5d446c",
    },
    "ETHUSDT-funding.json": {
        "url": "https://fapi.binance.com/fapi/v1/fundingRate?symbol=ETHUSDT&startTime=1793491200000&endTime=1793577599999",
        "sha256": "537ad8d20c1f2ca42c30d50faa13fb285fd4312a31a18ae4706922e4f19bb1a1",
    },
}
for symbol, digest in CANDLES.items():
    name = f"{symbol}-3m-2026-11-01.zip"
    MARKET[name] = {
        "url": f"https://data.binance.vision/data/futures/um/daily/klines/{symbol}/3m/{name}",
        "sha256": digest,
    }


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path, digest):
    data = path.read_bytes()
    assert sha(data) == digest, path
    return data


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

    exec(  # noqa: S102 - exact hash-pinned source is isolated in this offline verifier.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        env,
    )


def host_class(name, base, nodes):
    return ast.fix_missing_locations(
        ast.ClassDef(
            name=name,
            bases=[ast.Name(id=base, ctx=ast.Load())],
            keywords=[],
            body=nodes,
            decorator_list=[],
            type_params=[],
        )
    )


class ControllerBase:
    def __init__(self, config, market_data_provider, actions_queue=None):
        self.config = config
        self.market_data_provider = market_data_provider
        self.actions_queue = actions_queue
        self.executors_info = []
        self.processed_data = {}


class Simulation(pydantic.BaseModel):
    config: object
    executor_simulation: object
    close_type: object


class Provider:
    alias_columns = False
    now = DAY

    def __init__(self, frame):
        self.frame = frame
        self.length = 0

    def initialize_rate_sources(self, _pairs):
        pass

    def time(self):
        return self.now

    def get_candles_df(self, connector_name, trading_pair, interval, max_records):
        assert (
            connector_name == "binance_perpetual"
            and trading_pair == self.pair
            and interval == "3m"
        )
        frame = self.frame.iloc[max(0, self.length - max_records) : self.length].copy()
        if self.alias_columns:
            bands = pandas_ta.bbands(
                frame["close"], length=max_records, lower_std=2.0, upper_std=2.0
            )
            for name in ("BBP", "BBB"):
                frame[f"{name}_{max_records}_2.0"] = bands[
                    f"{name}_{max_records}_2.0_2.0"
                ]
        return frame

    def get_price_by_type(self, connector_name, trading_pair, price_type):
        assert (
            connector_name == "binance_perpetual"
            and trading_pair == self.pair
            and price_type.name == "MidPrice"
        )
        return self.mid


def runtime(folder):
    env = dict(globals())
    env.update(
        {
            "BaseModel": pydantic.BaseModel,
            "Enum": Enum,
            "math": math,
            "ValidationInfo": ValidationInfo,
            "Field": pydantic.Field,
            "ConfigDict": pydantic.ConfigDict,
            "field_validator": pydantic.field_validator,
            "model_validator": pydantic.model_validator,
            **{
                name: getattr(typing, name)
                for name in (
                    "Dict",
                    "List",
                    "Literal",
                    "Optional",
                    "Sequence",
                    "Set",
                    "Tuple",
                    "Union",
                )
            },
            "BaseClientModel": pydantic.BaseModel,
            "ConnectorPair": SimpleNamespace,
            "CandlesConfig": SimpleNamespace,
            "PerpetualOrderCandidate": SimpleNamespace,
            "OrderCandidate": SimpleNamespace,
            "TrackedOrder": SimpleNamespace,
            "CreateExecutorAction": SimpleNamespace,
            "ExecutorSimulation": Simulation,
            "ExecutorSimulatorBase": object,
        }
    )
    files = {name: load(folder / name, digest) for name, (_, digest) in SOURCE.items()}
    trees = {
        name: ast.parse(data, filename=name)
        for name, data in files.items()
        if name.endswith(".py")
    }

    def pick(name, *members, parent=None):
        nodes = (
            trees[name].body if parent is None else item(trees[name].body, parent).body
        )
        return [item(nodes, member) for member in members]

    def use(name, *members, parent=None):
        bind(pick(name, *members, parent=parent), name, env)

    use(
        "trade_common.py",
        "TradeType",
        "PositionMode",
        "PositionAction",
        "OrderType",
        "PriceType",
    )
    use("executors_model.py", "CloseType")
    use("common_utils.py", "parse_enum_value")
    validation = trees["validation.py"].body
    bind(
        [
            n
            for n in validation
            if isinstance(n, (ast.FunctionDef, ast.Assign, ast.AnnAssign))
        ],
        "validation.py",
        env,
    )
    for file, cls, base, subset in (
        ("client_config.py", "BaseClientModel", "BaseModel", ("model_config",)),
        (
            "controller_base.py",
            "ControllerConfigBase",
            "BaseClientModel",
            ("model_config", "id", "total_amount_quote"),
        ),
        (
            "executor_config_base.py",
            "ExecutorConfigBase",
            "BaseModel",
            ("id", "type", "timestamp", "controller_id"),
        ),
    ):
        bind([host_class(cls, base, pick(file, *subset, parent=cls))], file, env)
    use("controller_base.py", "filter_executors", parent="ControllerBase")
    ControllerBase.filter_executors = env["filter_executors"]
    use("position_executor_data.py", "TrailingStop", "TripleBarrierConfig")
    use("grid_executor_data.py", "GridLevelStates", "GridLevel", "GridExecutorConfig")
    use(
        "directional_trading_controller_base.py",
        "DirectionalTradingControllerConfigBase",
        "DirectionalTradingControllerBase",
    )
    use("bollingrid.py", "BollinGridControllerConfig", "BollinGridController")
    bind(
        [
            host_class(
                "Distributions",
                "object",
                pick("distributions.py", "linear", parent="Distributions"),
            )
        ],
        "distributions.py",
        env,
    )
    use("grid_executor_simulator.py", "GridExecutorSimulation", "GridExecutorSimulator")
    for name in (
        "TrailingStop",
        "TripleBarrierConfig",
        "GridLevel",
        "GridExecutorConfig",
        "BollinGridControllerConfig",
        "GridExecutorSimulation",
    ):
        env[name].model_rebuild(_types_namespace=env)
    use(
        "grid_executor.py",
        "_generate_grid_levels",
        "_get_open_order_candidate",
        "_get_close_order_candidate",
        "get_take_profit_price",
        "get_open_orders_to_create",
        "_filter_levels_by_activation_bounds",
        "_sort_levels_by_proximity",
        "control_triple_barrier",
        "take_profit_condition",
        "stop_loss_condition",
        "limit_price_condition",
        "trailing_stop_condition",
        "update_position_metrics",
        "place_close_order_and_cancel_open_orders",
        "update_realized_pnl_metrics",
        "end_time",
        "is_expired",
        parent="GridExecutor",
    )
    method = re.search(
        r"^    cdef object c_quantize_order_amount\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
        files["connector_base.pyx"].decode(),
        re.MULTILINE,
    )
    code = "def quantize_order_amount(self, trading_pair, amount):\n" + textwrap.indent(
        textwrap.dedent(method.group(1)), "    "
    )
    env["s_decimal_0"] = Decimal(0)
    bind(ast.parse(code).body, "connector_base.pyx", env)
    return env, trees


def load_candles(folder, symbol):
    filename = f"{symbol}-3m-2026-11-01.zip"
    digest = MARKET[filename]["sha256"]
    assert (folder / (filename + ".CHECKSUM")).read_text().split()[0] == digest
    with ZipFile(io.BytesIO(load(folder / filename, digest))) as archive:
        rows = list(
            csv.DictReader(io.StringIO(archive.read(archive.namelist()[0]).decode()))
        )
    assert len(rows) == 480
    for i, row in enumerate(rows):
        assert int(row["open_time"]) == (DAY + i * 180) * 1000
        assert int(row["close_time"]) == int(row["open_time"]) + 179999
        assert int(row["count"]) > 0
    return pd.DataFrame(
        {
            "timestamp": [(int(x["close_time"]) + 1) // 1000 for x in rows],
            **{
                name: [float(x[name]) for x in rows]
                for name in ("open", "high", "low", "close", "volume")
            },
        }
    )


def rules(folder):
    name = "binance-futures-rules-20261031.json"
    raw = json.loads(load(folder / name, MARKET[name]["sha256"]))
    output = {}
    for info in raw["symbols"]:
        symbol = info["symbol"]
        if symbol not in CANDLES:
            continue
        assert info["status"] == "TRADING" and info["contractType"] == "PERPETUAL"
        rows = {x["filterType"]: x for x in info["filters"]}
        output[symbol] = SimpleNamespace(
            min_notional_size=Decimal(rows["MIN_NOTIONAL"]["notional"]),
            min_base_amount_increment=Decimal(rows["LOT_SIZE"]["stepSize"]),
            min_price_increment=Decimal(rows["PRICE_FILTER"]["tickSize"]),
            min_order_size=Decimal(rows["LOT_SIZE"]["minQty"]),
            market_min_amount=Decimal(rows["MARKET_LOT_SIZE"]["minQty"]),
            market_amount_increment=Decimal(rows["MARKET_LOT_SIZE"]["stepSize"]),
        )
    assert set(output) == set(CANDLES)
    return output


def config_replay(env, frame, symbol):
    market = symbol.replace("USDT", "-USDT")
    cfg = env["BollinGridControllerConfig"](
        id=market, trading_pair=market, candles_connector="", candles_trading_pair=""
    )
    assert (
        cfg.candles_connector == cfg.connector_name
        and cfg.candles_trading_pair == cfg.trading_pair
    )
    provider = Provider(frame)
    provider.pair = market
    controller = env["BollinGridController"](cfg, market_data_provider=provider)
    return cfg, controller, provider


def ladder(env, config, rule, mid):
    state = SimpleNamespace(
        config=config,
        trading_rules=rule,
        get_price=lambda *_: mid,
        logger=lambda: logging.getLogger("bollingrid5965"),
    )
    return env["_generate_grid_levels"](state)


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


async def scan(env, folder, rule_data):
    summary, candidates, frames = {}, {}, {}
    for symbol in CANDLES:
        frame = frames[symbol] = load_candles(folder, symbol)
        cfg, controller, provider = config_replay(env, frame, symbol)
        counters, witnesses, short_configs = Counter(), {}, []
        full_bar = frame.iloc[cfg.bb_length - 1]
        provider.now, provider.length, provider.mid = (
            int(full_bar.timestamp),
            cfg.bb_length,
            Decimal(str(full_bar.close)),
        )
        expected = f"BBP_{cfg.bb_length}_{cfg.bb_std}"
        raw = provider.get_candles_df(
            cfg.candles_connector, cfg.candles_trading_pair, cfg.interval, cfg.bb_length
        )
        raw.ta.bbands(length=cfg.bb_length, std=cfg.bb_std, append=True)
        columns = [name for name in raw.columns if name.startswith("BB")]
        assert expected not in raw.columns and f"{expected}_{cfg.bb_std}" in raw.columns
        try:
            await controller.update_processed_data()
        except KeyError as error:
            assert error.args == (expected,)
            witnesses["as_published_full_window_runtime_error"] = {
                "when": utc(provider.now),
                "complete_bars": provider.length,
                "error": str(error),
                "indicator_columns": columns,
            }
        else:
            raise AssertionError(
                "Expected missing Bollinger column with pinned-compatible wheel"
            )
        provider.alias_columns = True
        for n in range(cfg.bb_length, len(frame) + 1):
            bar = frame.iloc[n - 1]
            provider.now, provider.length, provider.mid = (
                int(bar.timestamp),
                n,
                Decimal(str(bar.close)),
            )
            await controller.update_processed_data()
            features = controller.processed_data["features"]
            for name in ("BBP", "BBB"):
                pd.testing.assert_series_equal(
                    features[f"{name}_{cfg.bb_length}_{cfg.bb_std}"],
                    features[f"{name}_{cfg.bb_length}_{cfg.bb_std}_{cfg.bb_std}"],
                    check_names=False,
                )
            signal = int(controller.processed_data["signal"])
            if not signal:
                counters["neutral"] += 1
                continue
            counters["long_signals" if signal > 0 else "short_signals"] += 1
            params = controller.processed_data["grid_params"]
            direction = "long" if signal > 0 else "short"
            actions = controller.determine_executor_actions()
            assert len(actions) == 1
            if signal > 0:
                assert (
                    params["limit_price"] < params["start_price"] < params["end_price"]
                )
            else:
                assert (
                    params["start_price"] < params["end_price"] < params["limit_price"]
                )
            packet = actions[0].executor_config
            assert packet.triple_barrier_config.open_order_type.name == "MARKET"
            assert packet.triple_barrier_config.take_profit_order_type.name == "LIMIT"
            assert abs(packet.total_amount_quote - Decimal(50)) < Decimal("1e-24")
            try:
                levels = ladder(env, packet, rule_data[symbol], provider.mid)
            except DivisionByZero as error:
                assert "DivisionByZero" in str(error) or "division by zero" in str(
                    error
                )
                counters[f"{direction}_ladder_division_by_zero"] += 1
                witnesses.setdefault(
                    f"{direction}_ladder_division_by_zero",
                    {
                        "when": utc(provider.now),
                        "error": str(error),
                        "grid_step_fraction": str(
                            (packet.end_price - packet.start_price) / packet.start_price
                        ),
                        "minimum_step": str(packet.min_spread_between_orders),
                    },
                )
                continue
            counters[f"{direction}_constructed_ladder"] += 1
            total = sum(x.amount_quote for x in levels)
            if total > packet.total_amount_quote:
                counters[f"{direction}_ladder_above_allocation"] += 1
                witnesses.setdefault(
                    f"{direction}_ladder_above_allocation",
                    {
                        "when": utc(provider.now),
                        "total_grid_requested_quote": str(total),
                        "allocated_quote": str(packet.total_amount_quote),
                    },
                )
            if len(levels) == 1:
                counters[f"{direction}_single_level_ladder"] += 1
            witnesses.setdefault(
                f"{direction}_constructed_ladder",
                {
                    "when": utc(provider.now),
                    "levels": [str(x.price) for x in levels],
                    "allocated_quote": str(packet.total_amount_quote),
                    "requested_quote": str(total),
                },
            )
            short_configs.append((packet, provider.mid))
        for direction in ("long", "short"):
            assert (
                counters[f"{direction}_signals"]
                == counters[f"{direction}_ladder_division_by_zero"]
                + counters[f"{direction}_constructed_ladder"]
            )
        summary[symbol] = {
            "counters": dict(counters),
            "witnesses": witnesses,
            "configured": cfg.model_dump(mode="json", warnings=False),
        }
        candidates[symbol] = short_configs
    return summary, candidates, frames


def book_snapshot(folder, when):
    name = "ETHUSDT-quotes.csv.gz"
    load(folder / name, MARKET[name]["sha256"])
    previous = None
    with gzip.open(folder / name, "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance-futures" and row["symbol"] == "ETHUSDT"
            exchange, receipt = int(row["timestamp"]), int(row["local_timestamp"])
            assert exchange <= receipt
            if previous:
                assert previous["receipt_us"] <= receipt
            current = {
                "exchange_us": exchange,
                "receipt_us": receipt,
                **{
                    k: Decimal(row[k])
                    for k in ("bid_price", "ask_price", "bid_amount", "ask_amount")
                },
            }
            if receipt > when * US:
                assert previous is not None and previous["receipt_us"] <= when * US
                return previous, current
            previous = current
    raise ValueError("Missing next post-decision book update")


def defaults_and_dependency(folder, env):
    yaml = (folder / "environment.yml").read_text()
    assert "pandas-ta>=0.4.71b" in yaml and "pandas>=2.3.2" in yaml
    package = "pandas_ta-0.4.71b0-py3-none-any.whl"
    digest = "b1f37831811462685be3ef456cfebc0615ce9c8a4eb31bbaa6b341e1a7767a84"
    wheel = load(folder / package, digest)
    package_json = "pypi-pandas-ta.json"
    package_metadata = json.loads(
        load(
            folder / package_json,
            "b50bd276acd7a8e6aa567102a7b77adea470a39a4640c9753f599e1118916d9f",
        )
    )
    released = next(x for x in package_metadata["urls"] if x["filename"] == package)
    assert released["digests"]["sha256"] == digest
    assert (
        package_metadata["info"]["version"]
        == importlib.metadata.version("pandas-ta")
        == "0.4.71b0"
    )
    # Bind the two executed indicator files to the public wheel.
    with ZipFile(io.BytesIO(wheel)) as archive:
        for path in ("volatility/bbands.py", "core.py"):
            local_file = Path(pandas_ta.__file__).parent / path
            assert archive.read("pandas_ta/" + path) == local_file.read_bytes()
    config = env["BollinGridControllerConfig"](id="raw-published-default")
    assert (
        config.trading_pair == "WLD-USDT"
        and config.connector_name == "binance_perpetual"
    )
    assert config.candles_connector is None and config.candles_trading_pair is None
    assert config.interval == "3m" and config.total_amount_quote == 100
    market_addendum = {
        package: {"url": released["url"], "sha256": digest},
        package_json: {
            "url": "https://pypi.org/pypi/pandas-ta/0.4.71b0/json",
            "sha256": "b50bd276acd7a8e6aa567102a7b77adea470a39a4640c9753f599e1118916d9f",
        },
    }
    return config.model_dump(mode="json", warnings=False), market_addendum


def execution_witness(env, folder, configs, frame, rule):
    config, _ = next((c, m) for c, m in configs if c.side.name == "BUY")
    previous, following = book_snapshot(folder, int(config.timestamp))
    mid = (previous["bid_price"] + previous["ask_price"]) / 2
    assert 0 < previous["bid_price"] < previous["ask_price"]
    assert config.limit_price < mid < config.end_price
    levels = ladder(env, config, rule, mid)
    assert len(levels) == 1
    level = levels[0]
    state = SimpleNamespace(
        config=config,
        mid_price=mid,
        current_open_quote=previous["bid_price"],
        is_perpetual=True,
        max_open_creation_timestamp=0,
        c_get_order_size_quantum=lambda *_: rule.min_base_amount_increment,
        _strategy=SimpleNamespace(current_timestamp=config.timestamp),
        levels_by_state={
            env["GridLevelStates"].NOT_ACTIVE: levels,
            env["GridLevelStates"].OPEN_ORDER_PLACED: [],
        },
    )
    state._filter_levels_by_activation_bounds = lambda: env[
        "_filter_levels_by_activation_bounds"
    ](state)
    state._sort_levels_by_proximity = lambda x: env["_sort_levels_by_proximity"](
        state, x
    )
    assert env["get_open_orders_to_create"](state) == levels
    order = env["_get_open_order_candidate"](state, level)
    assert order.order_type.name == "MARKET" and not order.is_maker
    amount = env["quantize_order_amount"](state, config.trading_pair, order.amount)
    assert (
        amount >= rule.min_order_size
        and amount * previous["ask_price"] >= rule.min_notional_size
    )
    assert min(previous["ask_amount"], following["ask_amount"]) >= amount
    forward_bars = frame[frame.timestamp > config.timestamp]
    sim = env["GridExecutorSimulator"]().simulate(
        forward_bars.astype({"timestamp": float}).set_index("timestamp", drop=False),
        config,
        0.0005,
        trading_rules=rule,
    )
    events = sim.fill_events
    opens = [x for x in events if x["side"] == "entry"]
    assert not opens or (
        opens[0]["timestamp"] > config.timestamp
        and Decimal(str(opens[0]["price"])) != previous["ask_price"]
    )
    sim_raw = (folder / "grid_executor_simulator.py").read_text()
    assert "entry_hit = low_price <= level_price" in sim_raw
    assert "fees = trade_cost * amount_quote * 2" in sim_raw
    assert "order_frequency" not in sim_raw and "max_orders_per_batch" not in sim_raw
    return {
        "decision": utc(config.timestamp),
        "applicable_scope": "ETHUSDT, first constructed long after alias compatibility fixture, one exact native grid with empty inventory and order list.",
        "mid_price": str(mid),
        "raw_grid_level_price": str(level.price),
        "first_native_order_type": order.order_type.name,
        "first_native_order_is_maker": order.is_maker,
        "first_native_requested_qty_eth": str(order.amount),
        "first_native_quantized_qty_eth": str(amount),
        "native_market_quote_witness": {
            stage: {k: str(v) for k, v in book.items()}
            for stage, book in (
                ("last_observed_by_decision", previous),
                ("first_observed_after_decision", following),
            )
        },
        "simulator_next_completed_bar_only": True,
        "candle_simulator_first_open": (
            {**opens[0], "timestamp_utc": utc(opens[0]["timestamp"])} if opens else None
        ),
        "candle_simulator_close_type": sim.close_type.name,
        "candle_simulator_open_model": "Passive OHLC low/high touch of grid level, independent of native order type.",
        "difference": "The offered ETH ask can accommodate the exact market buy at the modeled decision boundary. Native live routing is a market buy, while candle-only simulation uses grid-price touches and a flat fee twice on entry notional.",
    }


async def evaluate(folder):
    env, _ = runtime(folder)
    raw_config, addendum = defaults_and_dependency(folder, env)
    rule_data = rules(folder)
    asset_data, candidates, frames = await scan(env, folder, rule_data)
    witness = execution_witness(
        env, folder, candidates["ETHUSDT"], frames["ETHUSDT"], rule_data["ETHUSDT"]
    )
    partial_lifecycle = compatibility_lifecycle(
        env, folder, candidates["ETHUSDT"], rule_data["ETHUSDT"]
    )
    return {
        "strategy_id": 5965,
        "coverage": [
            [
                5965,
                "pending",
                "Pinned BollinGrid asks pandas-ta for an unavailable Bollinger column and stops with KeyError given the compatible public release. After an explicit column-alias diagnostic, 75/75 BTC grids exceed allocation and 31/67 ETH grids fail construction. The native market opening differs from OHLC touch simulation. No supported source-faithful closed P&L.",
            ]
        ],
        "results": [],
        "commit": COMMIT,
        "source_files": {
            name: {"url": GH + path, "sha256": digest}
            for name, (path, digest) in SOURCE.items()
        },
        "public_market_files": {**MARKET, **addendum},
        "source_config_defaults": raw_config,
        "config_input_note": "Pass explicit blank candle source fields as prompted so the pinned validators resolve from parent settings. Omitting both fields leaves None under exact model defaults.",
        "signal_window": "2026-11-01 UTC, 480 source-verified 3m candles per symbol, 381 causal fresh 100-candle windows per symbol. Candle available at close_time + 1 millisecond.",
        "diagnostic_assumptions": [
            "The exact compatible wheel emits asymmetric-name BBP and BBB columns. Independently observed aliases are inserted only in the diagnostic provider while leaving hashed controller methods unchanged.",
            "WLDUSDT uses the published market. BTCUSDT and ETHUSDT change only pair and config ID and use explicitly blank candle inputs to match the prompt path. Signal-to-ladder checks initialize independently flat at each cutoff. No claim about native order or wallet lifecycle across signals.",
            "Ladder sweep uses the just-completed candle close as a diagnostic proxy for grid-construction mid-price. The single ETH execution witness instead checks received top of book and exact native open candidate.",
            "Archived instrument filters captured 2026-10-31 01:49:45Z, served by venue snapshot 2026-10-30 09:29:36.477Z. Archive source is adjacent to the market-data date.",
            "One isolated compatibility lifecycle uses actual venue quote/trade inputs with documented timing and fee assumptions. It remains outside catalogue performance due to the upstream column incompatibility.",
        ],
        "pandas_ta_version": importlib.metadata.version("pandas-ta"),
        "pandas_version": pd.__version__,
        "numpy_version": np.__version__,
        "pydantic_version": pydantic.__version__,
        "archive_filters": {
            symbol: {k: str(v) for k, v in vars(vs).items()}
            for symbol, vs in rule_data.items()
        },
        "market_witnesses": asset_data,
        "execution_witness": witness,
        "compatibility_single_lifecycle": partial_lifecycle,
        "remaining_evidence": "An upstream-compatible indicator column schema or accepted source revision, validated executable BTC/ETH grid construction and venue-specific choices, plus a market/limit execution lifecycle replay with fees and risk.",
        "compatibility_alias_equality_checks": len(CANDLES) * 381 * 2,
        "fee_reference": "https://www.binance.com/en-AU/support/faq/detail/360033544231",
    }


def workbook_report(report, report_digest):
    scope = report["compatibility_single_lifecycle"]
    capital = Decimal(50)
    gross = Decimal(scope["gross_pnl_usdt"])
    net = Decimal(scope["net_pnl_usdt"])
    fees = Decimal(scope["fees_usdt"])
    assert gross - fees == net
    assert Decimal(scope["entry_notional_usdt"]) + fees < capital
    assert report["compatibility_alias_equality_checks"] == 2286
    # Fully closed equity has two observations: declared grid allocation and exit.
    gross_dd = max(Decimal(0), -gross)
    net_dd = max(Decimal(0), -net)
    coverage = (
        "One closed ETHUSDT Binance USD-M historical replay after dependency-only aliasing of "
        "BBP_100_2.0_2.0 to BBP_100_2.0 and BBB_100_2.0_2.0 to BBB_100_2.0. "
        "The aliases match the original indicator series numerically in 2,286 comparisons. "
        "As-published boot on the verified compatible wheel raises KeyError; BTC allocation and ETH "
        "narrow-grid failures remain. This row scores only the explicitly compatible ETH lifecycle."
    )
    return {
        "coverage": [
            [5965, "Tested · Dependency-compatible ETH grid lifecycle", coverage]
        ],
        "results": [
            {
                "id": 5965,
                "period": "2026-11-01",
                "group": "Hummingbot · Dependency-compatible single-grid lifecycle",
                "market": "ETHUSDT perp",
                "currency": "USDT",
                "interval": "3m signal / 1s executor",
                "archive_interval": "Binance USD-M public BBO and aggregate trades",
                "exit": "Native 45m time limit, market close",
                "trades": 1,
                "unsettled": 0,
                "gross": float(gross),
                "after_fees": float(net),
                "net": float(net),
                "fees": float(fees),
                "execution": 0.0,
                "gross_wins": int(gross > 0),
                "fee_wins": int(net > 0),
                "net_wins": int(net > 0),
                "gross_dd": float(gross_dd),
                "fee_dd": float(net_dd),
                "net_dd": float(net_dd),
                "net_dd_pct": float(net_dd / capital),
            }
        ],
        "basis": {
            "original_pinned_status": "KeyError under the verified environment-compatible public wheel.",
            "compatibility_scope": "Only two exact indicator-column aliases, without numerical or execution-rule changes. First surviving ETH long fixed before reveals. One scope, one completed modeled lifecycle.",
            "drawdown": "Closed equity basis. 50 USDT starting allocated grid quote capital, above verified 49.71098 USDT entry notional and both modeled fees. Positive single closed trade gives zero drawdown. The detailed evidence gives 1-second marked drawdown separately.",
            "capital_basis": "The authored 100 USDT amount is divided into two 50 USDT executor allocations. This single grid uses one allocation for closed equity P&L. No wallet balance inferred.",
            "execution_costs": "The retained open ask and close bid already include the quoted spread. No additional slippage estimate or separate execution expense was charged. Two taker fees; no overlapping funding settlement.",
            "detailed_report": REPORT,
            "detailed_report_sha256": report_digest,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.inputs))
    path = ROOT / REPORT
    blob = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    companion = (
        json.dumps(workbook_report(report, sha(blob)), sort_keys=True, indent=2) + "\n"
    ).encode()
    if args.build:
        path.write_bytes(blob)
        (ROOT / COMPANION).write_bytes(companion)
    else:
        assert path.read_bytes() == blob
        assert (ROOT / COMPANION).read_bytes() == companion
    print("OK", REPORT, sha(blob))
    print("OK", COMPANION, sha(companion))
    for symbol, row in report["market_witnesses"].items():
        print(symbol, row["counters"])
    print(
        "Book vs candle model",
        report["execution_witness"]["decision"],
        report["execution_witness"]["candle_simulator_first_open"],
    )


def book_ticks(folder, start, finish):
    key = "ETHUSDT-quotes.csv.gz"
    load(folder / key, MARKET[key]["sha256"])
    ticks, previous, second = {}, None, start
    running_max_ask = Decimal(0)
    with gzip.open(folder / key, "rt", newline="") as f:
        for row in csv.DictReader(f):
            if row["symbol"] != "ETHUSDT" or row["exchange"] != "binance-futures":
                raise ValueError("Unexpected market")
            receipt = int(row["local_timestamp"])
            exchange = int(row["timestamp"])
            assert exchange <= receipt
            quote = (
                receipt,
                exchange,
                Decimal(row["bid_price"]),
                Decimal(row["ask_price"]),
                Decimal(row["bid_amount"]),
                Decimal(row["ask_amount"]),
            )
            if previous:
                assert previous[0] <= receipt
            if start * US <= receipt <= (finish + 1) * US:
                running_max_ask = max(running_max_ask, quote[3])
            while second <= finish and receipt > second * US:
                assert previous is not None
                assert previous[2] < previous[3] and quote[2] < quote[3]
                ticks[second] = previous, quote
                second += 1
            if second > finish:
                break
            previous = quote
    assert len(ticks) == finish - start + 1
    return ticks, running_max_ask


def max_trade_price(folder, start, finish):
    key = "ETHUSDT-aggTrades-2026-11-01.zip"
    digest = MARKET[key]["sha256"]
    assert (folder / (key + ".CHECKSUM")).read_text().split()[0] == digest
    count, maximum, last_ms = 0, Decimal(0), 0
    with (
        ZipFile(io.BytesIO(load(folder / key, digest))) as z,
        z.open(z.namelist()[0]) as raw,
    ):
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf8")):
            if not row["transact_time"]:
                continue
            ms = int(row["transact_time"])
            assert ms >= last_ms
            last_ms = ms
            if ms > finish * 1000:
                break
            if ms >= start * 1000:
                count += 1
                maximum = max(maximum, Decimal(row["price"]))
    assert count > 0
    return count, maximum


def compatibility_lifecycle(env, folder, candidates, rule):
    # Select the first chronological long that actually built a grid; select before reading quotes.
    config, _ = next((cfg, mid) for cfg, mid in candidates if cfg.side.name == "BUY")
    signal_at = int(config.timestamp)
    horizon = signal_at + config.triple_barrier_config.time_limit
    start = signal_at + 1
    ticks, max_ask = book_ticks(folder, signal_at, horizon + 2)

    def mid(book):
        return (book[2] + book[3]) / 2

    levels = ladder(env, config, rule, mid(ticks[signal_at][0]))
    assert len(levels) == 1
    level = levels[0]
    in_seen, in_fill = ticks[start]
    assert in_seen[0] <= start * US < in_fill[0] < (start + 1) * US
    states = env["GridLevelStates"]
    state = SimpleNamespace(
        config=config,
        trading_rules=rule,
        c_get_order_size_quantum=lambda *_: rule.min_base_amount_increment,
        close_order_side=env["TradeType"].SELL,
        is_perpetual=True,
        _open_fee_in_base=False,
        _close_order=None,
        _strategy=SimpleNamespace(current_timestamp=start),
        max_open_creation_timestamp=0,
        position_pnl_pct=Decimal(0),
        levels_by_state={s: [level] if s == states.NOT_ACTIVE else [] for s in states},
        logger=lambda: logging.getLogger("bollingrid5965"),
    )
    state.mid_price = mid(in_seen)
    state.current_open_quote, state.current_close_quote = in_seen[2:4]
    state.end_time = env["end_time"].fget(state)
    state.is_expired = env["is_expired"].fget(state)
    for name in (
        "_filter_levels_by_activation_bounds",
        "_sort_levels_by_proximity",
        "stop_loss_condition",
        "limit_price_condition",
        "take_profit_condition",
        "trailing_stop_condition",
        "get_take_profit_price",
    ):
        setattr(state, name, getattr_binding(env[name], state))
    assert not env["control_triple_barrier"](state)
    assert env["get_open_orders_to_create"](state) == levels
    entry = env["_get_open_order_candidate"](state, level)
    assert entry.order_type.name == "MARKET" and entry.order_side.name == "BUY"
    size = env["quantize_order_amount"](state, config.trading_pair, entry.amount)
    assert size >= rule.min_order_size and size >= rule.market_min_amount
    assert size % rule.market_amount_increment == 0 and size > 0
    assert min(in_seen[5], in_fill[5]) >= size
    assert rule.min_notional_size <= entry.price * size <= config.total_amount_quote
    entered = in_fill[3]
    taker = Decimal("0.0005")
    buy_notional = entered * size
    buy_fee = taker * buy_notional
    assert rule.min_notional_size <= buy_notional <= config.total_amount_quote

    level.active_open_order = SimpleNamespace(
        order=SimpleNamespace(price=entry.price, amount=size),
        fee_asset="USDT",
        executed_amount_base=size,
        cum_fees_quote=buy_fee,
    )
    state.levels_by_state[states.NOT_ACTIVE] = []
    state.levels_by_state[states.OPEN_ORDER_FILLED] = [level]
    state.mid_price = mid(ticks[start + 1][0])
    state.current_close_quote = ticks[start + 1][0][3]
    tp = env["_get_close_order_candidate"](state, level)
    assert (
        tp.order_type.name == "LIMIT"
        and tp.order_side.name == "SELL"
        and tp.amount == size
    )
    limit_price = (tp.price // rule.min_price_increment) * rule.min_price_increment
    assert max_ask < limit_price
    trades, max_trade = max_trade_price(folder, start, horizon + 2)
    assert max_trade < limit_price
    level.active_close_order = SimpleNamespace(executed_amount_base=Decimal(0))
    state.levels_by_state[states.OPEN_ORDER_FILLED] = []
    state.levels_by_state[states.CLOSE_ORDER_PLACED] = [level]

    gross_stream, net_stream = [Decimal(0)], [Decimal(0)]
    triggered = None
    for second in range(start + 1, horizon + 1):
        seen, _ = ticks[second]
        state._strategy.current_timestamp = second
        state.mid_price = mid(seen)
        state.is_expired = env["is_expired"].fget(state)
        env["update_position_metrics"](state)
        assert state.position_size_base == size
        mark = seen[2]
        gross_stream.append((mark - entered) * size)
        net_stream.append(gross_stream[-1] - buy_fee - mark * size * taker)
        if env["control_triple_barrier"](state):
            triggered = second
            break
    assert triggered == horizon and state.close_type.name == "TIME_LIMIT"
    # A bounded deterministic cancellation-ack assumption lets the next grid tick submit the flattening market order.
    exit_at = triggered + 1
    out_seen, out_fill = ticks[exit_at]
    assert out_seen[0] <= exit_at * US < out_fill[0] < (exit_at + 1) * US
    assert min(out_seen[4], out_fill[4]) >= size
    state.cancel_open_orders = lambda: None
    order_out = {}

    def capture(**order):
        order_out.update(order)
        return "offline-close"

    state.place_order = capture
    env["RunnableStatus"] = SimpleNamespace(SHUTTING_DOWN=object())
    env["place_close_order_and_cancel_open_orders"](state, state.close_type)
    assert order_out["order_type"].name == "MARKET" and order_out["side"].name == "SELL"
    assert order_out["position_action"].name == "CLOSE" and order_out["amount"] == size

    exit_price = out_fill[2]
    sell_notional = exit_price * size
    assert sell_notional >= rule.min_notional_size
    sell_fee = sell_notional * taker
    fee_total = buy_fee + sell_fee
    gross, net = sell_notional - buy_notional, sell_notional - buy_notional - fee_total
    gross_stream.append(gross)
    net_stream.append(net)
    orders = [
        {
            "trade_type": "BUY",
            "executed_amount_quote": str(buy_notional),
            "cumulative_fee_paid_quote": str(buy_fee),
        },
        {
            "trade_type": "SELL",
            "executed_amount_quote": str(sell_notional),
            "cumulative_fee_paid_quote": str(sell_fee),
        },
    ]
    pnl_state = SimpleNamespace(
        _filled_orders=orders, _held_position_orders=[], _open_fee_in_base=False
    )
    env["update_realized_pnl_metrics"](pnl_state)
    assert pnl_state.realized_pnl_quote == net
    funding_key = "ETHUSDT-funding.json"
    rates = json.loads(load(folder / funding_key, MARKET[funding_key]["sha256"]))
    assert len(rates) == 3
    assert not any(
        in_fill[0] <= int(r["fundingTime"]) * 1000 <= out_fill[0] for r in rates
    )
    assert min(out_seen[4], out_fill[4]) >= size

    def maxdd(stream):
        peak = Decimal(0)
        draw = Decimal(0)
        for value in stream:
            peak = max(peak, value)
            draw = max(draw, peak - value)
        return draw

    def bbo_row(row):
        return dict(
            zip(
                ("receipt_us", "exchange_us", "bid", "ask", "bid_eth", "ask_eth"),
                [str(x) for x in row],
                strict=True,
            )
        )

    return {
        "status": "modeled complete lifecycle after indicator-column alias, outside as-published eligibility",
        "selection": "2026-11-01 first ETH-USDT long window for which the exact native grid constructor accepted a single level, fixed selection before quote outcomes.",
        "clock": "Signal only on closed bars; one-second GridExecutor ticks; first quote received after each modeled market submission is executable fill proxy with displayed quantity. Model assumes completion before next tick, a limit-cancel acknowledgment within one second and no other account positions.",
        "risk": "Source 20x leverage/50 USDT grid. Quote notional is verified against archive limits. Static sufficient collateral, no account balances or liquidation schedule estimated. One-grid mode with no overlapping campaign.",
        "entry_decision_utc": utc(signal_at),
        "entry_submitted_utc": utc(start),
        "entry_visible_before_submission": bbo_row(in_seen),
        "entry_fill_quote": bbo_row(in_fill),
        "take_profit_limit": str(limit_price),
        "take_profit_no_fill_print_count": trades,
        "take_profit_observed_highest_print": str(max_trade),
        "take_profit_observed_highest_ask": str(max_ask),
        "exit_reason": "TIME_LIMIT",
        "timeout_utc": utc(triggered),
        "exit_submitted_utc": utc(exit_at),
        "exit_visible_before_submission": bbo_row(out_seen),
        "exit_fill_quote": bbo_row(out_fill),
        "size_eth": str(size),
        "entry_price": str(entered),
        "exit_price": str(exit_price),
        "entry_notional_usdt": str(buy_notional),
        "gross_pnl_usdt": str(gross),
        "fees_usdt": str(fee_total),
        "fees_maker": "0 (the resting limit never reached executable price)",
        "fee_rate_taker": str(taker),
        "funding_usdt": "0 (verified against three dated funding settlement timestamps)",
        "net_pnl_usdt": str(net),
        "gross_wins": int(gross > 0),
        "net_wins": int(net > 0),
        "closed_trades": 1,
        "gross_marked_drawdown_usdt": str(maxdd(gross_stream)),
        "net_marked_drawdown_usdt": str(maxdd(net_stream)),
        "drawdown_scope": "Numbered one-second observations at executable bid with initial zero unrealized P&L. Net includes buy fee and modeled liquidation fee, plus final close fee.",
        "net_drawdown_fraction_of_50usdt_grid_allocation": str(
            maxdd(net_stream) / config.total_amount_quote
        ),
    }


def getattr_binding(method, obj):
    return method.__get__(obj)


if __name__ == "__main__":
    main()
