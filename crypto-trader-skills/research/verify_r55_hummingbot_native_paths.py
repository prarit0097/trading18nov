"""Reproduce two native Hummingbot controller/backtester interface failures.

Pass the exact source archive, Binance files directory, checksum directory,
and report path. Only exact methods copied from the archive are run. Minimal
host doubles replace external dependencies and do not fill orders.
"""

import __future__

import ast
import asyncio
import csv
import hashlib
import io
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from logging import getLogger
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd
import sklearn
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sklearn.linear_model import LinearRegression

COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
ARCHIVE_SHA = "14178c26a8725ff28a5aaf8129edf853c8d0b9ae45a501f9d833b7821acdc5b1"
FILES = {
    "stat": "controllers/generic/stat_arb.py",
    "full": "controllers/generic/examples/full_trading_example.py",
    "base": "hummingbot/strategy_v2/controllers/controller_base.py",
    "engine": "hummingbot/strategy_v2/backtesting/backtesting_engine_base.py",
    "provider": "hummingbot/strategy_v2/backtesting/backtesting_data_provider.py",
    "orders": "hummingbot/strategy_v2/backtesting/executors_simulator/order_executor_simulator.py",
}
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
DATE = "2026-11-01"
CHECKSUMS = {
    "BTC": "20caedd6ab76f4f03ee8707bd0c4cfe97104f86a5a05a019e75062ee6e918a3c",
    "ETH": "01cc6cc4bfd0db00866f3061f0c232ed53727896971638ff4a49ffba60fb53e1",
}


class TradeType(Enum):
    BUY = "BUY"
    SELL = "SELL"


class PositionMode(Enum):
    HEDGE = "HEDGE"


class PriceType(Enum):
    MidPrice = "MidPrice"


class OrderType(Enum):
    LIMIT_MAKER = "LIMIT_MAKER"


class PositionAction(Enum):
    CLOSE = "CLOSE"
    OPEN = "OPEN"


class ExecutionStrategy(Enum):
    LIMIT_MAKER = "LIMIT_MAKER"
    LIMIT_CHASER = "LIMIT_CHASER"
    MARKET = "MARKET"


@dataclass(frozen=True)
class ConnectorPair:
    connector_name: str
    trading_pair: str


class Fields(SimpleNamespace):
    """Record exact executor requests, without any execution."""

    id = "offline-packet"
    executor_ids = executor_types = statuses = sides = is_trading = close_types = None
    controller_ids = min_pnl_pct = max_pnl_pct = min_pnl_quote = max_pnl_quote = None
    min_timestamp = max_timestamp = min_close_timestamp = max_close_timestamp = None


class ControllerBase:
    def __init__(self, config, market_data_provider, actions_queue=None):
        self.config = config
        self.market_data_provider = market_data_provider
        self.actions_queue = actions_queue
        self.processed_data = {}
        self.positions_held = []
        self.executors_info = []

    def logger(self):
        return getLogger("r55")


class CloseType(Enum):
    FAILED = "FAILED"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def cls(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def method(tree, name, method_name):
    return next(
        n
        for n in cls(tree, name).body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name == method_name
    )


def execute(node, file, ns):
    # Compile the selected AST unchanged with deferred annotations to omit
    # imports used only for annotations. Python exposes source line numbers.
    exec(  # noqa: S102
        compile(
            ast.Module(body=[node], type_ignores=[]),
            file,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        ns,
    )
    return ns[node.name]


def assert_failure(func, error, contains):
    try:
        func()
    except error as exc:
        assert contains in str(exc), str(exc)
        return {"type": type(exc).__name__, "message": str(exc)}
    raise AssertionError(f"Expected {error.__name__}")


def protocol_checks(trees):
    engine = trees["engine"]
    launch = ast.unparse(method(engine, "BacktestingEngineBase", "run_backtesting"))
    state = ast.unparse(method(engine, "BacktestingEngineBase", "update_state"))
    market = ast.unparse(method(engine, "BacktestingEngineBase", "prepare_market_data"))
    loop = ast.unparse(method(engine, "BacktestingEngineBase", "simulate_execution"))
    candle = ast.unparse(
        method(trees["provider"], "BacktestingDataProvider", "get_candles_df")
    )
    orders = ast.unparse(method(trees["orders"], "OrderExecutorSimulator", "simulate"))
    assert (
        "actions_queue=None" in launch and "controller_config.connector_name" in launch
    )
    assert (
        "self.controller.market_data_provider.prices = {key: Decimal(row['close_bt'])}"
        in state
    )
    assert "self.controller.processed_data.update(row.to_dict())" in state
    assert "self.controller.update_processed_data()" not in state
    assert "connector_name=self.controller.config.connector_name" in market
    assert "trading_pair=self.controller.config.trading_pair" in market
    assert "for action in self.controller.determine_executor_actions()" in loop
    assert "processed_features.loc[i:max_ts]" in loop
    assert "actions_queue" not in state + loop
    assert (
        "self.start_time" in candle
        and "self.end_time" in candle
        and "self._time" not in candle
    )
    assert "ExecutionStrategy.LIMIT_CHASER" in orders
    assert "fill_timestamp = df_filtered['timestamp'].iloc[0]" in orders
    return {
        "run_backtesting": method(
            engine, "BacktestingEngineBase", "run_backtesting"
        ).lineno,
        "prepare_market_data": method(
            engine, "BacktestingEngineBase", "prepare_market_data"
        ).lineno,
        "simulate_execution": method(
            engine, "BacktestingEngineBase", "simulate_execution"
        ).lineno,
        "update_state": method(engine, "BacktestingEngineBase", "update_state").lineno,
        "create_order": method(trees["base"], "ControllerBase", "_create_order").lineno,
        "get_candles_df": method(
            trees["provider"], "BacktestingDataProvider", "get_candles_df"
        ).lineno,
        "simulate_order": method(
            trees["orders"], "OrderExecutorSimulator", "simulate"
        ).lineno,
    }


def source_runtime(trees):
    ns = dict(
        globals(),
        __name__=__name__,
        List=list,
        ConfigDict=ConfigDict,
        Field=Field,
        field_validator=field_validator,
        LinearRegression=LinearRegression,
        BaseClientModel=BaseModel,
        InitialPositionConfig=Fields,
        MarketDict=Fields,
        CandlesConfig=Fields,
        PositionSummary=Fields,
        LimitChaserConfig=Fields,
        TripleBarrierConfig=Fields,
        OrderExecutorConfig=Fields,
        PositionExecutorConfig=Fields,
        CreateExecutorAction=Fields,
        ExecutorAction=Fields,
        StopExecutorAction=Fields,
        ExecutorFilter=Fields,
    )
    execute(cls(trees["base"], "ControllerConfigBase"), FILES["base"], ns)
    for name in (
        "_create_order",
        "buy",
        "sell",
        "get_current_price",
        "open_orders",
        "open_positions",
        "filter_executors",
        "_apply_executor_filter",
    ):
        setattr(
            ControllerBase,
            name,
            execute(method(trees["base"], "ControllerBase", name), FILES["base"], ns),
        )
    ns["ControllerBase"] = ControllerBase
    config = execute(cls(trees["stat"], "StatArbConfig"), FILES["stat"], ns)
    example_config = execute(
        cls(trees["full"], "FullTradingExampleConfig"), FILES["full"], ns
    )
    config.model_rebuild(force=True, _types_namespace=ns)
    example_config.model_rebuild(force=True, _types_namespace=ns)
    stat = execute(cls(trees["stat"], "StatArb"), FILES["stat"], ns)
    example = execute(cls(trees["full"], "FullTradingExample"), FILES["full"], ns)
    launch = execute(
        method(trees["engine"], "BacktestingEngineBase", "run_backtesting"),
        FILES["engine"],
        ns,
    )
    loop = execute(
        method(trees["engine"], "BacktestingEngineBase", "simulate_execution"),
        FILES["engine"],
        ns,
    )
    return config, example_config, stat, example, launch, loop


def candles(files, checks):
    market = {}
    sources = {}
    for currency, expected in CHECKSUMS.items():
        name = f"{currency}USDT-1m-{DATE}.zip"
        original = files / f"klines-futures-{name}"
        if not original.is_file():
            original = files / name
        assert sha(original.read_bytes()) == expected
        fields = (checks / f"{name}.CHECKSUM").read_text(encoding="utf-8").split()
        assert fields == [expected, name]
        with (
            ZipFile(original) as archive,
            archive.open(archive.namelist()[0]) as member,
        ):
            records = list(csv.DictReader(io.TextIOWrapper(member, encoding="utf-8")))
        start = int(datetime.fromisoformat(DATE).replace(tzinfo=UTC).timestamp() * 1000)
        assert [int(r["open_time"]) for r in records] == list(
            range(start, start + 86_400_000, 60_000)
        )
        assert all(
            int(r["close_time"]) - int(r["open_time"]) == 59_999 and int(r["count"]) > 0
            for r in records
        )
        market[currency] = [
            (int(r["close_time"]) + 1, Decimal(r["close"])) for r in records
        ]
        sources[currency] = {
            "archive_sha256": expected,
            "rows": len(records),
            "zip": f"https://data.binance.vision/data/futures/um/daily/klines/{currency}USDT/1m/{name}",
        }
    assert [t for t, _ in market["BTC"]] == [t for t, _ in market["ETH"]]
    return market, sources


def disconnected_engine(controller_class, provider, no_source_calls):
    async def init_candles():
        no_source_calls.append("candles")

    return SimpleNamespace(
        __controller_class_cache=SimpleNamespace(
            get_or_add=lambda *_: controller_class
        ),
        backtesting_data_provider=provider,
        initialize_backtesting_data_provider=init_candles,
    )


class Provider:
    def __init__(self, market):
        self.market = market
        self.end = 0
        self.called = []
        self._time = 0

    def time(self):
        return self._time

    def update_backtesting_time(self, start, end):
        self._time = start
        self.called.append("clock")

    async def initialize_trading_rules(self, connector_name):
        self.called.append(f"rules:{connector_name}")

    def get_connector(self, connector_name):
        return SimpleNamespace(
            set_position_mode=lambda *_: None, set_leverage=lambda *_: None
        )

    def get_price_by_type(self, connector_name, trading_pair, price_type):
        if self.end:
            return self.market[trading_pair[:3]][self.end - 1][1]
        return Decimal(1)

    def get_candles_df(self, connector_name, trading_pair, interval, max_records):
        selected = self.market[trading_pair[:3]][
            max(0, self.end - max_records) : self.end
        ]
        return pd.DataFrame(selected, columns=["timestamp", "close"])


def stat_audit(config, stat, launch, provider):
    original = config(id="archive-default")
    base_symbols = [
        original.connector_pair_dominant.trading_pair,
        original.connector_pair_hedge.trading_pair,
    ]
    selected = config(
        id="offline-BTC-ETH",
        connector_pair_dominant=ConnectorPair("binance_perpetual", "BTC-USDT"),
        connector_pair_hedge=ConnectorPair("binance_perpetual", "ETH-USDT"),
    )
    assert not any(
        key in type(selected).model_fields for key in ("connector_name", "trading_pair")
    )
    initial_calls = []
    engine = disconnected_engine(stat, provider, initial_calls)
    failure = assert_failure(
        lambda: asyncio.run(launch(engine, selected, 1000, 2000)),
        AttributeError,
        "connector_name",
    )
    assert provider.called == ["clock"] and initial_calls == []
    controller = stat(
        config=selected, market_data_provider=provider, actions_queue=None
    )
    empty_update = assert_failure(
        lambda: asyncio.run(controller.update_processed_data()), TypeError, "unpack"
    )
    positive, negative, flat = 0, 0, 0
    examples = {}
    for end in range(selected.lookback_period, len(provider.market["BTC"]) + 1):
        provider.end = end
        spread, z = controller.get_spread_and_z_score()
        sign = (
            1
            if float(z) > float(selected.entry_threshold)
            else -1
            if float(z) < -float(selected.entry_threshold)
            else 0
        )
        if sign == 1:
            positive += 1
        elif sign == -1:
            negative += 1
        else:
            flat += 1
        if sign and sign not in examples:
            time = provider.market["BTC"][end - 1][0]
            examples[sign] = {
                "closed_by_utc": datetime.fromtimestamp(time / 1000, UTC).isoformat(),
                "z_score": float(z),
                "residual_percent": float(spread),
                "prior_closes": selected.lookback_period,
            }
    assert positive > 0 and negative > 0
    return {
        "original_pairs": base_symbols,
        "native_setup": failure,
        "empty_warmup_controller_update": empty_update,
        "alternate_signals": {
            "paired_close_minutes": len(provider.market["BTC"]),
            "threshold": float(selected.entry_threshold),
            "positive": positive,
            "negative": negative,
            "neutral": flat,
            "first_examples": examples,
        },
    }


def example_audit(config, example, launch, loop, provider):
    selected = config(id="offline-example-eth")
    assert (
        selected.connector_name == "binance_perpetual"
        and selected.trading_pair == "ETH-USDT"
    )
    provider.end = 1
    ts = provider.market["ETH"][0][0] // 1000
    calls = []
    engine = disconnected_engine(example, provider, calls)
    frame = pd.DataFrame([{"timestamp": ts}], index=[ts])

    async def update_state(row):
        calls.append("state")

    engine.prepare_market_data = lambda: frame
    engine._reset_simulation_state = lambda: None
    engine.update_state = update_state
    engine.simulate_executor = lambda *_: calls.append("unexpected_simulator")
    engine.update_executors_info = lambda _: calls.append("update")
    engine._update_positions_from_stopped_executors = lambda: None
    engine.collect_executors_ledger = lambda _: []
    engine.simulate_execution = lambda trade_cost: loop(engine, trade_cost)
    failure = assert_failure(
        lambda: asyncio.run(launch(engine, selected, ts, ts + 60)),
        AttributeError,
        "put_nowait",
    )
    assert calls == ["candles", "state"]
    assert engine.controller.actions_queue is None
    engine.controller.actions_queue = asyncio.Queue()
    calls.clear()
    ledger = asyncio.run(loop(engine, 0.0002))
    assert calls == ["state", "update"] and ledger == []
    pending = engine.controller.actions_queue.get_nowait()
    assert len(pending) == 1
    packet = pending[0].executor_config
    assert packet.amount == Decimal("0.1") and packet.trading_pair == "ETH-USDT"
    barriers = packet.triple_barrier_config
    assert (barriers.stop_loss, barriers.take_profit, barriers.time_limit) == (
        Decimal(".02"),
        Decimal(".03"),
        300,
    )
    return {
        "native_first_decision": failure,
        "queue_only_control": {
            "buffered_action_packets": len(pending),
            "activated_simulator_calls": 0,
            "order_intent": {
                "pair": packet.trading_pair,
                "side": packet.side.value,
                "amount": str(packet.amount),
                "stop_loss": str(barriers.stop_loss),
                "take_profit": str(barriers.take_profit),
                "time_limit_s": barriers.time_limit,
            },
        },
    }


def main(source_archive, files, checks, output):
    assert sha(source_archive.read_bytes()) == ARCHIVE_SHA
    with ZipFile(source_archive) as archive:
        sources = {
            key: archive.read(f"hummingbot-{COMMIT}/{path}")
            for key, path in FILES.items()
        }
    trees = {key: ast.parse(code, filename=FILES[key]) for key, code in sources.items()}
    locations = protocol_checks(trees)
    config, ex_config, stat, example, launch, loop = source_runtime(trees)
    market, input_proof = candles(files, checks)
    report = {
        "schema": "Hummingbot pinned native multi-market and action-queue blockers",
        "commit": COMMIT,
        "source_archive_sha256": ARCHIVE_SHA,
        "hummingbot_sources": {
            key: {"sha256": sha(source), "url": GITHUB + FILES[key]}
            for key, source in sources.items()
        },
        "line_numbers": locations,
        "official_inputs": input_proof,
        "method": "Execute unchanged selected upstream methods in minimal offline host. Replay the original StatArb regression only on causal synchronized closed candle prefixes. No execution modeled.",
        "coverage": [
            [
                5985,
                "Pending · pinned native engine is single-market",
                "The exact StatArb config has no single connector_name/trading_pair. Even after the init mismatch, the pinned backtester publishes only one configured pair price, gives both executors one feature frame, and selects candles by full run interval.",
            ],
            [
                5974,
                "Pending · pinned native action queue is disconnected",
                "The exact publisher controller's first buy enqueues via actions_queue=None. Supplying a queue alone leaves the published engine ignoring queued actions and running no executors. No verified historical fill.",
            ],
        ],
        "results": [],
        "stat_arb": stat_audit(config, stat, launch, Provider(market)),
        "full_trading_example": example_audit(
            ex_config, example, launch, loop, Provider(market)
        ),
        "required_to_replay": {
            "5985": [
                "Two synchronized as-of candle and BBO/depth streams and per-pair data routing into engine and executors.",
                "A causal warm-up of 300 closed 1m bars per asset and common timestamp alignment. The exact signal code otherwise returns no tuple for no data or insufficient history.",
                "Timestamped post-only admission, cancel/replace and queue-aware market trades, fee/funding events, hedge-mode wallet state and paired close accounting.",
            ],
            "5974": [
                "Per-tick refresh of processed data and queue-draining dispatch at each historical decision, with explicit ordering against exchange market events.",
                "ETH/USDT perpetual historical executable bid/ask+depth, trade-aggressor tape, order timestamps and fees, position/executor state. Reconstruct market order depth consumption, chaser distance/refresh, maker queue and triple-barrier exit ordering.",
            ],
        },
        "library_versions": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "verifier_sha256": sha(Path(__file__).read_bytes()),
    }
    output.write_text(
        json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(sha(output.read_bytes()))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
