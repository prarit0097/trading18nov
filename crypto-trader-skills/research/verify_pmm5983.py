"""Read source-bound Hummingbot PMM V1 behavior without exchange credentials."""

import argparse
import ast
import asyncio
import csv
import gzip
import hashlib
import io
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from logging import getLogger
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pydantic
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
DAY = 1793491200
SECOND = 1_000_000
REPORT = "nonpine-round64-hummingbot-pmm-v1-5983.json"
FILES = {
    "pmm_v1.py": (
        "controllers/generic/pmm_v1.py",
        "b57f64a55d96855bbc69ab32cf7147caa0e1a987ee497386b128002295a1e767",
    ),
    "controller_base.py": (
        "hummingbot/strategy_v2/controllers/controller_base.py",
        "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "simulator.py": (
        "hummingbot/strategy_v2/backtesting/executors_simulator/order_executor_simulator.py",
        "9342965be1f4c3a8cd0a3925c27f8876c21cfdf7ae03e0f9c627c1cb5510672b",
    ),
    "backtesting_engine_base.py": (
        "hummingbot/strategy_v2/backtesting/backtesting_engine_base.py",
        "850265b79f666c0df3e66ed4677b7156d81c413813b4559c8b526260abcfa308",
    ),
    "backtesting_data_provider.py": (
        "hummingbot/strategy_v2/backtesting/backtesting_data_provider.py",
        "e1060d4bc0d32621aa7d58f87f37a649a609fe7dff9ed997bc4038533b9478e7",
    ),
    "order_executor.py": (
        "hummingbot/strategy_v2/executors/order_executor/order_executor.py",
        "7ba680564d3b68edf78f8d80a885d599598035c7c6748abd9a37c89c293a4b09",
    ),
    "order_data_types.py": (
        "hummingbot/strategy_v2/executors/order_executor/data_types.py",
        "ff62fbd7c774754ba872d9692129f06e473821638277d850d80480f1cd67b409",
    ),
    "binance_exchange.py": (
        "hummingbot/connector/exchange/binance/binance_exchange.py",
        "6a88ef4dfbe2dc53f3cf7f465b76454daa7626fc81822147928cb4f21e5d41f7",
    ),
}
HASHES = {
    "BTC": {
        "quotes": "9ce90899c3c354c6dadaf0bb6410a041f3c56cc8cff6c5669c34ac5fc1f072f6",
        "trades": "a43c4a03695f6883a2cfc9e5f9aef1b0e0565f491643490903e0e82b786a0180",
        "official": "4b8107a0a8c1ede41720871ed3d852833e7bfdafe0e04a3f2180e99a1396560e",
    },
    "ETH": {
        "quotes": "e1107e13034ea47afdb7c28327ba8d4d17f2031d9b757e31676406a4f66b6fe8",
        "trades": "c3b7ad8b80b71828ba89dff249aa22ad4658119ff763aa00efee713eec62775b",
        "official": "64cb38844c789306f2f51edde0ec6d6ba4d9744c08cf9e8e8f937abf3c13f633",
    },
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc(micros):
    return datetime.fromtimestamp(micros / SECOND, UTC).isoformat()


class TradeType(Enum):
    BUY = "BUY"
    SELL = "SELL"


class RunnableStatus(Enum):
    RUNNING = "RUNNING"
    TERMINATED = "TERMINATED"


class CloseType(Enum):
    POSITION_HOLD = "POSITION_HOLD"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class PriceType(Enum):
    MidPrice = "MidPrice"


class OrderType(Enum):
    LIMIT = "LIMIT"
    LIMIT_MAKER = "LIMIT_MAKER"
    MARKET = "MARKET"


@dataclass
class ConnectorPair:
    connector_name: str
    trading_pair: str


class CreateExecutorAction(SimpleNamespace):
    pass


class StopExecutorAction(SimpleNamespace):
    pass


class EngineHost:
    def _update_positions_from_stopped_executors(self):
        pass

    def update_executors_info(self, stamp):
        assert stamp == self.controller.market_data_provider.time()

    def __init__(self, controller):
        self.controller = controller
        self.active_position_holds = {}
        self.active_executor_simulations = []
        self._executor_realized_pnl = 0
        self._cumulative_volume = 0
        self.pnl_timeseries = []


class ControllerBase:
    status = RunnableStatus.RUNNING

    def logger(self):
        return getLogger("pmm5983")


def klass(tree, name):
    return next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == name
    )


def method(tree, class_name, name):
    return next(
        node
        for node in klass(tree, class_name).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    )


def bind(nodes, filename, ns):
    import __future__

    exec(  # noqa: S102 - exact source AST verified against pinned hashes.
        compile(
            ast.Module(body=nodes, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        ns,
    )


def model_config(node):
    return next(
        stmt
        for stmt in node.body
        if isinstance(stmt, ast.Assign)
        and isinstance(stmt.targets[0], ast.Name)
        and stmt.targets[0].id == "model_config"
    )


def runtime(folder):
    trees = {}
    for name, (_, expected_sha) in FILES.items():
        raw = (folder / name).read_bytes()
        assert sha(raw) == expected_sha
        trees[name] = ast.parse(raw, filename=name)
    env = {
        **globals(),
        "OrderExecutorConfig": SimpleNamespace,
        "ExecutorSimulation": SimpleNamespace,
        "List": list,
        "ConfigDict": pydantic.ConfigDict,
        "Field": pydantic.Field,
        "field_validator": pydantic.field_validator,
    }

    for file, upstream, base in (
        ("client_config.py", "BaseClientModel", BaseModel),
        ("controller_base.py", "ControllerConfigBase", None),
    ):
        bind([model_config(klass(trees[file], upstream))], file, env)
        fields = {"model_config": env["model_config"]}
        if base is None:
            base = env["BaseClientModel"]
            fields.update({"__annotations__": {"id": str}, "id": "obs-only"})
        env[upstream] = type(upstream, (base,), fields)

    bind(
        [klass(trees["order_data_types.py"], "ExecutionStrategy")],
        "order_data_types.py",
        env,
    )
    base_methods = ["filter_executors", "control_task", "send_actions"]
    base_methods.append("__init__")
    controller_tree = trees["controller_base.py"]
    for name in base_methods:
        item = method(controller_tree, "ControllerBase", name)
        if name == "__init__":
            assert any(
                isinstance(arg, ast.Constant) and arg.value == 1.0
                for arg in item.args.defaults
            )
            continue
        bind([item], "controller_base.py", env)
        setattr(ControllerBase, name, env[name])

    # Supply unrelated app lifecycle plumbing while keeping authored PMM computation and controller action gate exact.
    def controller_host_init(self, config, market_data_provider, actions_queue):
        self.config = config
        self.market_data_provider = market_data_provider
        self.actions_queue = actions_queue
        self.processed_data = {}
        self.executors_info = []
        self.executors_update_event = asyncio.Event()
        self.executors_update_event.set()

    ControllerBase.__init__ = controller_host_init

    bind(
        [klass(trees["pmm_v1.py"], name) for name in ("PMMV1Config", "PMMV1")],
        "pmm_v1.py",
        env,
    )
    for key, class_name, names in (
        ("order_executor.py", "OrderExecutor", ("get_order_type",)),
        (
            "backtesting_data_provider.py",
            "BacktestingDataProvider",
            (
                "get_price_by_type",
                "quantize_order_amount",
                "quantize_order_price",
                "ensure_epoch_index",
            ),
        ),
        (
            "backtesting_engine_base.py",
            "BacktestingEngineBase",
            ("update_state", "prepare_market_data", "run_backtesting"),
        ),
        ("simulator.py", "OrderExecutorSimulator", ("simulate",)),
    ):
        for name in names:
            bind([method(trees[key], class_name, name)], key, env)

    env["PMMV1Config"].model_rebuild(_types_namespace=env)
    engine = trees["backtesting_engine_base.py"]
    provider = trees["backtesting_data_provider.py"]
    order = trees["binance_exchange.py"]
    engine_init = ast.unparse(
        method(engine, "BacktestingEngineBase", "run_backtesting")
    )
    engine_tick = ast.unparse(
        method(engine, "BacktestingEngineBase", "simulate_execution")
    )
    assert engine_init.count("self.controller.update_processed_data()") == 1
    assert "self.controller.update_processed_data()" not in engine_tick
    assert "self.prices = {}" in ast.unparse(
        method(provider, "BacktestingDataProvider", "__init__")
    )
    assert "if order_type == OrderType.LIMIT:" in ast.unparse(
        method(order, "BinanceExchange", "_place_order")
    )
    return env, trees


class Provider:
    ready = True

    def __init__(self, asset, price, stamp):
        self.asset = asset
        self.mid = price
        self._time = stamp
        self.prices = {}
        self.exact_rules_fixture = SimpleNamespace(
            min_base_amount_increment=Decimal(
                "0.00001" if asset == "BTC" else "0.0001"
            ),
            min_price_increment=Decimal("0.01"),
        )

    def get_trading_rules(self, venue, pair):
        assert venue == "binance" and pair == self.asset + "-USDT"
        return self.exact_rules_fixture

    def initialize_rate_sources(self, pairs):
        assert pairs == [ConnectorPair("binance", self.asset + "-USDT")]

    def get_price_by_type(self, venue, pair, mode):
        self.get_trading_rules(venue, pair)
        assert mode is PriceType.MidPrice
        return self.mid

    def get_balance(self, venue, asset):
        assert venue == "binance"
        return Decimal(1) if asset == self.asset else self.mid * 2

    def time(self):
        return self._time


def make_market(env, asset, px, at, exact_native=False):
    provider = Provider(asset, px, at)
    provider.quantize_order_amount = env["quantize_order_amount"].__get__(provider)
    provider.quantize_order_price = env["quantize_order_price"].__get__(provider)
    if exact_native:
        provider.get_price_by_type = env["get_price_by_type"].__get__(provider)
    return provider


def checked(path, digest):
    assert sha(path.read_bytes()) == digest, path.name
    return path


def market_prints(path, asset):
    with ZipFile(path) as archive:
        [member] = archive.namelist()
        assert member.removesuffix(".csv") == path.stem
        with archive.open(member) as data:
            last_id, previous = None, 0
            for row in csv.reader(io.TextIOWrapper(data, encoding="ascii")):
                ident, price, amount, _, stamp, maker, *_ = row
                ident, stamp = int(ident), int(stamp)
                assert len(str(stamp)) == 16
                assert last_id is None or ident == last_id + 1, (asset, last_id, ident)
                assert previous <= stamp
                maker = maker.lower()
                assert maker in {"true", "false"}
                last_id, previous = ident, stamp
                yield (
                    ident,
                    stamp,
                    Decimal(price),
                    Decimal(amount),
                    TradeType.SELL if maker == "true" else TradeType.BUY,
                )


def archive_prints(path, asset):
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance" and row["symbol"] == asset + "USDT"
            yield (
                int(row["id"]),
                int(row["timestamp"]),
                Decimal(row["price"]),
                Decimal(row["amount"]),
                TradeType(row["side"].upper()),
                int(row["local_timestamp"]),
            )


def compare_prints(official, tardis, asset, counts):
    secondary = archive_prints(tardis, asset)
    archived = next(secondary, None)
    for record in market_prints(official, asset):
        ident, stamp, *_ = record
        while archived is not None and archived[0] < ident:
            counts["tardis_only"] += 1
            archived = next(secondary, None)
        if archived is not None and archived[0] == ident:
            assert record == archived[:5], (asset, record, archived)
            counts["exact"] += 1
            counts["arrival_before_event"] += int(archived[5] < stamp)
            delay = archived[5] - stamp
            counts["max_receive_latency_us"] = max(
                counts["max_receive_latency_us"], delay
            )
            archived = next(secondary, None)
        else:
            counts["binance_only"] += 1
        yield record
    if archived is not None:
        counts["tardis_only"] += 1 + sum(1 for _ in secondary)


def quotes(path, asset):
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        previous = 0
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance" and row["symbol"] == asset + "USDT"
            receive = int(row["local_timestamp"])
            event = int(row["timestamp"])
            assert receive >= previous and event <= receive
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            assert 0 < bid <= ask
            previous = receive
            yield receive, event, bid, ask


def explicit_config(env, asset):
    return env["PMMV1Config"](
        trading_pair=asset + "-USDT", buy_spreads="0.01", sell_spreads="0.01"
    )


async def author_actions(controller):
    await controller.control_task()
    assert controller.actions_queue.qsize() <= 1
    return (
        []
        if controller.actions_queue.empty()
        else controller.actions_queue.get_nowait()
    )


def active_exec(action, idx):
    config = action.executor_config
    return SimpleNamespace(
        id=f"{config.level_id}-{idx}",
        is_active=True,
        is_trading=False,
        timestamp=config.timestamp,
        custom_info={"level_id": config.level_id},
        config=config,
    )


def first_quote(provider, action):
    side = action.executor_config.side
    return {
        "level": action.executor_config.level_id,
        "side": side.value,
        "time": utc(provider.time() * SECOND),
        "mid": str(provider.mid),
        "limit": str(action.executor_config.price),
        "quantity": str(action.executor_config.amount),
    }


def limit_interaction(executor, event_micros, price, quantity, liquidity):
    age = event_micros - executor.timestamp * SECOND
    if age <= 0:
        return None
    direction = 1 if executor.config.side == TradeType.BUY else -1
    gap = (price - executor.config.price) * direction
    gap_ticks = int(gap / Decimal("0.01"))
    prev = liquidity.get("nearest_price_in_tick_units", gap_ticks)
    liquidity["nearest_price_in_tick_units"] = min(prev, gap_ticks)
    if gap > 0:
        return None
    liquidity["price_touch_or_through"] += 1
    if gap < 0:
        liquidity["strict_price_through"] += 1
        if quantity is not None and quantity >= executor.config.amount:
            liquidity["strict_print_with_full_size"] += 1
    return gap


async def scan(env, inputs, asset):
    prefix = asset + "USDT"
    qpath = checked(inputs / "quotes" / (prefix + ".csv.gz"), HASHES[asset]["quotes"])
    tpath = checked(inputs / "trades" / (prefix + ".csv.gz"), HASHES[asset]["trades"])
    official = checked(
        inputs / "official" / (prefix + "-trades-2026-11-01.zip"),
        HASHES[asset]["official"],
    )
    checksum = (
        (official.parent / (official.name + ".CHECKSUM")).read_text().strip().split()
    )
    assert checksum == [HASHES[asset]["official"], official.name]
    comparison, flows = Counter(), Counter()
    hist = Counter()
    quote_liquidity, print_liquidity = Counter(), Counter()
    prints = compare_prints(official, tpath, asset, comparison)
    bidbook = quotes(qpath, asset)
    next_print, next_quote = next(prints), next(bidbook)
    start = DAY + 1
    provider = make_market(env, asset, None, start)
    controller = env["PMMV1"](explicit_config(env, asset), provider, asyncio.Queue())
    active = {}
    book = None
    initial, first_opportunity = [], None
    for at in range(start, DAY + 86400):
        stamp = at * SECOND
        provider._time = at
        while next_quote is not None and next_quote[0] <= stamp:
            book = next_quote
            flows["bidask_updates"] += 1
            for side, executable in (
                (TradeType.BUY, book[3]),
                (TradeType.SELL, book[2]),
            ):
                if side in active:
                    gap = limit_interaction(
                        active[side], book[1], executable, None, quote_liquidity
                    )
                    if gap is not None and first_opportunity is None:
                        first_opportunity = {
                            "type": "opposite_quote",
                            "side": side.value,
                            "stamp": utc(book[1]),
                            "price": str(executable),
                        }
            next_quote = next(bidbook, None)
        while next_print is not None and next_print[1] <= stamp:
            ident, when, px, qty, aggressor = next_print
            side = TradeType.BUY if aggressor == TradeType.SELL else TradeType.SELL
            flows["causal_prints_checked"] += 1
            if side in active:
                gap = limit_interaction(active[side], when, px, qty, print_liquidity)
                if gap is not None and first_opportunity is None:
                    first_opportunity = {
                        "type": "opposing_aggressor",
                        "trade_id": ident,
                        "side": side.value,
                        "stamp": utc(when),
                        "price": str(px),
                        "quantity": str(qty),
                    }
            next_print = next(prints, None)
        assert book is not None and book[0] <= stamp
        flows["max_reference_age_microseconds"] = max(
            flows["max_reference_age_microseconds"], stamp - book[0]
        )
        _, _, bid, ask = book
        provider.mid = (bid + ask) / 2
        controller.executors_info = list(active.values())
        controller.executors_update_event.set()
        actions = await author_actions(controller)
        for action in actions:
            if isinstance(action, CreateExecutorAction):
                config = action.executor_config
                assert config.side not in active and config.amount == 1
                assert (
                    env["get_order_type"](SimpleNamespace(config=config))
                    is OrderType.LIMIT
                )
                assert (
                    config.price < ask
                    if config.side == TradeType.BUY
                    else config.price > bid
                )
                flows["created_order_executors"] += 1
                active[config.side] = active_exec(
                    action, flows["created_order_executors"]
                )
                if len(initial) < 2:
                    initial.append(first_quote(provider, action))
            else:
                assert isinstance(action, StopExecutorAction) and action.keep_position
                [side] = [
                    side
                    for side, executor in active.items()
                    if executor.id == action.executor_id
                ]
                removed = active.pop(side)
                hist[str(at - removed.timestamp)] += 1
                flows["canceled_order_executors"] += 1
    flows["unprocessed_last_fraction_of_day_prints"] = int(
        next_print is not None
    ) + sum(1 for _ in prints)
    flows["unprocessed_last_fraction_of_day_book_updates"] = int(
        next_quote is not None
    ) + sum(1 for _ in bidbook)
    assert flows["created_order_executors"] == flows["canceled_order_executors"] + len(
        active
    )
    assert set(hist) == {"31"}
    for collection in (print_liquidity, quote_liquidity):
        for key in (
            "price_touch_or_through",
            "strict_price_through",
            "strict_print_with_full_size",
        ):
            collection[key] += 0
    return {
        "act_on": "2026-11-01, 00:00:01–23:59:59 UTC, one-second clock, instant observed executor state",
        "controller_ticks": 86399,
        "first_executor_proposals": initial,
        "immediate_ack_fixture": "Two-sided, at least 1 base plus twice mid in quote. No queue claims. Creates and cancels immediately acknowledged, before next control tick.",
        "active_at_window_end": len(active),
        "shadow_resting_age_at_cancel_seconds": hist,
        "prints": print_liquidity,
        "quotes": quote_liquidity,
        "market": flows,
        "tardis_binance_trade_comparison": comparison,
        "first_price_eligible_event_in_shadow_window": first_opportunity,
    }


async def native_checks(env, snapshots):
    results = {}
    for asset, sample in snapshots.items():
        px = Decimal(sample["first_executor_proposals"][0]["mid"])
        omitted = env["PMMV1Config"](trading_pair=asset + "-USDT")
        missing = env["PMMV1"](
            omitted,
            make_market(env, asset, px, DAY + 1, exact_native=True),
            asyncio.Queue(),
        )
        assert (omitted.buy_spreads, omitted.sell_spreads) == ("0.01", "0.01")
        default_error = None
        try:
            await missing.update_processed_data()
        except InvalidOperation as error:
            default_error = type(error).__name__
        assert default_error == "InvalidOperation"

        ready = explicit_config(env, asset)
        assert ready.buy_spreads == [0.01] and ready.sell_spreads == [0.01]
        sample_provider = make_market(env, asset, px, DAY + 1, exact_native=True)
        controller = env["PMMV1"](ready, sample_provider, asyncio.Queue())
        await controller.update_processed_data()
        assert controller.processed_data["reference_price"] == Decimal(1)
        engine = EngineHost(controller)
        await env["update_state"](
            engine,
            pd.Series({"timestamp": DAY + 1, "close_bt": px, "reference_price": px}),
        )
        assert controller.processed_data["reference_price"] == px
        actions = controller.determine_executor_actions()
        assert len(actions) == 2
        active = active_exec(actions[0], 1)

        # Acknowledged active and subsequently filled report. It exercises the exact state
        # interface with a labeled fixture, without claiming an exchange fill on this day.
        for tick, active_status in ((DAY + 2, True), (DAY + 3, False)):
            active.is_active = active_status
            active.close_type = None if active_status else CloseType.POSITION_HOLD
            controller.executors_info = [active]
            await env["update_state"](
                engine,
                pd.Series({"timestamp": tick, "close_bt": px, "reference_price": px}),
            )
        immediate = controller.determine_executor_actions()
        assert any(action.executor_config.level_id == "buy_0" for action in immediate)
        assert not controller._level_next_create_timestamps

        sample_provider._time = DAY + 1
        controller = env["PMMV1"](ready, sample_provider, asyncio.Queue())
        await controller.update_processed_data()
        first = controller.determine_executor_actions()[0]
        active = active_exec(first, 1)
        active.close_type = None
        controller.executors_info = [active]
        sample_provider._time = DAY + 2
        await controller.update_processed_data()
        active.is_active = False
        active.close_type = CloseType.POSITION_HOLD
        sample_provider._time = DAY + 3
        await controller.update_processed_data()
        cutoff = controller._level_next_create_timestamps["buy_0"]
        assert cutoff == DAY + 63
        assert "buy_0" not in controller.get_levels_to_execute()
        sample_provider._time = cutoff - 1
        assert "buy_0" not in controller.get_levels_to_execute()
        sample_provider._time = cutoff
        assert "buy_0" in controller.get_levels_to_execute()

        results[asset] = {
            "omitted_spread_values": [omitted.buy_spreads, omitted.sell_spreads],
            "omitted_spread_types": [
                type(omitted.buy_spreads).__name__,
                type(omitted.sell_spreads).__name__,
            ],
            "omitted_spread_update_error": default_error,
            "explicit_equal_spread": ready.buy_spreads,
            "native_provider_initialized_reference": "1",
            "native_injected_reference_after_row": str(px),
            "live_synced_observation_cooldown_seconds": 60,
            "native_tick_without_full_refresh_recreates_on_fill_observation": True,
            "balances_are_figured_from": "Explicit modeled opening amounts. The native simulator does not receive an actual account or matching queue.",
        }

    stamps = [DAY, DAY + 60, DAY + 120]
    fixture = pd.DataFrame(
        {"timestamp": stamps, "close": [100.0, 99.0, 98.0], "low": [97.0, 97.0, 97.0]},
        index=stamps,
    )
    order = SimpleNamespace(
        execution_strategy=env["ExecutionStrategy"].LIMIT,
        side=TradeType.BUY,
        price=Decimal("98.50"),
        amount=Decimal(1),
    )
    simulated = env["simulate"](None, fixture, order, 0.0002)
    assert simulated.close_type is CloseType.POSITION_HOLD
    assert simulated.executor_simulation.loc[DAY + 120, "filled_amount_quote"] == 98.0
    assert simulated.executor_simulation.loc[DAY + 60, "filled_amount_quote"] == 0
    assert (
        simulated.executor_simulation.loc[DAY + 120, "current_position_average_price"]
        == 98.0
    )
    return results, {
        "case": "Isolated native OrderExecutorSimulator on labeled synthetic candle rows; no live order or exchange fee observed.",
        "synthetic_buy_limit": "98.50",
        "intrabar_lows_ignored": [97, 97, 97],
        "closes": [100, 99, 98],
        "filled_at_open_labeled_row": utc((DAY + 120) * SECOND),
        "entry_price_uses_close": 98.0,
        "quantity_assumed_full": 1,
        "historical_order_book_queue_was_not_used": True,
    }


async def report(folder):
    env, trees = runtime(folder)
    scans = {}
    for asset in HASHES:
        scans[asset] = await scan(env, folder, asset)
        print(
            asset,
            scans[asset]["market"],
            scans[asset]["prints"],
            scans[asset]["quotes"],
            flush=True,
        )
    native, candle = await native_checks(env, scans)
    hints = {
        "authored_refresh": method(
            trees["pmm_v1.py"], "PMMV1", "_executors_to_refresh"
        ).lineno,
        "authored_filled_detection": method(
            trees["pmm_v1.py"], "PMMV1", "_detect_filled_executors"
        ).lineno,
        "authored_order_strategy": method(
            trees["pmm_v1.py"], "PMMV1", "_get_executor_config"
        ).lineno,
        "native_once_initialized": method(
            trees["backtesting_engine_base.py"],
            "BacktestingEngineBase",
            "run_backtesting",
        ).lineno,
        "native_update_state": method(
            trees["backtesting_engine_base.py"], "BacktestingEngineBase", "update_state"
        ).lineno,
        "native_candle_limit_simplification": method(
            trees["simulator.py"], "OrderExecutorSimulator", "simulate"
        ).lineno,
    }
    assert all(
        x["first_price_eligible_event_in_shadow_window"] is None for x in scans.values()
    ), "A historical price interaction requires a fill model or a truncated witness."
    return {
        "coverage": [
            [
                5983,
                "Pending · exact PMM V1 defaults, cooldown and two-asset causal quote scan",
                "Pinned constructor defaults leave spread strings invalid unless confirmed explicitly. Equal numeric spread inputs ran both historical Binance spot pairs at original 1 base and 1% levels. No public book or trade touched a resting order in the acknowledged shadow scope. The candle engine does not call the per-tick fill cooldown path and does not model exchange queues. Verified deployment and portfolio metrics remain unavailable.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "pinned_commit_dates": "2026-11-18T13:29:45Z (GitHub commit clock)",
        "source_files": {
            name: {"url": GITHUB + where, "sha256": digest}
            for name, (where, digest) in FILES.items()
        },
        "input_trade_and_book_spec": {
            "book_tape": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
            "trade_tape": "https://github.com/binance/binance-public-data#trades",
            "binance_maker_side": "https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints",
        },
        "scope": {
            "real_market_date_utc": "2026-11-01",
            "venue": "Binance spot",
            "published_default_pair": "BTC-USDT",
            "ETH_scope": "One explicit asset-only override. All other numeric settings identical.",
            "raw_missing_input": "No unspecified market trade or wallet values filled with guessed deployment data.",
            "authored_defaults": {
                "base_order_size": 1,
                "buy_spread": 0.01,
                "sell_spread": 0.01,
                "minimum_age_for_refresh": "strictly greater than 30 seconds",
                "filled_delay": 60,
                "static_bands_enabled": False,
                "inventory_skew_enabled": False,
                "tolerance_enabled": False,
                "executor_type": "ordinary LIMIT",
            },
            "price_step_replay_fixture": {"BTC-USDT": "0.01", "ETH-USDT": "0.01"},
            "causality_and_limits": "Reference quotes are consumed by archive local receive time no later than control time. Binance trade prints use exchange event time and are reconciled to Tardis market copies. Only events strictly later than a hypothetical order activation can be candidates. The controller decision has no access to future quotes or prints. The scan assumes immediate activation and cancellation and keeps orders unfilled to test whether an observed price interaction would invalidate that shadow path. Real latency, fees, account balances, displayed queue rank and historical order IDs are unavailable.",
            "sampling": "The archive date precedes the fixed Git commit. This is a historical counterfactual and makes no claim of an actual deployment.",
        },
        "market_inputs_sha256": HASHES,
        "market_inputs_urls": {
            asset: {
                "quotes": f"https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/{asset}USDT.csv.gz",
                "trades": f"https://datasets.tardis.dev/v1/binance/trades/2026/11/01/{asset}USDT.csv.gz",
                "official": f"https://data.binance.vision/data/spot/daily/trades/{asset}USDT/{asset}USDT-trades-2026-11-01.zip",
            }
            for asset in HASHES
        },
        "exact_source_lines": hints,
        "native_cooldown_checks": native,
        "native_limit_simulator_witness": candle,
        "causal_spot_history": scans,
        "verified_runtime": {
            "pydantic": pydantic.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    evidence = asyncio.run(report(args.inputs))
    raw = (json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode()
    output = ROOT / REPORT
    if args.build:
        output.write_bytes(raw)
    else:
        assert output.read_bytes() == raw
    print(f"Verified {output.name} sha256 {sha(raw)}")


if __name__ == "__main__":
    main()
