"""Replay Hummingbot Grid Strike offline using source-pinned native hooks."""

import argparse
import ast
import asyncio
import csv
import gzip
import hashlib
import io
import json
import logging
import math
import re
import textwrap
import typing
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pydantic

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GH = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
V2 = "hummingbot/strategy_v2/"
REPORT = "nonpine-round69-hummingbot-grid-strike-5978.json"
PAIR = "ETH-USDT"
SYM = "ETHUSDT"
MARKET = "binance"
DAY = 1772323200
US = 1_000_000
FEE = Decimal("0.001")
CAPITAL = Decimal(1000)
RESERVE = Decimal("0.1")
SOURCES = {
    "grid_strike.py": (
        "controllers/generic/grid_strike.py",
        "65878e0f648b258c644112bdd0c07fe3687fb9b3654fda6aa85f796fd05698bc",
    ),
    "backtest_grid_strike.py": (
        "scripts/backtest_grid_strike.py",
        "7e94e7c71efeab0cf77c39e71470e2273d520d22b23ebfb16720d6b088b3822e",
    ),
    "client_config.py": (
        "hummingbot/client/config/config_data_types.py",
        "30021373812e03931b936f94492273285e562e52c8834c2448e240e154f8e4e0",
    ),
    "controller_base.py": (
        V2 + "controllers/controller_base.py",
        "1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2",
    ),
    "trade_common.py": (
        "hummingbot/core/data_type/common.py",
        "b06a787e9ca30d07d9a319a1daa8bcdced727d5be84cacef32893c76e07b680b",
    ),
    "grid_executor.py": (
        V2 + "executors/grid_executor/grid_executor.py",
        "db4c0eebc2bc4f011691357f13fad8706cf461ad0b45d8e2b4e71ddd78fa0240",
    ),
    "grid_executor_data.py": (
        V2 + "executors/grid_executor/data_types.py",
        "2be2c43f6bfb8693fe7888db363379b77d7d7dce3861b1ecaf4810794c3ff9bd",
    ),
    "position_executor_data.py": (
        V2 + "executors/position_executor/data_types.py",
        "54f4b904726db51de8ce7e0221f4c09e46b780aeb0b1dac15f7465fa246a563f",
    ),
    "executor_config_base.py": (
        V2 + "executors/data_types.py",
        "9f9c60a70e25e7dee4288bbfcef43a228ffe7e2ae544fd19943e5df4b09a3b1a",
    ),
    "validation.py": (
        V2 + "executors/validation.py",
        "31ca6612070fdd46816625a93458e1a5e11709ce5a47c7f289f1bcc19999e09b",
    ),
    "distributions.py": (
        V2 + "utils/distributions.py",
        "89ea79975024c0e087e97c01f812babf17ff6992b55d2604b5122774cb29f03f",
    ),
    "executors_model.py": (
        V2 + "models/executors.py",
        "bb567313b858df2f908f7570199ff661b3f353d51fa6692ec40476ddeda584d6",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "binance_spot_connector.py": (
        "hummingbot/connector/exchange/binance/binance_exchange.py",
        "6a88ef4dfbe2dc53f3cf7f465b76454daa7626fc81822147928cb4f21e5d41f7",
    ),
}
MARKET_FILES = {
    "ETHUSDT-1m-2026-02-28.zip": (
        "https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1m/ETHUSDT-1m-2026-02-28.zip",
        "437b3e19f8564c05aa6d0e7b557a40f0c426cb8bf743cce43e90af8444d58718",
    ),
    "ETHUSDT-1m-2026-03-01.zip": (
        "https://data.binance.vision/data/spot/daily/klines/ETHUSDT/1m/ETHUSDT-1m-2026-03-01.zip",
        "4ccd316e1342d00bee15d58e98ace42f4eb83ac7673504a0625b48cd827649b1",
    ),
    "ETHUSDT-aggTrades-2026-03-01.zip": (
        "https://data.binance.vision/data/spot/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2026-03-01.zip",
        "464f1c28ff83c09592b5e974eeeceb1d277ddd985a6a7a6e54202134bf3925cb",
    ),
    "eth-spot-quotes.csv.gz": (
        "https://datasets.tardis.dev/v1/binance/quotes/2026/03/01/ETHUSDT.csv.gz",
        "6c6f28d44c8385e1d9e7640a84fe602d9ab31e53952f16bab2e7a89d1efb1243",
    ),
    "eth-spot-trades.csv.gz": (
        "https://datasets.tardis.dev/v1/binance/trades/2026/03/01/ETHUSDT.csv.gz",
        "e9df54cd315671c70c78577fedd7e5c71b46d6eec6e1ac7876aeb876f57cf3e0",
    ),
    "binance-spot-info-20251209.json": (
        "https://web.archive.org/web/20251209111642id_/https://api.binance.com/api/v3/exchangeInfo",
        "1d28e2ea39c634f862dd864fde513138b078502b45bf15923ec89d6c970dec8e",
    ),
}


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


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

    exec(  # noqa: S102 - executes exact SHA-pinned official offline methods.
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


class ShadowTracked:
    def __init__(self, order_id):
        self.order_id = order_id
        self.order = None

    @property
    def is_filled(self):
        return self.order is not None and self.order.state == "filled"

    @property
    def is_done(self):
        return self.order is not None and self.order.state in (
            "filled",
            "cancelled",
            "failed",
        )

    @property
    def fee_asset(self):
        return (
            None
            if self.order is None
            else ("ETH" if self.order.side == "BUY" else "USDT")
        )

    @property
    def executed_amount_base(self):
        return self.order.amount if self.is_filled else Decimal(0)

    @property
    def cum_fees_base(self):
        return self.order.base_fee if self.is_filled else Decimal(0)

    @property
    def cum_fees_quote(self):
        return self.order.fee_quote if self.is_filled else Decimal(0)


class Status(Enum):
    RUNNING = 1
    SHUTTING_DOWN = 2
    TERMINATED = 3


class ClosedOnCapture(Exception):
    """Published CLI handed config to its runner; no upstream network was entered."""


def runtime(folder):
    env = {
        **globals(),
        "Enum": Enum,
        "math": math,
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
        "BaseModel": pydantic.BaseModel,
        "Field": pydantic.Field,
        "ConfigDict": pydantic.ConfigDict,
        "model_validator": pydantic.model_validator,
        "ConnectorPair": SimpleNamespace,
        "CandlesConfig": SimpleNamespace,
        "OrderCandidate": SimpleNamespace,
        "PerpetualOrderCandidate": SimpleNamespace,
        "TrackedOrder": ShadowTracked,
        "CreateExecutorAction": SimpleNamespace,
        "RunnableStatus": Status,
        "s_decimal_0": Decimal(0),
    }
    raw = {name: load(folder / name, digest) for name, (_, digest) in SOURCES.items()}
    trees = {
        name: ast.parse(data, filename=name)
        for name, data in raw.items()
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
    validate = trees["validation.py"].body
    bind(
        [
            n
            for n in validate
            if isinstance(n, (ast.FunctionDef, ast.Assign, ast.AnnAssign))
        ],
        "validation.py",
        env,
    )
    for name, cls, base, fields in (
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
        ("distributions.py", "Distributions", "object", ("linear",)),
    ):
        bind([host_class(cls, base, pick(name, *fields, parent=cls))], name, env)
    use("position_executor_data.py", "TrailingStop", "TripleBarrierConfig")
    env["TripleBarrierConfig"].model_rebuild(_types_namespace=env)
    use("grid_executor_data.py", "GridLevelStates", "GridLevel", "GridExecutorConfig")
    use("grid_strike.py", "GridStrikeConfig", "GridStrike")
    for name in ("GridLevel", "GridExecutorConfig", "GridStrikeConfig"):
        env[name].model_rebuild(_types_namespace=env)
    use("backtest_grid_strike.py", "build_config", "main")
    guarded = next(
        node
        for node in trees["backtest_grid_strike.py"].body
        if isinstance(node, ast.If)
        and ast.unparse(node.test) == "__name__ == '__main__'"
    )
    parser = [
        n
        for n in guarded.body
        if isinstance(n, ast.Assign)
        or (
            isinstance(n, ast.Expr)
            and ast.unparse(n.value).startswith("parser.add_argument")
        )
    ]
    parser[-1].value.args = [ast.List(elts=[], ctx=ast.Load())]
    bind([ast.fix_missing_locations(n) for n in parser], "backtest_grid_strike.py", env)
    assert "df.iloc[0]['close']" in ast.unparse(
        pick("backtest_grid_strike.py", "fetch_recent_price")[0]
    )
    connector = pick(
        "binance_spot_connector.py", "_place_order", parent="BinanceExchange"
    )[0]
    assert "LIMIT_MAKER" in ast.unparse(connector)
    for what in ("price", "amount"):
        found = re.search(
            r"^    cdef object c_quantize_order_"
            + what
            + r"\([^\n]*\):\n((?: {8}[^\n]*\n)+)",
            raw["connector_base.pyx"].decode(),
            re.MULTILINE,
        )
        code = (
            f"def quantize_order_{what}(self, trading_pair, {what}):\n"
            + textwrap.indent(textwrap.dedent(found.group(1)), "    ")
        )
        bind(ast.parse(code).body, "connector_base.pyx", env)
    hooks = (
        "__init__",
        "end_time",
        "is_expired",
        "_generate_grid_levels",
        "update_grid_levels",
        "update_metrics",
        "update_position_metrics",
        "update_realized_pnl_metrics",
        "_reset_metrics",
        "_get_open_order_candidate",
        "_get_close_order_candidate",
        "get_take_profit_price",
        "get_open_orders_to_create",
        "get_open_order_ids_to_cancel",
        "get_close_orders_to_create",
        "get_close_order_ids_to_cancel",
        "_filter_levels_by_activation_bounds",
        "_sort_levels_by_proximity",
        "adjust_and_place_open_order",
        "adjust_and_place_close_order",
        "validate_sufficient_balance",
        "control_task",
        "control_triple_barrier",
        "stop_loss_condition",
        "limit_price_condition",
        "trailing_stop_condition",
        "take_profit_condition",
        "control_shutdown_process",
        "control_close_order",
        "cancel_open_orders",
        "place_close_order_and_cancel_open_orders",
        "process_order_canceled_event",
        "process_order_failed_event",
    )
    bind(
        [
            host_class(
                "NativeGrid",
                "GridHost",
                pick("grid_executor.py", *hooks, parent="GridExecutor"),
            )
        ],
        "grid_executor.py",
        env,
    )
    return env


def verified_zip(folder, name):
    digest = MARKET_FILES[name][1]
    assert (folder / (name + ".CHECKSUM")).read_text().split()[0] == digest
    return ZipFile(io.BytesIO(load(folder / name, digest)))


def candles(folder):
    with verified_zip(folder, "ETHUSDT-1m-2026-03-01.zip") as z:
        rows = list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode())))
    assert len(rows) == 1440
    for i, row in enumerate(rows):
        assert (
            int(row[0]) == (DAY + i * 60) * US
            and int(row[6]) == int(row[0]) + 60 * US - 1
        )
        assert int(row[8]) > 0
    return rows


def venue_rules(folder):
    name = "binance-spot-info-20251209.json"
    payload = load(folder / name, MARKET_FILES[name][1])
    info = json.loads(gzip.decompress(payload))
    symbol = next(s for s in info["symbols"] if s["symbol"] == SYM)
    assert symbol["status"] == "TRADING" and symbol["isSpotTradingAllowed"]
    assert "LIMIT_MAKER" in symbol["orderTypes"] and "MARKET" in symbol["orderTypes"]
    filters = {f["filterType"]: f for f in symbol["filters"]}
    return (
        SimpleNamespace(
            min_order_size=Decimal(filters["LOT_SIZE"]["minQty"]),
            min_base_amount_increment=Decimal(filters["LOT_SIZE"]["stepSize"]),
            min_price_increment=Decimal(filters["PRICE_FILTER"]["tickSize"]),
            min_notional_size=Decimal(filters["NOTIONAL"]["minNotional"]),
            max_order_size=Decimal(filters["LOT_SIZE"]["maxQty"]),
            max_market_order_size=Decimal(filters["MARKET_LOT_SIZE"]["maxQty"]),
        ),
        utc(info["serverTime"] / 1000),
        filters,
    )


async def published_config(env, reference):
    captured = []
    args = env["args"]

    class CLIEngine:
        @staticmethod
        def get_controller_config_instance_from_dict(config, controllers_module):
            assert controllers_module == "controllers"
            return env["GridStrikeConfig"](**config)

        async def run_backtesting(
            self, config, start, end, backtesting_resolution, trade_cost
        ):
            captured.append((config, start, end, backtesting_resolution, trade_cost))
            raise ClosedOnCapture

    async def fetch_price(connector, trading_pair, start, end):
        assert (connector, trading_pair, start, end) == (MARKET, PAIR, DAY, DAY + 86400)
        return float(reference)

    env.update(
        BacktestingEngineBase=CLIEngine,
        fetch_recent_price=fetch_price,
        time=SimpleNamespace(time=lambda: DAY + 86400, perf_counter=lambda: 0.0),
    )
    try:
        await env["main"](
            args.days,
            False,
            None,
            args.connector,
            args.trading_pair,
            args.amount,
            args.resolution,
            args.start_price,
            args.end_price,
            args.limit_price,
            args.side,
            args.take_profit,
            args.max_open_orders,
            args.leverage,
            args.grid_range,
        )
    except ClosedOnCapture:
        assert len(captured) == 1
    config, _, _, resolution, candle_cost = captured[0]
    assert resolution == "1m" and candle_cost == 0.0002
    assert config.connector_name == MARKET and config.trading_pair == PAIR
    assert (
        config.max_open_orders == 2
        and config.order_frequency == 3
        and config.max_orders_per_batch == 1
    )
    assert config.side.name == "BUY" and config.total_amount_quote == CAPITAL
    return config


class GridHost:
    """Offline strategy host for exact native executor methods."""

    def __init__(self, strategy, config, connectors, update_interval, max_retries):
        assert connectors == [MARKET] and update_interval == 1 and max_retries == 10
        self.config = config
        self._strategy = strategy
        self._status = Status.RUNNING
        self._current_retries = 0
        self._held_position_orders = []
        self.close_type = None

    @property
    def status(self):
        return self._status

    @property
    def is_perpetual(self):
        return False

    def logger(self):
        return logging.getLogger("grid5978")

    def get_price(self, connector, pair, price_type):
        return self._strategy.get_price_by_type(connector, pair, price_type)

    def get_trading_rules(self, connector, pair):
        assert connector == MARKET and pair == PAIR
        return self._strategy.rules

    def adjust_order_candidates(self, exchange, candidates):
        assert exchange == MARKET
        return candidates

    def place_order(self, **order):
        return self._strategy.submit(order)

    def get_in_flight_order(self, connector, order_id):
        assert connector == MARKET
        return self._strategy.orders[order_id]

    async def _sleep(self, duration):
        assert duration == 5

    def stop(self):
        self._status = Status.TERMINATED


class TapeOrder:
    def __init__(self, seq, order, price, amount, sent_at):
        self.seq = seq
        self.id = f"offline-{seq}"
        self.order_type = order["order_type"].name
        self.side = order["side"].name
        self.action = order["position_action"].name
        self.price, self.amount = price, amount
        self.sent_at = sent_at
        self.active_at = None
        self.level = None
        self.state = "scheduled"
        self.base_fee = self.fee_quote = self.execution_price = Decimal(0)
        self.filled_at = None
        self.fill_evidence = None
        self.admission = None
        self.completely_filled_event = asyncio.Event()

    def to_json(self):
        if self.state != "filled":
            raise ValueError("A native filled order must be fully settled")
        return {
            "client_order_id": self.id,
            "trade_type": self.side,
            "executed_amount_quote": str(self.amount * self.execution_price),
            "cumulative_fee_paid_quote": str(self.fee_quote),
        }


def quotes(folder):
    filename = "eth-spot-quotes.csv.gz"
    load(folder / filename, MARKET_FILES[filename][1])
    previous = 0
    with gzip.open(folder / filename, "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == MARKET and row["symbol"] == SYM
            loc, exch = int(row["local_timestamp"]), int(row["timestamp"])
            assert previous <= loc and exch <= loc
            previous = loc
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            assert bid < ask and bid > 0
            assert bid % Decimal("0.01") == ask % Decimal("0.01") == 0
            yield (
                loc,
                0,
                (bid, ask, Decimal(row["bid_amount"]), Decimal(row["ask_amount"])),
            )


def prints(folder):
    filename = "eth-spot-trades.csv.gz"
    load(folder / filename, MARKET_FILES[filename][1])
    previous = 0
    with gzip.open(folder / filename, "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == MARKET and row["symbol"] == SYM
            loc, exch = int(row["local_timestamp"]), int(row["timestamp"])
            assert previous <= loc and exch <= loc
            previous = loc
            side = row["side"].upper()
            assert side in ("BUY", "SELL")
            price, amount = Decimal(row["price"]), Decimal(row["amount"])
            assert price % Decimal("0.01") == 0 and amount % Decimal("0.0001") == 0
            yield loc, 1, (exch, int(row["id"]), side, price, amount)


class ShadowVenue:
    def __init__(self, env, rules, folder, latency_us):
        import heapq

        self.heapq = heapq
        self.env, self.rules, self.latency = env, rules, latency_us
        self.source = heapq.merge(
            quotes(folder), prints(folder), key=lambda row: row[:2]
        )
        self.next_row = next(self.source)
        self.book = None
        self.now = 0
        self.current_timestamp = None
        self.events = []
        self.orders = {}
        self.resting = {}
        self.stats = Counter()
        self.lots = {}
        self.fills = []
        self.trades = []
        self.native = None
        self.quote_cash = CAPITAL
        self.base_cash = RESERVE
        self.fee_base_total = Decimal(0)
        self.gross_closed = self.net_closed = Decimal(0)
        self.balance_peak = self.gross_peak = Decimal(0)
        self.mark_dd = self.gross_mark_dd = Decimal(0)
        self.open_base_seen = self.collateral_peak = Decimal(0)
        self.maximum_open_entries = 0
        self.last_submit_open = None
        self.book_min = Decimal("Infinity")
        self.book_max = Decimal(0)
        self.trade_min = Decimal("Infinity")
        self.trade_max = Decimal(0)

    def get_price_by_type(self, connector, pair, price_type):
        assert connector == MARKET and pair == PAIR and self.book is not None
        bid, ask, _, _ = self.book[1]
        return {"BestBid": bid, "BestAsk": ask, "MidPrice": (bid + ask) / 2}[
            price_type.name
        ]

    def time(self):
        return self.current_timestamp

    def initialize_rate_sources(self, pairs):
        assert (
            len(pairs) == 1
            and pairs[0].connector_name == MARKET
            and pairs[0].trading_pair == PAIR
        )

    def c_get_order_price_quantum(self, pair, _):
        assert pair == PAIR
        return self.rules.min_price_increment

    def c_get_order_size_quantum(self, pair, _):
        assert pair == PAIR
        return self.rules.min_base_amount_increment

    def submit(self, order):
        assert order["connector_name"] == MARKET and order["trading_pair"] == PAIR
        ot = order["order_type"].name
        assert ot in ("LIMIT_MAKER", "MARKET")
        raw_price, raw_amount = order["price"], order["amount"]
        amount = self.env["quantize_order_amount"](self, PAIR, raw_amount)
        price = (
            self.env["quantize_order_price"](self, PAIR, raw_price)
            if ot == "LIMIT_MAKER"
            else raw_price
        )
        seq = len(self.orders) + 1
        record = TapeOrder(seq, order, price, amount, self.now)
        if record.action == "OPEN":
            if self.last_submit_open is not None:
                assert self.now - self.last_submit_open >= 3 * US
            self.last_submit_open = self.now
        self.orders[record.id] = record
        self.stats[f"submitted_{record.side}_{ot}"] += 1
        self.heapq.heappush(
            self.events, (self.now + self.latency, seq, "submit", record.id)
        )
        return record.id

    def cancel(self, connector_name, trading_pair, order_id):
        assert connector_name == MARKET and trading_pair == PAIR
        record = self.orders[order_id]
        if record.state in ("scheduled", "resting"):
            self.heapq.heappush(
                self.events, (self.now + self.latency, record.seq, "cancel", record.id)
            )

    def attach(self):
        for level in self.native.grid_levels:
            for tracked in (level.active_open_order, level.active_close_order):
                if tracked and tracked.order is None:
                    tracked.order = self.orders[tracked.order_id]
                    tracked.order.level = level.id
        if self.native._close_order and self.native._close_order.order is None:
            self.native._close_order.order = self.orders[
                self.native._close_order.order_id
            ]

    def fail(self, record, reason):
        record.state = "failed"
        self.stats[f"rejected_{reason}"] += 1
        self.native.process_order_failed_event(
            None, None, SimpleNamespace(order_id=record.id)
        )
        if record.side == "BUY":
            self.last_submit_open = None

    def on_ack(self, event):
        _, _, action, oid = event
        record = self.orders[oid]
        if action == "cancel":
            if record.state in ("scheduled", "resting"):
                record.state = "cancelled"
                self.resting.pop(oid, None)
                self.stats["cancelled"] += 1
                self.native.process_order_canceled_event(
                    None, None, SimpleNamespace(order_id=oid)
                )
                if record.side == "BUY":
                    self.last_submit_open = None
            return
        if record.state == "cancelled":
            return
        assert record.state == "scheduled"
        bid, ask, bid_amount, _ = self.book[1]
        assert 0 <= self.now - self.book[0] <= 2 * US
        price = record.price if record.order_type == "LIMIT_MAKER" else bid
        if (
            record.amount < self.rules.min_order_size
            or record.amount * price < self.rules.min_notional_size
        ):
            self.fail(record, "venue_minimum")
            return
        assert record.amount <= self.rules.max_market_order_size
        # Both dated filters allow at least [0.8,1.2] of their weighted price on either side.
        # Full archived interval prices remain much tighter, confirmed independently below.
        assert Decimal(1800) < price < Decimal(2200)
        opens_quote = sum(
            (o.amount * o.price for o in self.resting.values() if o.side == "BUY"),
            Decimal(0),
        )
        closes_base = sum(
            (o.amount for o in self.resting.values() if o.side == "SELL"), Decimal(0)
        )
        if (
            record.side == "BUY"
            and opens_quote + record.amount * price > self.quote_cash
        ):
            self.fail(record, "available_quote")
            return
        if record.side == "SELL" and closes_base + record.amount > self.base_cash:
            self.fail(record, "available_base")
            return
        record.active_at = self.now
        record.admission = {
            "book_receipt_us": self.book[0],
            "bid": str(bid),
            "ask": str(ask),
            "bid_size_eth": str(bid_amount),
            "ask_size_eth": str(self.book[1][3]),
        }
        if record.order_type == "MARKET":
            assert (
                record.side == "SELL" and record.action == "CLOSE" and not self.resting
            )
            assert bid_amount >= record.amount
            self.execute(
                record,
                price,
                {
                    "method": "market bid at modeled ack",
                    "book_receipt_us": self.book[0],
                    "bid_amount": str(bid_amount),
                    "bid_price": str(price),
                },
            )
        elif (record.side == "BUY" and price >= ask) or (
            record.side == "SELL" and price <= bid
        ):
            self.fail(record, "post_only_would_cross")
        else:
            record.state = "resting"
            self.resting[oid] = record
            self.stats[f"admitted_{record.side}"] += 1
            self.maximum_open_entries = max(
                self.maximum_open_entries,
                sum(x.side == "BUY" for x in self.resting.values()),
            )
            assert self.maximum_open_entries <= 2

    def execute(self, record, price, evidence):
        assert record.state in ("resting", "scheduled")
        self.resting.pop(record.id, None)
        record.filled_at = self.now
        record.execution_price = price
        record.state = "filled"
        record.fee_quote = record.amount * price * FEE
        record.fill_evidence = evidence
        record.completely_filled_event.set()
        self.fills.append(record)
        self.stats[f"filled_{record.side}_{record.order_type}"] += 1
        if record.side == "BUY":
            assert record.level is not None and record.level not in self.lots
            record.base_fee = record.amount * FEE
            self.base_cash += record.amount - record.base_fee
            self.quote_cash -= record.amount * price
            self.fee_base_total += record.base_fee
            self.lots[record.level] = record
        elif record.level is None:
            assert record.order_type == "MARKET"
            assert (
                sum((x.amount for x in self.lots.values()), Decimal(0)) == record.amount
            )
            for name in list(self.lots):
                self.close_lot(name, record)
            self.base_cash -= record.amount
            self.quote_cash += record.amount * price - record.fee_quote
        else:
            self.close_lot(record.level, record)
            self.base_cash -= record.amount
            self.quote_cash += record.amount * price - record.fee_quote
        assert self.base_cash >= 0 and self.quote_cash >= 0
        self.open_base_seen = max(
            self.open_base_seen, sum((x.amount for x in self.lots.values()), Decimal(0))
        )

    def close_lot(self, name, out):
        entry = self.lots.pop(name)
        if out.order_type == "LIMIT_MAKER":
            assert entry.amount == out.amount
        gross = entry.amount * (out.execution_price - entry.execution_price)
        fees = entry.fee_quote + entry.amount * out.execution_price * FEE
        net = gross - fees
        self.trades.append(
            {
                "level": name,
                "amount_eth": str(entry.amount),
                "entry_id": entry.id,
                "exit_id": out.id,
                "entry_us": entry.filled_at,
                "exit_us": out.filled_at,
                "entry_price": str(entry.execution_price),
                "exit_price": str(out.execution_price),
                "gross_usdt": str(gross),
                "fees_usdt": str(fees),
                "net_usdt": str(net),
                "exit_type": out.order_type,
            }
        )
        self.gross_closed += gross
        self.net_closed += net

    def on_print(self, local_time, trade):
        exchange_time, trade_id, direction, trade_price, capacity = trade
        self.stats["causal_trade_prints"] += 1
        self.trade_min = min(self.trade_min, trade_price)
        self.trade_max = max(self.trade_max, trade_price)
        side = "BUY" if direction == "SELL" else "SELL"
        eligible = [
            order
            for order in self.resting.values()
            if order.active_at < exchange_time
            and order.side == side
            and (
                trade_price < order.price
                if side == "BUY"
                else trade_price > order.price
            )
        ]
        total_print_base = capacity
        for order in sorted(
            eligible,
            key=lambda order: (
                -order.price if side == "BUY" else order.price,
                order.seq,
            ),
        ):
            if order.amount > capacity:
                self.stats["strict_through_print_insufficient_atomic_size"] += 1
                break
            self.execute(
                order,
                order.price,
                {
                    "method": "single strict-through aggressive print matching order size",
                    "tardis_trade_id": trade_id,
                    "exchange_us": exchange_time,
                    "local_receipt_us": local_time,
                    "aggressor_side": direction,
                    "price": str(trade_price),
                    "available_base_before_this_fill": str(capacity),
                    "used_base": str(order.amount),
                    "original_raw_print_base": str(total_print_base),
                },
            )
            capacity -= order.amount

    def go(self, until_us):
        while True:
            if (
                self.events
                and self.events[0][0] <= until_us
                and self.events[0][0] <= self.next_row[0]
            ):
                event = self.heapq.heappop(self.events)
                self.now = event[0]
                self.on_ack(event)
            elif self.next_row[0] <= until_us:
                loc, kind, record = self.next_row
                self.now = loc
                if kind == 0:
                    self.book = loc, record
                    self.stats["causal_quote_rows"] += 1
                    self.book_min = min(self.book_min, record[0])
                    self.book_max = max(self.book_max, record[1])
                else:
                    self.on_print(loc, record)
                self.next_row = next(self.source)
            else:
                break
        self.now = until_us
        self.current_timestamp = until_us / US

    def mark_equity(self):
        bid = self.book[1][0]
        gross = self.gross_closed
        net = self.net_closed
        for entry in self.lots.values():
            marked = entry.amount * (bid - entry.execution_price)
            gross += marked
            net += marked - entry.fee_quote - entry.amount * bid * FEE
        self.balance_peak = max(self.balance_peak, net)
        self.gross_peak = max(self.gross_peak, gross)
        self.mark_dd = max(self.mark_dd, self.balance_peak - net)
        self.gross_mark_dd = max(self.gross_mark_dd, self.gross_peak - gross)
        exposure = sum(
            (entry.amount * entry.execution_price for entry in self.lots.values()),
            Decimal(0),
        )
        collateral = exposure + sum(
            (x.amount * x.price for x in self.resting.values() if x.side == "BUY"),
            Decimal(0),
        )
        self.collateral_peak = max(self.collateral_peak, collateral)


async def replay(env, folder, cfg, rules, latency):
    venue = ShadowVenue(env, rules, folder, latency)
    venue.go((DAY + 60) * US)
    controller = env["GridStrike"](cfg, market_data_provider=venue)
    actions = controller.determine_executor_actions()
    assert len(actions) == 1
    executor_cfg = actions[0].executor_config
    venue.native = native = env["NativeGrid"](venue, executor_cfg)
    await native.validate_sufficient_balance()
    assert native.status == Status.RUNNING
    created = int(venue.current_timestamp)
    top_at = None
    next_tick = created + 1
    while next_tick < DAY + 12 * 3600:
        venue.go(next_tick * US)
        was_shutting_down = native.status == Status.SHUTTING_DOWN
        await native.control_task()
        venue.attach()
        venue.mark_equity()
        if native.status == Status.SHUTTING_DOWN:
            if top_at is None:
                top_at = next_tick
            next_tick += 6 if was_shutting_down else 1
        elif native.status == Status.TERMINATED:
            break
        else:
            next_tick += 1
    assert native.status == Status.TERMINATED
    assert native.close_type.name in ("STOP_LOSS", "TAKE_PROFIT")
    assert not any((venue.lots, venue.resting, venue.events))
    assert all(
        o.state in ("filled", "cancelled", "failed") for o in venue.orders.values()
    )
    assert len(venue.trades) > 0 and venue.base_cash == RESERVE - venue.fee_base_total
    assert venue.net_closed == native.realized_pnl_quote
    assert venue.gross_closed - venue.net_closed == native.realized_fees_quote
    assert venue.book_min >= 1900 and venue.book_max <= 2100
    assert venue.trade_min >= 1900 and venue.trade_max <= 2100
    return venue, created, top_at


def crosscheck_binance_prints(folder, runs):
    per_run = []
    for venue, _, _ in runs:
        wrote = {}
        for order in venue.fills:
            if order.order_type != "LIMIT_MAKER":
                continue
            proof = order.fill_evidence
            ident = proof["tardis_trade_id"]
            if ident not in wrote:
                wrote[ident] = proof
            assert proof["price"] == wrote[ident]["price"]
            assert proof["exchange_us"] == wrote[ident]["exchange_us"]
        per_run.append(wrote)
    merged = per_run[0] | per_run[1]
    ascending = sorted(merged)
    found, cursor, previous_end_id = {}, 0, 0
    with (
        verified_zip(folder, "ETHUSDT-aggTrades-2026-03-01.zip") as archive,
        archive.open(archive.namelist()[0]) as raw,
    ):
        for row in csv.reader(io.TextIOWrapper(raw, encoding="utf8")):
            agg_id, price, qty, id_start, id_end, exch_us, buyer_maker, _ = row
            id_start, id_end, exch_us = int(id_start), int(id_end), int(exch_us)
            assert previous_end_id < id_start <= id_end
            previous_end_id = id_end
            while cursor < len(ascending) and ascending[cursor] <= id_end:
                ident = ascending[cursor]
                assert id_start <= ident and ident not in found
                proof = merged[ident]
                assert Decimal(price) == Decimal(proof["price"])
                assert Decimal(qty) >= Decimal(proof["original_raw_print_base"])
                assert (buyer_maker.lower() == "true") == (
                    proof["aggressor_side"] == "SELL"
                )
                # Individual trades aggregated into one record may span times; require exact timestamp when
                # the grouped exchange receipt covers one ID and a tight bound for batched receipts.
                tolerance = 0 if id_start == id_end else 100_000
                assert abs(proof["exchange_us"] - exch_us) <= tolerance
                found[ident] = {
                    "aggregate_id": int(agg_id),
                    "first_trade_id": id_start,
                    "last_trade_id": id_end,
                    "transaction_us": exch_us,
                    "base_eth": qty,
                    "trade_price": price,
                }
                cursor += 1
            if cursor == len(ascending):
                break
    assert len(found) == len(ascending)
    return found


def maxdraw(values):
    peak = Decimal(0)
    worst = Decimal(0)
    earned = Decimal(0)
    for value in values:
        earned += value
        peak = max(peak, earned)
        worst = max(worst, peak - earned)
    return worst


def summarize(venue, created, terminal, linked):
    gross_pnl = [Decimal(x["gross_usdt"]) for x in venue.trades]
    net = [Decimal(x["net_usdt"]) for x in venue.trades]
    fees = [Decimal(x["fees_usdt"]) for x in venue.trades]
    treasury_covered = CAPITAL + RESERVE * Decimal("1966.05")
    net_dd = maxdraw(net)
    return {
        "acknowledgments_assumed_us": venue.latency,
        "launch_at": utc(created),
        "native_barrier_at": utc(terminal),
        "termination_at": utc(venue.current_timestamp),
        "native_close_type": venue.native.close_type.name,
        "native_grid_levels": len(venue.native.grid_levels),
        "completed_round_trips": len(venue.trades),
        "gross_pnl_usdt": str(sum(gross_pnl)),
        "net_pnl_usdt": str(sum(net)),
        "fees_usdt": str(sum(fees)),
        "gross_wins": sum(x > 0 for x in gross_pnl),
        "net_wins": sum(x > 0 for x in net),
        "gross_closed_drawdown_usdt": str(maxdraw(gross_pnl)),
        "net_closed_drawdown_usdt": str(net_dd),
        "net_closed_drawdown_ratio_of_grid_quote_allocation": str(net_dd / CAPITAL),
        "gross_marked_drawdown_usdt": str(venue.gross_mark_dd),
        "net_marked_drawdown_usdt": str(venue.mark_dd),
        "fees_consumed_eth": str(venue.fee_base_total),
        "fee_reserve_initial_eth": str(RESERVE),
        "fee_reserve_final_eth": str(venue.base_cash),
        "fee_reserve_initial_usdt_equivalent_at_reference": str(
            treasury_covered - CAPITAL
        ),
        "initial_wallet_quote_and_fee_inventory_at_reference_usdt": str(
            treasury_covered
        ),
        "max_occupied_grid_notional_usdt": str(venue.collateral_peak),
        "max_observed_open_base_eth": str(venue.open_base_seen),
        "exact_account_available_quote_final": str(venue.quote_cash),
        "archive_observed_quote_price_range": [
            str(venue.book_min),
            str(venue.book_max),
        ],
        "archive_observed_print_price_range": [
            str(venue.trade_min),
            str(venue.trade_max),
        ],
        "event_counts": dict(venue.stats),
        "opening_concurrent_max": venue.maximum_open_entries,
        "fills": [
            {
                "order_id": o.id,
                "side": o.side,
                "order_type": o.order_type,
                "level": o.level,
                "submitted_us": o.sent_at,
                "acknowledged_us": o.active_at,
                "filled_us": o.filled_at,
                "own_order_price": str(o.price),
                "executed_price": str(o.execution_price),
                "size_eth": str(o.amount),
                "admission_quote": o.admission,
                "fill_evidence": o.fill_evidence,
                "official_aggregate_receipt": linked.get(
                    o.fill_evidence.get("tardis_trade_id")
                ),
            }
            for o in venue.fills
        ],
        "round_trips": venue.trades,
    }


def prior_5min_prices(folder):
    archive_name = "ETHUSDT-1m-2026-02-28.zip"
    with verified_zip(folder, archive_name) as z:
        rows = list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode())))[-5:]
    assert [int(r[0]) for r in rows] == list(range((DAY - 300) * US, DAY * US, 60 * US))
    low, high = min(Decimal(r[3]) for r in rows), max(Decimal(r[2]) for r in rows)
    assert low >= 1900 and high <= 2100
    return [str(low), str(high)]


async def evaluate(folder):
    env = runtime(folder)
    frame = candles(folder)
    ref = frame[0][4]
    prelude = prior_5min_prices(folder)
    cfg = await published_config(env, ref)
    rules, metadata_time, raw_filters = venue_rules(folder)
    runs = [await replay(env, folder, cfg, rules, ack) for ack in (250_000, 1_000_000)]
    linked = crosscheck_binance_prints(folder, runs)
    primary, sensitivity = [summarize(*run, linked) for run in runs]
    assert len(primary["fills"]) == 34 and primary["completed_round_trips"] == 17
    assert all(row["official_aggregate_receipt"] for row in primary["fills"])
    assert primary["opening_concurrent_max"] == 2
    assert primary["native_close_type"] == "TAKE_PROFIT"
    assert Decimal(primary["gross_pnl_usdt"]) == Decimal("0.568072")
    assert Decimal(primary["net_pnl_usdt"]) == Decimal("-0.278373746")
    assert sensitivity["completed_round_trips"] == 17
    gross = float(primary["gross_pnl_usdt"])
    net = float(primary["net_pnl_usdt"])
    result = {
        "id": 5978,
        "period": "2026-03-01",
        "group": "Hummingbot · Public trade-capacity replay",
        "market": "ETHUSDT spot",
        "currency": "USDT",
        "interval": "1m reference / 1s native grid cycle",
        "archive_interval": "Binance public L1 and raw trades",
        "exit": "Maker closes; native upper-grid termination",
        "trades": 17,
        "unsettled": 0,
        "gross": gross,
        "after_fees": net,
        "net": net,
        "fees": float(primary["fees_usdt"]),
        "execution": 0.0,
        "gross_wins": primary["gross_wins"],
        "fee_wins": primary["net_wins"],
        "net_wins": primary["net_wins"],
        "gross_dd": float(primary["gross_closed_drawdown_usdt"]),
        "fee_dd": float(primary["net_closed_drawdown_usdt"]),
        "net_dd": float(primary["net_closed_drawdown_usdt"]),
        "net_dd_pct": float(
            primary["net_closed_drawdown_ratio_of_grid_quote_allocation"]
        ),
    }
    return {
        "strategy_id": 5978,
        "coverage": [
            [
                5978,
                "Tested · Grid Strike public-capacity ETH lifecycle",
                "Published ETHUSDT spot settings executed on the pinned native grid steps with a causal first complete candle reference. A single complete March 1 grid produced 17 modeled round trips after strict-through execution capacity validated against Binance public aggregate receipts, with every position closed and results negative after regular spot fees.",
            ]
        ],
        "results": [result],
        "commit": COMMIT,
        "prior_evidence": "research/nonpine-round39-grid-strike-evidence.json",
        "source_files": {
            f: {"url": GH + p, "sha256": h} for f, (p, h) in SOURCES.items()
        },
        "public_market_files": {
            f: {"url": u, "sha256": h} for f, (u, h) in MARKET_FILES.items()
        },
        "config": cfg.model_dump(mode="json"),
        "fee_reference": "https://www.binance.com/en/fee/trading",
        "venue_price_and_size_filters": raw_filters,
        "venue_metadata_clock_utc": metadata_time,
        "metadata_coverage": "Venue rules use a public Dec 9, 2025 Binance spot capture. The venue tape cross-checks actual trade increments. Later spot metadata matched .01 price tick, .0001 lot increment and 5 USDT minimum. This scan does not assert exact same-day metadata or a private fee tier.",
        "first_closed_binance_candle": {
            "receipt_after_close_utc": utc(DAY + 60),
            "first_candle_open_us": int(frame[0][0]),
            "first_candle_close_us": int(frame[0][6]),
            "reference_usdt": ref,
            "verified_market_rows": len(frame),
            "pre_market_last_5min_candle_range": prelude,
        },
        "date_selection": "March 1 Binance ETH was fixed before the capacity run. It had the earliest visible daily first-bar-based grid boundary breach among inspected 2026 first-of-month spot candle samples. Single full grid lifecycle is an engineering witness, not a sampled win-rate estimate.",
        "scope": [
            "The exact CLI parser/build/run path provides bounds and settings; native initialization begins once the sizing reference candle is observable. It intentionally avoids replaying the same candle that produced these bounds as an entry.",
            "GridStrike determines the first valid executor and the exact GridExecutor methods run on 1s cycles through the first terminal cancellation. The modeled book, broker, fees, account, venue acknowledgment and transport are offline. No second grid or account was entered.",
            "For each limit a 250ms acknowledgment uses last received BBO to reject a crossing post-only request; 1000ms is a sensitivity. A maker order fills at its quantized resting price only after a later strictly worse-priced contra aggressive print can cover its entire size. The observed trade quantity is allocated at most once across eligible orders. Same-price and insufficient-size prints confer no fill. Live order queue and matching impact remain counterfactual.",
            "Source LIMIT_MAKER quantity and price floors, source 3s order frequency, one open per batch, maximum two working opening orders, native limit/control cancellation and source net P&L are checked. Book/print interval prices together with the five-minute pre-open candles keep all orders well inside captured percentage-price envelopes.",
            "Binance regular fees are 0.10% for maker and taker. ETH buy fees are valued at fill price and charged to ETH inventory; quote fees on sells. Separate 0.10 ETH static fee reserve supports native full-size sells with deduct_base_fees=False. Equity excludes passive price drift of the reserve. No margin/funding is applicable to spot.",
            "Primary workbook marks closed equity on allocated 1000 USDT grid capital for drawdown percentage. Intra-lifecycle marked drawdown is separately logged at 1s executable bid less modeled round-trip fees. Quote/print execution price and stated fees exhaust costs in this no-extra-slippage model.",
            "The source CLI candle simulator has its own 0.02% per-side assumed trade_cost and does not model this native receipt-based execution. R39 remains a non-qualifying candle simulation. The workbook records only the primary archived capacity run.",
        ],
        "primary": primary,
        "sensitivity": sensitivity,
        "pydantic_version": pydantic.__version__,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.inputs))
    path = ROOT / REPORT
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    if args.build:
        path.write_bytes(payload)
    else:
        assert path.read_bytes() == payload
    print("OK", REPORT, sha(payload))
    for model in (report["primary"], report["sensitivity"]):
        print(
            {
                k: model[k]
                for k in (
                    "acknowledgments_assumed_us",
                    "completed_round_trips",
                    "net_pnl_usdt",
                    "net_closed_drawdown_usdt",
                    "net_marked_drawdown_usdt",
                )
            }
        )
    print("Result", report["results"][0])


if __name__ == "__main__":
    main()
