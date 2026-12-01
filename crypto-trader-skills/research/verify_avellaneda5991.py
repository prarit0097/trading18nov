"""Verify source-projected Avellaneda indicator and quote math on public ETHBTC tape."""

import argparse
import ast
import csv
import gzip
import hashlib
import io
import json
import logging
import re
import textwrap
import warnings
from abc import ABC, abstractmethod
from collections import Counter, deque
from datetime import UTC, datetime, time
from decimal import Decimal
from itertools import chain
from math import ceil, floor
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from zipfile import ZipFile

import numpy as np
import scipy
import yaml
from scipy.optimize import OptimizeWarning, curve_fit

ROOT = Path(__file__).resolve().parent
COMMIT = "3351adad0a09f6a57a202219d3e52fe794672421"
GITHUB = f"https://github.com/hummingbot/hummingbot/blob/{COMMIT}/"
REPORT = "nonpine-round67-hummingbot-avellaneda-5991.json"
STRATEGY = "hummingbot/strategy/avellaneda_market_making/"
TESTS = "test/hummingbot/strategy/avellaneda_market_making/"
UTILS = "hummingbot/strategy/__utils__/"
DAY_ORIGINAL = int(datetime(2021, 11, 18, tzinfo=UTC).timestamp())
DAY_WITNESS = int(datetime(2021, 11, 1, tzinfo=UTC).timestamp())
US = 1_000_000
HOUR = 3600
SOURCES = {
    "avellaneda_market_making.pyx": (
        STRATEGY + "avellaneda_market_making.pyx",
        "68b5ab69ce91ecd0cec5772c137d8d48c27f889b218b46eb1f8430e86878e040",
    ),
    "avellaneda_market_making_config_map_pydantic.py": (
        STRATEGY + "avellaneda_market_making_config_map_pydantic.py",
        "fcd91d9fb8766201e0dc3e5492fe98b6688b7658d8afa2d5bb5d13e6accba554",
    ),
    "start.py": (
        STRATEGY + "start.py",
        "631f78261bfec73d1ceaecbeeb0bf830a8840e9a37c7499271a324430ba90dfd",
    ),
    "test_avellaneda_market_making_start.py": (
        TESTS + "test_avellaneda_market_making_start.py",
        "1690f393d13b92ff84247fc56fa4e4b23250352500420bfbea27b29883e737c5",
    ),
    "test_config.yml": (
        TESTS + "test_config.yml",
        "e7f15de3b92627ec9f09ebb47e856850f6f9c826795bc8e5ac8d2900e9eb6a34",
    ),
    "conditional_execution_state.py": (
        "hummingbot/strategy/conditional_execution_state.py",
        "08e950391b3de8e8de48e83591a7a9e8e648c4b96412a5fe5b874a7565435614",
    ),
    "ring_buffer.pyx": (
        UTILS + "ring_buffer.pyx",
        "8178d67966dc34511c80131f1addce2e8efdb31dc19e66fe09df4986c2bac97b",
    ),
    "base_trailing_indicator.py": (
        UTILS + "trailing_indicators/base_trailing_indicator.py",
        "5ff5786ba7b5d8e57094f7fecdb126a373a9bb87e693c9e3bd38a15377bcf00f",
    ),
    "instant_volatility.py": (
        UTILS + "trailing_indicators/instant_volatility.py",
        "50aff6bd95b3969a24181a060515ff1446a002836dd35c275e4acda3bc3b9d3f",
    ),
    "trading_intensity.pyx": (
        UTILS + "trailing_indicators/trading_intensity.pyx",
        "7b0b2ac256e3fb30723bb63b49fb13ab4395a97a0fa12183caba071d21ab43cc",
    ),
    "connector_base.pyx": (
        "hummingbot/connector/connector_base.pyx",
        "81a8b6af73c59f524630c6784a9d7855d8474be8c6172fd605df0aa311c65010",
    ),
    "market_trading_pair_tuple.py": (
        "hummingbot/strategy/market_trading_pair_tuple.py",
        "3b4567defd1847e7a7a11b5dc4cbe8dbc4d6b97d55db8f080cb5551471a4219b",
    ),
    "proposal_data_types.py": (
        "hummingbot/strategy/perpetual_market_making/data_types.py",
        "77138d49b5b36e51be60a145ff51d3bdd3c4a977a481594cbc70212f07971b35",
    ),
}
TARDIS_ROOT = "https://datasets.tardis.dev/v1/binance"
BINANCE_ROOT = "https://data.binance.vision/data/spot/daily/trades/ETHBTC"
INPUTS = {
    "ETHBTC-trades-2021-11-18.zip": (
        f"{BINANCE_ROOT}/ETHBTC-trades-2021-11-18.zip",
        "7c739a3c139c6e7473f7c99e349450e5e463355b8570fe7789d950e18540dfbf",
    ),
    "ETHBTC-trades-2021-11-01.zip": (
        f"{BINANCE_ROOT}/ETHBTC-trades-2021-11-01.zip",
        "6ae68b4505aab15610ee523e679da48502016bcd5f102ebf665e7e6c867e8b4e",
    ),
    "ETHBTC-quotes-2021-11-01.csv.gz": (
        f"{TARDIS_ROOT}/quotes/2021/11/01/ETHBTC.csv.gz",
        "46f7d7eafac2cd4e43984b274f7afa4c16eb876e42a8457aa6782a35dde3281b",
    ),
    "ETHBTC-trades-2021-11-01.csv.gz": (
        f"{TARDIS_ROOT}/trades/2021/11/01/ETHBTC.csv.gz",
        "f6ad26641d285c0c30146e611bd1edee35e0b25f4a6276268d4d9799b5db9563",
    ),
    "spot-exchange-info-20211121.json": (
        "https://web.archive.org/web/20211121030201id_/https://api.binance.com/api/v3/exchangeInfo",
        "210683ab16830557ed21ebd884b730651b892bb375bb1051a9ad3f56e659daab",
    ),
}


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def verified(path, expected):
    data = path.read_bytes()
    assert sha(data) == expected, path.name
    return data


def item(nodes, name):
    return next(node for node in nodes if getattr(node, "name", None) == name)


def stamp(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def bind(public_ast, filename, env):
    import __future__

    exec(  # noqa: S102 - executes SHA-pinned routines in a read-only host.
        compile(
            ast.Module(body=public_ast, type_ignores=[]),
            filename,
            "exec",
            flags=__future__.annotations.compiler_flag,
        ),
        env,
    )


def named_call(tree, called):
    return next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == called
    )


def decimal_map(node):
    return {
        kv.arg: Decimal(str(kv.value.value))
        if isinstance(kv.value.value, (float, int))
        and not isinstance(kv.value.value, bool)
        else kv.value.value
        for kv in node.keywords
        if isinstance(kv.value, ast.Constant)
    }


def publisher_fixture(raw, env):
    test = ast.parse(raw["test_avellaneda_market_making_start.py"])
    configs = ast.parse(raw["avellaneda_market_making_config_map_pydantic.py"])
    cls = item(test.body, "AvellanedaStartTest")
    setup = item(cls.body, "setUp")
    assets = {}
    for node in setup.body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Attribute)
            and node.targets[0].attr in {"base", "quote"}
        ):
            assets[node.targets[0].attr] = ast.literal_eval(node.value)
    full = named_call(setup, "AvellanedaMarketMakingConfigMap")
    policy = decimal_map(full)
    begin_end = decimal_map(named_call(full, "FromDateToDateModel"))
    levels = decimal_map(named_call(full, "MultiOrderLevelModel"))
    hanging = decimal_map(named_call(full, "TrackHangingOrdersModel"))
    field_map = item(configs.body, "AvellanedaMarketMakingConfigMap")
    defaults = {}
    for node in field_map.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.value, ast.Call)
            and node.target.id
            in {
                "volatility_buffer_size",
                "trading_intensity_buffer_size",
                "inventory_target_base_pct",
                "order_optimization_enabled",
                "add_transaction_costs",
                "max_order_age",
                "should_wait_order_cancel_confirmation",
                "filled_order_delay",
                "order_override",
            }
        ):
            default = next(
                kw.value for kw in node.value.keywords if kw.arg == "default"
            )
            if isinstance(default, ast.Call):
                assert default.func.id == "Decimal"
                defaults[node.target.id] = Decimal(ast.literal_eval(default.args[0]))
            else:
                defaults[node.target.id] = ast.literal_eval(default)

    assert assets == {"base": "ETH", "quote": "BTC"}
    assert policy == {
        "exchange": "binance",
        "order_amount": Decimal(60),
        "order_refresh_time": Decimal(60),
        "min_spread": Decimal(2),
        "risk_factor": Decimal("1.11"),
        "order_amount_shape_factor": Decimal("0.33"),
    }
    assert levels == {"order_levels": 4, "level_distances": 1}
    assert hanging == {"hanging_orders_cancel_pct": 1}
    assert begin_end == {
        "start_datetime": "2021-11-18 15:00:00",
        "end_datetime": "2021-11-18 16:00:00",
    }
    assert (
        defaults["volatility_buffer_size"]
        == defaults["trading_intensity_buffer_size"]
        == 200
    )
    assert (
        defaults["order_optimization_enabled"] and not defaults["add_transaction_costs"]
    )

    class Recorder:
        def __init__(self):
            self.calls, self.cancels = [], []

        def process_tick(self, moment):
            self.calls.append(moment)

        def cancel_active_orders(self):
            self.cancels.append(True)

        def logger(self):
            return logging.getLogger("avellaneda")

    start_time, end_time = [
        datetime.fromisoformat(begin_end[k]) for k in ("start_datetime", "end_datetime")
    ]
    assert start_time.tzinfo is None and end_time.tzinfo is None
    state = env["RunInTimeConditionalExecutionState"](start_time, end_time)
    tracer = Recorder()
    for second in (
        start_time.timestamp() - 1,
        start_time.timestamp(),
        end_time.timestamp() - 1,
        end_time.timestamp(),
    ):
        state.process_tick(second, tracer)
    assert len(tracer.calls) == len(tracer.cancels) == 2
    assert state.closing_time == 3600000 and state.time_left == 0

    return (
        {
            "authored_test_market": "ETH-BTC",
            "authored_startup_settings": {
                k: str(v) if isinstance(v, Decimal) else v for k, v in policy.items()
            },
            "timing_from_authored_fixture": begin_end,
            "timing_timezone": "Naive datetime converted with host timezone by the exact scheduler. No author timezone published.",
            "native_session_edges_confirmed": "start included, end excluded, off-window asks to cancel active orders",
            "configured_levels": {k: str(v) for k, v in levels.items()},
            "hanging_orders_cancel_pct": str(hanging["hanging_orders_cancel_pct"]),
            "selected_active_defaults": {
                k: str(v) if isinstance(v, Decimal) else v for k, v in defaults.items()
            },
            "separate_yaml_fixture": yaml.safe_load(raw["test_config.yml"]),
        },
        policy,
        defaults,
        levels,
    )


def cython_method(text, name, args):
    """Preserve executable method bodies, making Cython declarations Python-compatible."""
    header = re.search(
        rf"^    (?:def |cdef )[^\n]*\b{re.escape(name)}\(self[^\n]*\)(?: -> [^:\n]+)?:[^\n]*\n",
        text,
        re.MULTILINE,
    )
    assert header, name
    body = []
    declaration = False
    for line in text[header.end() :].splitlines():
        if line and not line.startswith("        "):
            break
        stripped = line.strip()
        if stripped == "cdef:":
            declaration = True
            continue
        if (
            declaration
            and line.startswith("            ")
            and not line.startswith("                ")
            and stripped
        ):
            fixed = re.match(r"\S+\s+\w+\s*(=.*)?$", stripped)
            assert fixed is not None, (name, stripped)
            if fixed.group(1):
                body.append("        " + stripped.split(" ", 1)[1])
            continue
        declaration = False
        if stripped.startswith("cdef "):
            continue
        body.append(line)
    return (
        f"def {name}(self{', ' + args if args else ''}):\n"
        + textwrap.indent(textwrap.dedent("\n".join(body)), "    ")
        + "\n"
    )


class RingBuffer:
    """Equivalent storage for ordered float samples, with the authored wrap checked."""

    def __init__(self, length):
        self.length = length
        self.samples = deque(maxlen=length)

    def add_value(self, value):
        self.samples.append(float(np.float32(float(value))))

    def get_as_numpy_array(self):
        return np.asarray(self.samples, dtype=np.float64)

    def get_last_value(self):
        return self.samples[-1] if self.samples else np.nan

    @property
    def is_full(self):
        return len(self.samples) == self.length


def source_runtime(folder):
    raw = {
        name: verified(folder / name, digest) for name, (_, digest) in SOURCES.items()
    }
    env = {
        **globals(),
        "ABC": ABC,
        "NamedTuple": NamedTuple,
        "ExchangeBase": BookMarket,
        "abstractmethod": abstractmethod,
        "time": time,
        "chain": chain,
        "OptimizeWarning": OptimizeWarning,
        "curve_fit": curve_fit,
        "warnings": warnings,
        "floor": floor,
        "ceil": ceil,
        "s_decimal_zero": Decimal(0),
        "OrderBookEvent": SimpleNamespace(TradeEvent="TradeEvent"),
        "PriceType": SimpleNamespace(MidPrice="MidPrice"),
        "TradesForwarder": lambda instance: instance,
        "pmm_logger": None,
    }
    for name, classes in (
        ("base_trailing_indicator.py", ["BaseTrailingIndicator"]),
        ("instant_volatility.py", ["InstantVolatilityIndicator"]),
        (
            "conditional_execution_state.py",
            [
                "ConditionalExecutionState",
                "RunAlwaysExecutionState",
                "RunInTimeConditionalExecutionState",
            ],
        ),
        ("proposal_data_types.py", ["PriceSize", "Proposal"]),
        ("market_trading_pair_tuple.py", ["MarketTradingPairTuple"]),
    ):
        tree = ast.parse(raw[name], filename=name)
        bind([item(tree.body, cls) for cls in classes], name, env)
    ring = raw["ring_buffer.pyx"].decode()
    assert "return self._buffer[self._delimiter-1]" in ring
    assert "_delimiter" in ring and "np.arange" in ring
    assert "c_add_value(self, float val)" in ring
    intensity = (
        raw["trading_intensity.pyx"]
        .decode()
        .split("cdef class TradingIntensityIndicator:", 1)[1]
    )
    calls = {
        "__init__": "order_book, price_delegate, sampling_length=30",
        "c_calculate": "timestamp",
        "c_register_trade": "trade",
        "c_estimate_intensity": "",
        "is_sampling_buffer_full": "",
    }
    definitions = {}
    for name, args in calls.items():
        local = ast.parse(cython_method(intensity, name, args))
        bind(local.body, "trading_intensity.pyx", env)
        definitions[name] = (
            property(env[name]) if name == "is_sampling_buffer_full" else env[name]
        )
    env["Intensity"] = type("Intensity", (), definitions)
    market_source = raw["connector_base.pyx"].decode()
    for name, params in (
        ("c_quantize_order_price", "trading_pair, price"),
        ("c_quantize_order_amount", "trading_pair, amount"),
    ):
        bind(
            ast.parse(cython_method(market_source, name, params)).body,
            "connector_base.pyx",
            env,
        )
        setattr(BookMarket, name, env[name])

    strategy = raw["avellaneda_market_making.pyx"].decode()
    extracted = (
        ("c_calculate_inventory", ""),
        ("c_calculate_target_inventory", ""),
        ("c_is_algorithm_ready", ""),
        ("c_calculate_reservation_price_and_optimal_spread", ""),
        ("_get_level_spreads", ""),
        ("_create_proposal_based_on_order_levels", ""),
        ("c_create_base_proposal", ""),
        ("c_apply_order_amount_eta_transformation", "proposal"),
        ("c_apply_order_optimization", "proposal"),
    )
    for name, args in extracted:
        bind(
            ast.parse(cython_method(strategy, name, args)).body,
            "avellaneda_market_making.pyx",
            env,
        )
        setattr(Projection, name, env[name])
    assert "self._trading_intensity.calculate(timestamp)" in strategy
    assert re.search(r"self[.]_limit_order_type = .*get_maker_order_type", strategy)
    assert "self.c_apply_budget_constraint(proposal)" in strategy
    return env, raw


class BookMarket:
    def __init__(self, rules):
        self.rules = rules
        self.bid = self.ask = None
        self.balance = {}

    def c_get_order_price_quantum(self, _pair, _price):
        return Decimal(self.rules["price_tick"])

    def c_get_order_size_quantum(self, _pair, _amount):
        return Decimal(self.rules["quantity_step"])

    def get_balance(self, asset):
        return self.balance[asset]

    def get_price_by_type(self, _kind):
        return (self.bid + self.ask) / 2

    def get_price_for_volume(self, _pair, is_buy, quantity):
        assert quantity == 0, (
            "Own-order volume and deeper depth are required for nonzero requests"
        )
        return SimpleNamespace(result_price=self.ask if is_buy else self.bid)

    def c_add_listener(self, tag, listener):
        assert tag == "TradeEvent" and listener is not None


class Projection:
    def __init__(self, env, market, cfg, defaults, levels, state):
        self._market_info = env["MarketTradingPairTuple"](
            market, "ETH-BTC", "ETH", "BTC"
        )
        self.market = market
        self.trading_pair, self.base_asset, self.quote_asset = self._market_info[1:]
        self._config_map = SimpleNamespace(**cfg, **defaults)
        self._avg_vol = env["InstantVolatilityIndicator"](
            sampling_length=defaults["volatility_buffer_size"]
        )
        self._trading_intensity = env["Intensity"](
            order_book=market,
            price_delegate=market,
            sampling_length=defaults["trading_intensity_buffer_size"],
        )
        self._execution_state = state
        self.gamma, self.eta = cfg["risk_factor"], cfg["order_amount_shape_factor"]
        self.order_levels = int(levels["order_levels"])
        self.level_distances = levels["level_distances"]
        self.inventory_target_base = defaults["inventory_target_base_pct"] / 100
        self.order_override = defaults["order_override"]
        self._is_debug = False
        self._optimal_bid = self._optimal_ask = Decimal(0)
        self._reservation_price = self._optimal_spread = Decimal(0)
        self.active_orders = []
        self.last_proposal = None
        self.cancel_checks = 0

    def get_price(self):
        return self.market.get_price_by_type("MidPrice")

    def get_price_for_volume(self, _pair, is_buy, quantity):
        return self.market.get_price_for_volume(is_buy, quantity)

    def get_volatility(self):
        return Decimal(str(self._avg_vol.current_value))

    def process_tick(self, _timestamp):
        self._alpha = Decimal(self._trading_intensity._alpha)
        self._kappa = Decimal(self._trading_intensity._kappa)
        self.c_calculate_reservation_price_and_optimal_spread()
        if self._optimal_bid > 0 and self._optimal_ask > 0:
            result = self.c_create_base_proposal()
            self.c_apply_order_amount_eta_transformation(result)
            self.c_apply_order_optimization(result)
            self.last_proposal = result
        else:
            self.last_proposal = None

    def cancel_active_orders(self):
        self.cancel_checks += 1

    def logger(self):
        return logging.getLogger("avellaneda5991")


def rules(folder):
    name = "spot-exchange-info-20211121.json"
    j = json.loads(verified(folder / name, INPUTS[name][1]))
    row = next(x for x in j["symbols"] if x["symbol"] == "ETHBTC")
    sector = {item["filterType"]: item for item in row["filters"]}
    assert row["status"] == "TRADING"
    return {
        "captured_utc": "2021-11-21T03:02:01+00:00",
        "exchange_server_time_utc": stamp(j["serverTime"] / 1000),
        "price_tick": sector["PRICE_FILTER"]["tickSize"],
        "quantity_step": sector["LOT_SIZE"]["stepSize"],
        "minimum_btc_value": sector["MIN_NOTIONAL"]["minNotional"],
        "scope": "Nearest verified rule snapshot used for quantization. Exact original or substituted replay day rules were unavailable.",
    }


def official_trades(folder, day):
    name = f"ETHBTC-trades-2021-11-{day}.zip"
    path = folder / name
    digest = INPUTS[name][1]
    verified(path, digest)
    assert path.with_name(name + ".CHECKSUM").read_text().split() == [digest, name]
    with ZipFile(path) as archive, archive.open(path.stem + ".csv") as raw:
        previous = None
        for row in csv.reader(io.TextIOWrapper(raw, encoding="ascii")):
            ident, price, amount, _, ms, buyer_maker, *_ = row
            ident, event = int(ident), int(ms) * 1000
            assert previous is None or (
                ident == previous[0] + 1 and event >= previous[1]
            )
            previous = ident, event
            assert buyer_maker.lower() in {"true", "false"}
            yield (
                ident,
                event,
                Decimal(price),
                Decimal(amount),
                buyer_maker.lower() == "true",
            )


def published_session_tape(folder):
    first = last = None
    with_range = []
    count = 0
    start, end = (DAY_ORIGINAL + 15 * HOUR) * US, (DAY_ORIGINAL + 16 * HOUR) * US
    for row in official_trades(folder, "18"):
        if first is None:
            first = row
        last = row
        count += 1
        if start <= row[1] < end:
            with_range.append(row)
    return {
        "official_raw_daily_prints": count,
        "daily_first_last_ids": [first[0], last[0]],
        "utc_illustration_only": {
            "prints_between_15_and_16_utc": len(with_range),
            "begin_first_trade": stamp(with_range[0][1] / US),
            "end_last_trade": stamp(with_range[-1][1] / US),
            "low_price_btc": str(min(x[2] for x in with_range)),
            "high_price_btc": str(max(x[2] for x in with_range)),
        },
        "order_book_available_for_exact_day": False,
        "free_access_probes": {
            "Tardis Nov18 spot quotes and book_snapshot_5": "401 without subscription key",
            "Binance Data Vision Nov18 spot bookTicker and bookDepth": "404",
        },
    }


def quotes(folder):
    name = "ETHBTC-quotes-2021-11-01.csv.gz"
    path = folder / name
    verified(path, INPUTS[name][1])
    prior = 0
    with gzip.open(path, "rt", encoding="ascii") as raw:
        for row in csv.DictReader(raw):
            assert row["symbol"] == "ETHBTC" and row["exchange"] == "binance"
            receive = int(row["local_timestamp"])
            event = int(row["timestamp"])
            bid, ask = Decimal(row["bid_price"]), Decimal(row["ask_price"])
            assert prior <= receive and event <= receive and 0 < bid <= ask
            prior = receive
            yield receive, bid, ask


def copied_prints(folder, stats):
    name = "ETHBTC-trades-2021-11-01.csv.gz"
    path = folder / name
    verified(path, INPUTS[name][1])
    official = official_trades(folder, "01")
    observed = next(official)
    prior = 0
    with gzip.open(path, "rt", encoding="ascii") as raw:
        for row in csv.DictReader(raw):
            assert row["symbol"] == "ETHBTC" and row["exchange"] == "binance"
            receive, event = int(row["local_timestamp"]), int(row["timestamp"])
            ident = int(row["id"])
            price, amt = Decimal(row["price"]), Decimal(row["amount"])
            assert prior <= receive and event <= receive
            prior = receive
            assert row["side"] in {"sell", "buy"}
            while observed is not None and observed[0] < ident:
                stats["official_only"] += 1
                observed = next(official, None)
            if observed is not None and observed[0] == ident:
                assert observed == (ident, event, price, amt, row["side"] == "sell"), (
                    observed,
                    ident,
                    event,
                    price,
                    amt,
                )
                stats["price_qty_time_and_side_match"] += 1
                observed = next(official, None)
            else:
                stats["collector_only"] += 1

            yield receive, event, price, amt
    stats["official_only"] += int(observed is not None) + sum(1 for _ in official)


def serialized_proposal(proposal, decision, market):
    return {
        "decision_utc": stamp(decision),
        "reference_bid": str(market.bid),
        "reference_ask": str(market.ask),
        "buys": [
            {"limit_btc": str(level.price), "quantity_eth": str(level.size)}
            for level in proposal.buys
        ],
        "sells": [
            {"limit_btc": str(level.price), "quantity_eth": str(level.size)}
            for level in proposal.sells
        ],
    }


def replay(folder, env, cfg, defaults, levels, metadata):
    align, counts, ranges = Counter(), Counter(), {}
    market = BookMarket(metadata)
    start = DAY_WITNESS + 15 * HOUR
    end = start + HOUR
    scheduler = env["RunInTimeConditionalExecutionState"](
        datetime.fromtimestamp(start, UTC), datetime.fromtimestamp(end, UTC)
    )
    signal = Projection(env, market, cfg, defaults, levels, scheduler)
    book_stream, trade_stream = quotes(folder), copied_prints(folder, align)
    next_quote, next_trade = next(book_stream), next(trade_stream)
    first_ready = first_fit = None
    distinct_buy = Counter()
    distinct_sell = Counter()
    recent = None
    witnesses = {}
    zero = None
    projected_snapshots = {start, start + 900, start + 1800, start + 2700, end - 1}
    for second in range(start - 600, end + 1):
        cutoff = second * US
        while next_quote is not None and next_quote[0] <= cutoff:
            recent = next_quote
            counts["causal_bbo_updates_through_close"] += 1
            next_quote = next(book_stream, None)
        assert recent is not None
        receive, market.bid, market.ask = recent
        assert receive <= cutoff
        counts["max_reference_age_us"] = max(
            cutoff - receive, counts["max_reference_age_us"]
        )
        if not market.balance:
            # Explicit frozen-workflow inventory fixture, independent of published settings.
            market.balance = {
                "ETH": Decimal(240),
                "BTC": Decimal(240) * signal.get_price(),
            }
            origin = {key: str(value) for key, value in market.balance.items()}
        while next_trade is not None and next_trade[0] <= cutoff:
            arrival, event, price, amount = next_trade
            if arrival >= (start - 600) * US:
                counts["causal_trade_inputs"] += 1
                signal._trading_intensity.c_register_trade(
                    SimpleNamespace(
                        timestamp=event / US, price=float(price), amount=float(amount)
                    )
                )
            next_trade = next(trade_stream, None)

        signal._avg_vol.add_sample(signal.get_price())
        signal._trading_intensity.c_calculate(second)
        if not signal.c_is_algorithm_ready():
            continue
        if first_ready is None:
            first_ready = second
        if first_fit is None and signal._trading_intensity._kappa > 0:
            first_fit = second
        scheduler.process_tick(second, signal)
        if not start <= second < end or signal.last_proposal is None:
            continue
        counts["estimator_ready_strategy_seconds"] += 1

        proposal = signal.last_proposal
        assert len(proposal.buys) == len(proposal.sells) == 4
        distinct_buy[str(len({level.price for level in proposal.buys}))] += 1
        distinct_sell[str(len({level.price for level in proposal.sells}))] += 1
        all_prices = [level.price for level in chain(proposal.buys, proposal.sells)]
        assert min(all_prices) > 0
        assert max(level.price for level in proposal.buys) < market.ask
        assert min(level.price for level in proposal.sells) > market.bid
        assert min(
            level.price * level.size for level in chain(proposal.buys, proposal.sells)
        ) >= Decimal(metadata["minimum_btc_value"])
        for name, value in (
            ("absolute_tick_volatility_btc", signal.get_volatility()),
            ("alpha", signal._alpha),
            ("kappa", signal._kappa),
            ("reservation_price_btc", signal._reservation_price),
            ("source_raw_spread_btc", signal._optimal_spread),
            ("closest_bid_btc", max(x.price for x in proposal.buys)),
            ("closest_ask_btc", min(x.price for x in proposal.sells)),
            (
                "max_pointwise_proposed_base_per_side_eth",
                max(
                    sum(level.size for level in p)
                    for p in (proposal.buys, proposal.sells)
                ),
            ),
        ):
            low, high = ranges.get(name, (value, value))
            ranges[name] = min(low, value), max(high, value)
        if second in projected_snapshots:
            witnesses[str(second - start)] = serialized_proposal(
                proposal, second, market
            )

        if zero is None:
            zero_run = Projection(env, market, cfg, defaults, levels, scheduler)
            zero_run._avg_vol = signal._avg_vol
            zero_run._trading_intensity = signal._trading_intensity
            inventory_restore = market.balance
            market.balance = {"ETH": Decimal(0), "BTC": Decimal(0)}
            zero_run.process_tick(second)
            assert zero_run.last_proposal is None
            market.balance = inventory_restore
            zero = {
                "signal_reference_time": stamp(second),
                "empty_balance_no_proposal": True,
            }

    assert counts["estimator_ready_strategy_seconds"] == HOUR
    assert signal.cancel_checks and first_ready <= start and first_fit <= start
    assert set(witnesses) == {"0", "900", "1800", "2700", "3599"}
    sum(1 for _ in trade_stream)  # Reconcile the rest of the full daily public prints.
    raw_ladder_span = (
        ranges["source_raw_spread_btc"][1]
        * levels["level_distances"]
        * (levels["order_levels"] - 1)
        / 200
    )
    assert raw_ladder_span < Decimal(metadata["price_tick"])
    assert all(int(k) <= 2 for k in (*distinct_buy, *distinct_sell))
    assert sum(distinct_buy.values()) == sum(distinct_sell.values()) == HOUR
    align["collector_only"] += 0
    align["official_only"] += 0
    return {
        "date_scope": "2021-11-01 15:00:00 through 15:59:59 UTC, with 14:50–15:00 warm-up",
        "fixture_fixed_inventory": origin,
        "first_native_full_buffers": stamp(first_ready),
        "first_positive_fitted_kappa": stamp(first_fit),
        "counts": counts,
        "whole_day_maker_side_trade_reconciliation": align,
        "native_float_input_semantics": "RingBuffer receives a C float and stores float64, so the harness explicitly casts to float32 first.",
        "source_price_and_budget_input_ranges": {
            name: {"min": str(low), "max": str(high)}
            for name, (low, high) in ranges.items()
        },
        "proposal_witnesses": witnesses,
        "collapsed_prices": {
            "configured_levels_per_side": 4,
            "buy_ticks_by_distinct_price_count": dict(sorted(distinct_buy.items())),
            "sell_ticks_by_distinct_price_count": dict(sorted(distinct_sell.items())),
            "source_ladder_span_upper_bound_btc": str(raw_ladder_span),
            "venue_quote_tick_btc": metadata["price_tick"],
            "cause": "The authored ladder step multiplies half of the raw formula spread by 1%. The 2% minimum clamps only reservation-based buy/sell anchors. At all sampled times the raw price span of four levels was below one venue tick.",
        },
        "zero_inventory_control": zero,
    }


def compare_price_envelope(folder, witness):
    open_utc = (DAY_WITNESS + 15 * HOUR) * US
    close_utc = open_utc + HOUR * US
    in_window = [
        row for row in official_trades(folder, "01") if open_utc <= row[1] < close_utc
    ]
    preopen = None
    in_books = []
    for row in quotes(folder):
        if row[0] < open_utc:
            preopen = row
            continue
        if row[0] >= close_utc:
            break
        in_books.append(row)
    in_books.insert(0, preopen)
    least_trade, high_trade = (
        min(row[2] for row in in_window),
        max(row[2] for row in in_window),
    )
    least_ask, high_bid = (
        min(row[2] for row in in_books),
        max(row[1] for row in in_books),
    )
    ranges = witness["source_price_and_budget_input_ranges"]
    greatest_buy = Decimal(ranges["closest_bid_btc"]["max"])
    lowest_sell = Decimal(ranges["closest_ask_btc"]["min"])
    assert greatest_buy < min(least_trade, least_ask)
    assert lowest_sell > max(high_trade, high_bid)
    return {
        "day": "2021-11-01 15:00:00 through 15:59:59 UTC",
        "official_trade_rows": len(in_window),
        "top_book_rows_including_last_pre_open_quote": len(in_books),
        "lowest_official_trade_price_btc": str(least_trade),
        "highest_official_trade_price_btc": str(high_trade),
        "lowest_observed_ask_btc": str(least_ask),
        "highest_observed_bid_btc": str(high_bid),
        "greatest_conditional_buy_limit_btc": str(greatest_buy),
        "lowest_conditional_sell_limit_btc": str(lowest_sell),
        "public_prices_ever_reached_any_projected_limit": False,
        "interpretation": "The entire observed session price envelope stays inside every projected buy and sell limit. The check uses all published prints and books over this witness hour without relying on a guessed order lifetime or queue.",
    }


def report(folder):
    env, raw = source_runtime(folder)
    fixture, cfg, defaults, levels = publisher_fixture(raw, env)
    original = published_session_tape(folder)
    metadata = rules(folder)
    print("Author configuration and exact-day public trades verified.", flush=True)
    witness = replay(folder, env, cfg, defaults, levels, metadata)
    return {
        "coverage": [
            [
                5991,
                "Pending · ETHBTC authored session and exact native quote math",
                "Published Binance ETH-BTC fixture specifies the session, risk and level parameters. Public trade prints exist for its original day, but the exact-day public quote/depth endpoints tested were unavailable. Exact projected source indicator and quote bodies ran on a nearby free public same-pair one-hour book and trade tape with declared inventory. Venue quantization collapsed four configured levels to at most two distinct prices per side. The author timezone, original order book/inventory, costs, queue and eligible fills remain unverified.",
            ]
        ],
        "results": [],
        "pinned_commit": COMMIT,
        "pinned_commit_utc": "2026-11-18T13:29:45Z",
        "source_files": {
            name: {"url": GITHUB + repo, "sha256": digest}
            for name, (repo, digest) in SOURCES.items()
        },
        "markets_files": {
            name: {"url": url, "sha256": digest}
            for name, (url, digest) in INPUTS.items()
        },
        "authored_fixture": fixture,
        "original_day_observations": original,
        "venue_precision_capture": metadata,
        "native_indicator_and_quote_witness": witness,
        "public_price_envelope_check": compare_price_envelope(folder, witness),
        "scope_and_limitations": {
            "published_agenda": "Starter parameters are pinned and re-read in the verifier. The exchange pair ETH-BTC is a real spot pair, separate from the COINALPHA-HBOT YAML. The startup test is a framework test, not evidence of deployment or an author portfolio. Date-times in that test are interpreted by the host's timezone, which is unspecified.",
            "witness_time": "The one-hour Nov 1 diagnostic moves only the test session date and makes the UTC interpretation explicit for byte-identical replay. Chronological archived venue best bid/ask, event/receive times and market prints are real. Source revision postdates the market archive.",
            "method": "Selected Cython method bodies are executed in Python after adapting declarations, and the original Python state and volatility classes are run exactly. The buffer keeps the same C float ingestion, sample order and length. Original intensity regresses price-distance and volume using SciPy dogbox. Both buffers must contain 200 samples. Historical CLOB reordering and full Hummingbot packaging were not executed.",
            "portfolio_and_orders": "Fixed 240 ETH plus their initial warmed-book exchange value in BTC is an explicit fixture. The evidence observes quote and eta calculation before budget and order submission. The native no-own-volume optimization is applied against real top quotes with zero existing orders. No historical order acknowledgements, hanging-order follow-up, priority, fees or fills are inferred.",
            "risk_and_result": "This spot market has no perpetual funding. No win rate, gross/net P&L or drawdown is measured and no stablecoin conversion is inferred.",
        },
        "public_references": {
            "publisher_strategy": "https://hummingbot.org/strategies/v1-strategies/avellaneda-market-making/",
            "venue_trade_archive": "https://github.com/binance/binance-public-data",
            "free_snapshot_access": "https://docs.tardis.dev/downloadable-csv-files",
            "tardis_binance_streams": "https://docs.tardis.dev/historical-data-details/binance",
        },
        "runtime": {
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pyyaml": yaml.__version__,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    evidence = report(args.inputs)
    data = (json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode()
    out = ROOT / REPORT
    if args.build:
        out.write_bytes(data)
    else:
        assert out.read_bytes() == data
    print(out.name, sha(data))
    print(evidence["native_indicator_and_quote_witness"]["counts"])


if __name__ == "__main__":
    main()
