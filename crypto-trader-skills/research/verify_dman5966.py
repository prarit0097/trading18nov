import argparse
import ast
import asyncio
import dataclasses
import hashlib
import json
import sys
import typing
import warnings
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pydantic
from pydantic import BaseModel, ValidationError, json_schema
from pydantic_core import core_schema

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "dman-indicator-deps"))
import pandas_ta as ta

COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
SOURCE = {
    "client_config.py": "hummingbot/client/config/config_data_types.py",
    "controller_base.py": "hummingbot/strategy_v2/controllers/controller_base.py",
    "directional_trading_controller_base.py": "hummingbot/strategy_v2/controllers/directional_trading_controller_base.py",
    "dman_v3.py": "controllers/directional_trading/dman_v3.py",
    "candles_data_types.py": "hummingbot/data_feed/candles_feed/data_types.py",
    "executor_data_types.py": "hummingbot/strategy_v2/executors/data_types.py",
    "dca_data_types.py": "hummingbot/strategy_v2/executors/dca_executor/data_types.py",
    "dca_executor.py": "hummingbot/strategy_v2/executors/dca_executor/dca_executor.py",
    "dca_executor_simulator.py": "hummingbot/strategy_v2/backtesting/executors_simulator/dca_executor_simulator.py",
    "backtesting_engine_base.py": "hummingbot/strategy_v2/backtesting/backtesting_engine_base.py",
    "backtesting_data_provider.py": "hummingbot/strategy_v2/backtesting/backtesting_data_provider.py",
    "position_data_types.py": "hummingbot/strategy_v2/executors/position_executor/data_types.py",
    "executor_validation.py": "hummingbot/strategy_v2/executors/validation.py",
    "setup.py": "setup.py",
}
SOURCE_SHA256 = {
    "client_config.py": "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    "controller_base.py": "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    "directional_trading_controller_base.py": "6ad92a3a2948646dcf7ad2063d2639bc4e353c70b797ed58dc8dd40a781d6856",
    "dman_v3.py": "b5fc4275c48db1bf1f1b38bc9e43fd160c1aed72636d8e78cb176ddb1fa7cd01",
    "candles_data_types.py": "985838f3c7d07d5cf62c83469284c8179ae60c0efc074dd3a0e929639a74243d",
    "executor_data_types.py": "9f9c60a70e25e7dee4288bbfcef43a228ffe7e2ae544fd19943e5df4b09a3b1a",
    "dca_data_types.py": "a360ee1acfc9442de39a5ccb132373b4a740db955f1c7c45366cddc50d648d53",
    "dca_executor.py": "62c41c054e4bdb6519015c3667e54064d7e8bb4526d70e865f9947ebb9f0d29e",
    "dca_executor_simulator.py": "afbc8293621b055072491d8438d4301408f94c32a29d75885ad2b4163c981261",
    "backtesting_engine_base.py": "850265b79f666c0df3e66ed4677b7156d81c413813b4559c8b526260abcfa308",
    "backtesting_data_provider.py": "e1060d4bc0d32621aa7d58f87f37a649a609fe7dff9ed997bc4038533b9478e7",
    "position_data_types.py": "54f4b904726db51de8ce7e0221f4c09e46b780aeb0b1dac15f7465fa246a563f",
    "executor_validation.py": "31ca6612070fdd46816625a93458e1a5e11709ce5a47c7f289f1bcc19999e09b",
    "setup.py": "5ba81093b7eee5e2c024e1bb6a7fc6700a05de3929af1c2f75efa0103e7e2514",
}
BINANCE_SHA256 = {
    "BTCUSDT-1m-2025-04-06.zip": "0f8f9b7aa34ca9ea8c0a560b602b5063d1dd61d69c100dfa0cba92dcf9e1b615",
    "BTCUSDT-1m-2025-04-07.zip": "6b90255bac52a2d8c9c668a1fe4fb218c451ba1545f393a782e1556f81f350bd",
    "BTCUSDT-3m-2025-04-06.zip": "8355dd97a18d2826c49c464cb3d5749cac279795a22350d77f23872ccd78f4bf",
    "BTCUSDT-3m-2025-04-07.zip": "5828935a47660826eaf165ed0d884b1a5ca57f103e353787e7ec5ed695342b87",
    "ETHUSDT-1m-2025-04-06.zip": "23f21ee3b604b1eb66f03554f47a01519be7df4329edb62a37e0b7422c57544f",
    "ETHUSDT-1m-2025-04-07.zip": "6d72e77f2b1e209723377a6ccefa80db8f90d821035f776092ce3e8c86cef111",
    "ETHUSDT-3m-2025-04-06.zip": "94269222c9f965cec4d5b9b6b41cded649e670a21e943af89dbfe58f7c9d1825",
    "ETHUSDT-3m-2025-04-07.zip": "c93e919362d9b537dca3320ecc371c4725419c7097a8bf4ce2bec3fb64e3e2be",
}
REPORT_NAME = "nonpine-round63-hummingbot-dman-v3-5966.json"
DAY = int(datetime(2025, 4, 7, tzinfo=UTC).timestamp())
WALL_CLOCK = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp())
FIXTURE_FEE = 0.0004


class TradeType(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class PositionMode(Enum):
    HEDGE = "HEDGE"


class PriceType(Enum):
    MidPrice = "MidPrice"


class CloseType(Enum):
    TAKE_PROFIT = "TAKE_PROFIT"
    STOP_LOSS = "STOP_LOSS"
    TRAILING_STOP = "TRAILING_STOP"
    TIME_LIMIT = "TIME_LIMIT"
    FAILED = "FAILED"


class ControllerBase:
    def __init__(self, config, market_data_provider):
        self.config = config
        self.market_data_provider = market_data_provider
        self.processed_data = {}
        self.executors_info = []

    @staticmethod
    def filter_executors(executors, filter_func):
        return list(filter(filter_func, executors))


class ExecutorConfigBase(BaseModel):
    timestamp: float


class ExecutorSimulatorBase:
    pass


@dataclasses.dataclass
class ExecutorSimulation:
    config: BaseModel
    executor_simulation: pd.DataFrame
    close_type: CloseType


class CandleCache:
    def __init__(self, series):
        self.series = series
        self._time = 0
        self.prices = {}

    def initialize_rate_sources(self, sources):
        assert len(sources) == 1

    def get_candles_df(self, connector_name, trading_pair, interval, max_records=None):
        assert connector_name == "binance_perpetual" and trading_pair in (
            "BTC-USDT",
            "ETH-USDT",
        )
        return self.series[interval].copy()

    def get_price_by_type(self, connector_name, trading_pair, price_type):
        return self.prices[f"{connector_name}_{trading_pair}"]

    def time(self):
        return self._time


def ast_nodes(filename):
    payload = (ROOT / filename).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == SOURCE_SHA256[filename], filename
    return ast.parse(payload).body


def copy_selected(filename, namespace, names):
    nodes = [
        node for node in ast_nodes(filename) if getattr(node, "name", None) in names
    ]
    assert len(nodes) == len(names), (filename, names)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, "exec"), namespace)  # noqa: S102


def copy_class_methods(filename, class_name, selected_names, namespace):
    source = next(
        node
        for node in ast_nodes(filename)
        if getattr(node, "name", None) == class_name
    )
    source.bases = []
    source.body = [
        body for body in source.body if getattr(body, "name", None) in selected_names
    ]
    assert len(source.body) == len(selected_names)
    exec(  # noqa: S102 - selected and pinned upstream methods
        compile(ast.Module(body=[source], type_ignores=[]), filename, "exec"), namespace
    )


def native_scope():
    scope = dict(globals())
    scope.update(
        {
            name: getattr(typing, name)
            for name in ("Any", "List", "Literal", "Optional", "Sequence", "Tuple")
        }
    )
    scope.update(
        {
            name: getattr(pydantic, name)
            for name in ("ConfigDict", "Field", "field_validator", "model_validator")
        }
    )
    scope.update(
        {
            name: getattr(json_schema, name)
            for name in (
                "DEFAULT_REF_TEMPLATE",
                "GenerateJsonSchema",
                "JsonSchemaMode",
                "model_json_schema",
            )
        }
    )
    scope["ValidationInfo"] = core_schema.ValidationInfo
    scope.update(
        {
            "ControllerBase": ControllerBase,
            "InitialPositionConfig": SimpleNamespace,
            "MarketDict": dict,
            "ConnectorPair": SimpleNamespace,
            "ExecutorAction": SimpleNamespace,
            "CreateExecutorAction": SimpleNamespace,
            "StopExecutorAction": SimpleNamespace,
            "PositionExecutorConfig": SimpleNamespace,
            "GridExecutorConfig": SimpleNamespace,
            "OrderExecutorConfig": SimpleNamespace,
            "TripleBarrierConfig": SimpleNamespace,
            "Union": typing.Union,
            "Number": int | float | Decimal,
            "split_hb_trading_pair": lambda name: name.split("-"),
            "parse_enum_value": lambda enum, value, _: (
                value if isinstance(value, enum) else enum(value)
            ),
            "time": SimpleNamespace(time=lambda: WALL_CLOCK),
        }
    )
    copy_selected("client_config.py", scope, {"BaseClientModel"})
    copy_selected("controller_base.py", scope, {"ControllerConfigBase"})
    copy_selected("candles_data_types.py", scope, {"CandlesConfig"})
    copy_selected("position_data_types.py", scope, {"TrailingStop"})
    copy_selected(
        "directional_trading_controller_base.py",
        scope,
        {"DirectionalTradingControllerConfigBase", "DirectionalTradingControllerBase"},
    )
    copy_selected(
        "executor_validation.py",
        scope,
        {
            "require_all_positive",
            "require_at_least",
            "require_directional_side",
            "require_non_empty",
            "require_positive",
            "require_trading_pair",
        },
    )
    copy_selected("dca_data_types.py", scope, {"DCAMode", "DCAExecutorConfig"})
    copy_selected("dman_v3.py", scope, {"DManV3ControllerConfig", "DManV3Controller"})
    copy_selected("dca_executor_simulator.py", scope, {"DCAExecutorSimulator"})
    copy_class_methods(
        "dca_executor.py", "DCAExecutor", {"_is_within_activation_bounds"}, scope
    )
    copy_class_methods(
        "backtesting_data_provider.py",
        "BacktestingDataProvider",
        {"ensure_epoch_index"},
        scope,
    )
    copy_class_methods(
        "backtesting_engine_base.py",
        "BacktestingEngineBase",
        {"_get_executor_max_timestamp", "prepare_market_data"},
        scope,
    )
    return scope


def load_native_data(coin):
    series = {}
    inputs = {}
    for freq in ("1m", "3m"):
        frames = []
        for date in ("2025-04-06", "2025-04-07"):
            archive_name = f"{coin}USDT-{freq}-{date}.zip"
            path = ROOT / archive_name
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert (
                digest
                == BINANCE_SHA256[archive_name]
                == (ROOT / (archive_name + ".CHECKSUM")).read_text().split()[0]
            )
            feed = pd.read_csv(path)
            assert {
                "open_time",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "close_time",
            } <= set(feed.columns)
            seconds = int(freq[:-1]) * 60
            assert len(feed) == 86400 // seconds
            assert (feed["close_time"] - feed["open_time"] == seconds * 1000 - 1).all()
            assert (feed["open_time"].diff().dropna() == seconds * 1000).all()
            inputs[archive_name] = {
                "rows": len(feed),
                "sha256": digest,
                "source": f"https://data.binance.vision/data/futures/um/daily/klines/{coin}USDT/{freq}/{archive_name}",
            }
            frames.append(
                feed[["open_time", "open", "high", "low", "close", "volume"]].rename(
                    columns={"open_time": "timestamp"}
                )
            )
        series[freq] = pd.concat(frames, ignore_index=True)
        series[freq]["timestamp"] = (series[freq]["timestamp"] // 1000).astype(
            "float64"
        )
    return series, inputs


def native_attempt(scope, coin, raw, dynamic_spread, clock_kind):
    provider = CandleCache(raw)
    config_class = scope["DManV3ControllerConfig"]
    config = config_class(
        id=f"public-{coin}-fixture",
        connector_name="binance_perpetual",
        trading_pair=f"{coin}-USDT",
        candles_connector="binance_perpetual",
        candles_trading_pair=f"{coin}-USDT",
        dca_amounts_pct="",
        dca_spreads="0.001,0.018,0.15,0.25",
        dynamic_order_spread=dynamic_spread,
        dynamic_target=False,
        trailing_stop="0.015,0.005",
    )
    controller = scope["DManV3Controller"](config, market_data_provider=provider)
    asyncio.run(controller.update_processed_data())
    engine = scope["BacktestingEngineBase"]()
    engine.controller = controller
    engine.backtesting_resolution = "1m"
    native_frame = engine.prepare_market_data()
    s = native_frame[(native_frame.timestamp >= DAY) & (native_frame.signal != 0)]
    first = s.iloc[0]
    timestamp = int(first.timestamp)
    provider._time = timestamp
    provider.prices = {f"binance_perpetual_{coin}-USDT": Decimal(str(first.close_bt))}
    controller.processed_data.update(first.to_dict())
    scope["time"].time = lambda: WALL_CLOCK if clock_kind == "wall" else timestamp
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        action = controller.determine_executor_actions()[0]
        cutoff = engine._get_executor_max_timestamp(
            action.executor_config, native_frame.index[-1]
        )
        sim = scope["DCAExecutorSimulator"]().simulate(
            native_frame.loc[timestamp:cutoff], action.executor_config, FIXTURE_FEE
        )
    assert action.executor_config.take_profit is None and config.take_profit == Decimal(
        "0.02"
    )
    return {
        "decision_timestamp": timestamp,
        "first_signal": int(first.signal),
        "spread_from_full_frame": str(controller.get_spread_multiplier()),
        "spread_from_decision_row": str(
            Decimal(
                first[f"BBB_{config.bb_length}_{config.bb_std}_{config.bb_std}"] / 200
            )
        )
        if dynamic_spread
        else "1.0",
        "author_3m_feature_timestamp": int(
            raw["3m"].loc[raw["3m"].timestamp <= timestamp, "timestamp"].iloc[-1]
        ),
        "executor_timestamp": int(action.executor_config.timestamp),
        "horizon_seconds": int(cutoff) - timestamp,
        "authored_horizon_seconds": config.time_limit,
        "close_reason": sim.close_type.value,
        "simulator_terminal_bar_timestamp": int(sim.executor_simulation.index[-1]),
        "maker_limit_prices": [str(x) for x in action.executor_config.prices],
        "quote_per_level": [str(x) for x in action.executor_config.amounts_quote],
        "take_profit_config_value": str(config.take_profit),
        "executor_take_profit": action.executor_config.take_profit,
    }


def multi_level_test(scope, coin, raw):
    # Use an independently specified two-rung fixture to make the index bug
    # visible on fixed historical observations without treating it as a strategy run.
    frame = raw["1m"].copy()
    frame.index = frame.timestamp
    for first in frame[frame.timestamp >= DAY].itertuples():
        segment = frame.loc[first.timestamp : first.timestamp + 45 * 60]
        limits = [
            Decimal(str(first.close)) * Decimal("0.999"),
            Decimal(str(first.close)) * Decimal("0.995"),
        ]
        a = segment[segment.close <= limits[0]]
        b = segment[segment.close <= limits[1]]
        if not a.empty and not b.empty and a.index[0] < b.index[0]:
            config = scope["DCAExecutorConfig"](
                timestamp=first.timestamp,
                connector_name="binance_perpetual",
                trading_pair=f"{coin}-USDT",
                side=TradeType.BUY,
                prices=limits,
                amounts_quote=[Decimal(25)] * 2,
                time_limit=2700,
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                sim = scope["DCAExecutorSimulator"]().simulate(
                    segment, config, FIXTURE_FEE
                )
            bounded = config.model_copy(
                update={"activation_bounds": [Decimal("0.0001")]}
            )
            live_rule = scope["DCAExecutor"]()
            live_rule.config = bounded
            assert not live_rule._is_within_activation_bounds(
                limits[0], Decimal(str(first.close))
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                with_bounds = scope["DCAExecutorSimulator"]().simulate(
                    segment, bounded, FIXTURE_FEE
                )
            assert (
                sim.close_type == with_bounds.close_type
                and sim.executor_simulation.equals(with_bounds.executor_simulation)
            )
            x = sim.executor_simulation
            first_booked = int(x[x.filled_amount_quote_0 > 0].index[0])
            native_entry = [int(a.index[0]), int(b.index[0])]
            if first_booked == native_entry[1]:
                quote_total = sum(config.amounts_quote)
                base_total = sum(
                    q / p for q, p in zip(config.amounts_quote, limits, strict=True)
                )
                wrong = scope["DCAExecutorSimulator"].break_even_price_at_index(
                    limits, config.amounts_quote, 1
                )
                assert wrong != quote_total / base_total
                return {
                    "fixture_start": int(first.timestamp),
                    "first_and_second_crossings": native_entry,
                    "booked_first_level": first_booked,
                    "delay_seconds": first_booked - native_entry[0],
                    "first_limit": str(limits[0]),
                    "first_crossing_candle_close": str(a.close.iloc[0]),
                    "separate_activation_control": {
                        "at_decision_live_admission": False,
                        "simulator_unchanged_with_0.0001_bound": True,
                    },
                    "simulator_quote_weighted_break_even": str(wrong),
                    "base_size_weighted_break_even": str(quote_total / base_total),
                }
    raise AssertionError((coin, "no multi-level witness"))


def capture(scope):
    cls = scope["DManV3ControllerConfig"]
    basic = cls(id="literal-defaults")
    assert (
        basic.trading_pair == "WLD-USDT"
        and basic.dynamic_order_spread is basic.dynamic_target is None
    )
    feed_failure = []
    controller = scope["DManV3Controller"](
        basic,
        market_data_provider=SimpleNamespace(initialize_rate_sources=lambda _: None),
    )
    try:
        controller.get_candles_config()
    except ValidationError as error:
        feed_failure = [list(e["loc"]) for e in error.errors()]
    assert feed_failure == [["connector"], ["trading_pair"]]
    none_flags_failure = []
    try:
        cls(id="explicit-none", dynamic_order_spread=None, dynamic_target=None)
    except ValidationError as error:
        none_flags_failure = [list(e["loc"]) for e in error.errors()]
    assert none_flags_failure == [["dynamic_order_spread"], ["dynamic_target"]]
    checks = []
    inputs = {}
    for coin in ("BTC", "ETH"):
        raw, fileproof = load_native_data(coin)
        inputs.update(fileproof)
        wall = native_attempt(scope, coin, raw, False, "wall")
        historical = native_attempt(scope, coin, raw, False, "historical")
        dynamic = native_attempt(scope, coin, raw, True, "wall")
        assert wall["horizon_seconds"] > 2700 == historical["horizon_seconds"]
        assert Decimal(dynamic["spread_from_full_frame"]) != Decimal(
            dynamic["spread_from_decision_row"]
        )
        assert (
            wall["author_3m_feature_timestamp"]
            <= wall["decision_timestamp"]
            < wall["author_3m_feature_timestamp"] + 180
        )
        witness = multi_level_test(scope, coin, raw)
        checks.append(
            {
                "symbol": coin + "-USDT",
                "wall_clock": wall,
                "historical_clock_control": historical,
                "dynamic_spread_control": dynamic,
                "multi_level_fixture": witness,
            }
        )
    return {
        "coverage": [
            [
                5966,
                "Pending · Hummingbot D-Man native clocks and DCA bookkeeping diverge",
                "The published defaults select WLD and leave candle fields invalid when omitted. On confirmed official BTC/ETH archives, native executor wall-clock timestamps and full-frame dynamic spreads violate historical causality. A two-rung witness on each market delays the first native fill booking and misweights average entry. Historical maker admission, executable depth, and a predeclared causal configuration remain needed for P&L.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "hummingbot_primary_sources": {
            file: {
                "sha256": hashlib.sha256((ROOT / file).read_bytes()).hexdigest(),
                "url": GITHUB + src,
            }
            for file, src in SOURCE.items()
        },
        "runtime": {
            "pydantic": pydantic.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "pandas_ta": ta.version,
        },
        "default_host_validation": {
            "pair": basic.trading_pair,
            "missing_candles": feed_failure,
            "explicit_none_boolean_rejected": none_flags_failure,
            "activation_bounds": None,
        },
        "input_archives": inputs,
        "dated_witnesses": checks,
        "source_tree_check": {
            "url": f"https://api.github.com/repos/hummingbot/hummingbot/git/trees/{COMMIT}?recursive=1",
            "authored_controller_config_paths": [],
            "check_scope": "Publisher controller-config directory and strategy-named paths in the pinned tree. Configs exist outside the source tree for deployments.",
        },
        "scope": "Actual pinned controller/config/simulator methods are executed against hash-verified Binance one- and three-minute archive bars. A minimal host supplies historical bars, market clock and price. The simulator does not recover maker queue, fees, leverage collateral or funding execution. Dates and flag choices are fixture controls. No closed-performance rows or P&L are emitted.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    tree = json.loads((ROOT / "source-tree.json").read_bytes())
    assert tree["sha"] == COMMIT and tree["truncated"] is False
    assert not any(
        row["path"].startswith("conf/controllers/")
        and row["path"].endswith((".yml", ".yaml"))
        for row in tree["tree"]
    )
    result = capture(native_scope())
    report = ROOT / REPORT_NAME
    if args.build:
        report.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    else:
        assert result == json.loads(report.read_bytes())
    print(
        "Verified the pinned configuration, clocks, maker activation and multi-level bookkeeping on eight Binance-checksummed BTCUSDT and ETHUSDT inputs."
    )


if __name__ == "__main__":
    main()
