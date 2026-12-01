"""Verify public BTC/ETH sizing capacity and pinned StatArb HEDGE accounting."""

import argparse
import ast
import asyncio
import bisect
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import logging
import typing
from collections import Counter
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pandas as pd
import pydantic

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round71-hummingbot-stat-arb-5985-hedge.json"
R68_SHA = "2fce81e57bd216898f4d69cdf3f65cbcdce8eb5250539b4b334731554af2628c"
V2 = "hummingbot/strategy_v2/"
DAY = 1793491200
US = 1_000_000
START = DAY + 300 * 60
PAIRS = ("BTC-USDT", "ETH-USDT")
CONNECTOR = "binance_perpetual"
ACK_US = 1_250_000
TRADE_SHA = {
    "BTC": (
        "635a750afca5659cf7848487a1a8105e9dd8a38ce57254689b77ee7ec596efc4",
        "531d1668bbf26779e6f7ce572988e5517f6fb150fd5498b8b22f43303325f114",
    ),
    "ETH": (
        "4379645aa8e5c0172a284e3d138629bcb1348296b10bf794f1fb9ff98a5627bb",
        "0364d84c58b57a79d0ab069611a40b1c17e455587a20cdb17d2c9f814f5d446c",
    ),
}
MORE_SOURCE = {
    "executor_data.py": (
        V2 + "executors/data_types.py",
        "9f9c60a70e25e7dee4288bbfcef43a228ffe7e2ae544fd19943e5df4b09a3b1a",
    ),
    "validation.py": (
        V2 + "executors/validation.py",
        "31ca6612070fdd46816625a93458e1a5e11709ce5a47c7f289f1bcc19999e09b",
    ),
    "position_data.py": (
        V2 + "executors/position_executor/data_types.py",
        "54f4b904726db51de8ce7e0221f4c09e46b780aeb0b1dac15f7465fa246a563f",
    ),
    "executors_model.py": (
        V2 + "models/executors.py",
        "bb567313b858df2f908f7570199ff661b3f353d51fa6692ec40476ddeda584d6",
    ),
    "executor_orchestrator.py": (
        V2 + "executors/executor_orchestrator.py",
        "bc026ea13f71e8ef02e96a8c93818269a6c7788cad309c72630cc23ca6796d6c",
    ),
    "order_executor.py": (
        V2 + "executors/order_executor/order_executor.py",
        "7ba680564d3b68edf78f8d80a885d599598035c7c6748abd9a37c89c293a4b09",
    ),
    "order_data.py": (
        V2 + "executors/order_executor/data_types.py",
        "ff62fbd7c774754ba872d9692129f06e473821638277d850d80480f1cd67b409",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def base_verifier(path):
    assert sha(path.read_bytes()) == R68_SHA, path
    spec = importlib.util.spec_from_file_location("verify_statarb5985", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def bind_lifecycle(base, env, folder):
    env.update(
        {
            "Enum": Enum,
            "model_validator": pydantic.model_validator,
            "BaseModel": pydantic.BaseModel,
            "ConfigDict": pydantic.ConfigDict,
            "RunnableStatus": SimpleNamespace(SHUTTING_DOWN="SHUTTING_DOWN"),
            **{
                k: getattr(typing, k)
                for k in (
                    "List",
                    "Optional",
                    "Sequence",
                    "Union",
                    "Tuple",
                    "Set",
                    "Literal",
                )
            },
        }
    )
    all_sources = {**base.SOURCES, **MORE_SOURCE}
    trees = {
        f: ast.parse(base.verified(folder / f, sha256), filename=f)
        for f, (_, sha256) in all_sources.items()
        if f.endswith(".py")
    }

    def pick(file, parent, *names):
        nodes = (
            trees[file].body
            if parent is None
            else base.item(trees[file].body, parent).body
        )
        return [base.item(nodes, name) for name in names]

    def use(file, parent, *names):
        base.bind(pick(file, parent, *names), file, env)

    base.bind(
        [
            n
            for n in trees["validation.py"].body
            if isinstance(n, (ast.FunctionDef, ast.Assign, ast.AnnAssign))
        ],
        "validation.py",
        env,
    )
    use("executors_model.py", None, "CloseType")
    base.bind(
        [
            base.host_class(
                "ExecutorConfigBase",
                "BaseModel",
                pick(
                    "executor_data.py",
                    "ExecutorConfigBase",
                    "id",
                    "type",
                    "timestamp",
                    "controller_id",
                ),
            )
        ],
        "executor_data.py",
        env,
    )
    use("executor_data.py", None, "PositionSummary")
    use("position_data.py", None, "TrailingStop", "TripleBarrierConfig")
    for m in ("PositionSummary", "TrailingStop", "TripleBarrierConfig"):
        env[m].model_rebuild(_types_namespace=env)
    use("position_data.py", None, "PositionExecutorConfig")
    use(
        "order_data.py",
        None,
        "ExecutionStrategy",
        "LimitChaserConfig",
        "OrderExecutorConfig",
    )
    for m in ("PositionExecutorConfig", "LimitChaserConfig", "OrderExecutorConfig"):
        env[m].model_rebuild(_types_namespace=env)
    use("executor_orchestrator.py", None, "PositionHold")
    use(
        "executor_orchestrator.py",
        "ExecutorOrchestrator",
        "_update_positions_from_done_executors",
        "_determine_position_side",
        "_find_existing_position",
    )
    use(
        "position_executor.py",
        "PositionExecutor",
        "early_stop",
        "all_orders_completed",
        "take_profit_price",
    )
    env["position_shutdown"] = pick(
        "position_executor.py", "PositionExecutor", "control_shutdown_process"
    )[0]
    env["market_shutdown"] = pick(
        "order_executor.py", "OrderExecutor", "control_shutdown_process"
    )[0]
    for key in ("position_shutdown", "market_shutdown"):
        method = env[key]
        method.name = key
        base.bind([method], key, env)


async def hold_lifecycle(env, market_data, configs, order_prices, sizes, ack_prices):
    controller_id = "hedge-r71-accounting-control"
    status = env["CloseType"]
    side_enum = env["TradeType"]
    venue_mode = env["PositionMode"].HEDGE
    entry_infos, close_infos = [], []

    async def sleep(_):
        return None

    def receipt(identifier, cfg, qty, price, pos, fee):
        return {
            "client_order_id": identifier,
            "executed_amount_base": str(qty),
            "executed_amount_quote": str(qty * price),
            "cumulative_fee_paid_quote": str(qty * price * fee),
            "trade_type": cfg.side.name,
            "position": pos,
            "order_type": "LIMIT_MAKER" if pos == "OPEN" else "MARKET",
        }

    def completed(info_cfg, rows):
        return SimpleNamespace(
            executor_info=SimpleNamespace(
                config=info_cfg,
                close_type=status.POSITION_HOLD,
                is_done=True,
                connector_name=CONNECTOR,
                trading_pair=info_cfg.trading_pair,
                id=info_cfg.id,
                custom_info={"held_position_orders": rows},
            ),
        )

    for n, cfg in enumerate(configs):
        cfg.id = f"native-entry-{n}"
        assert cfg.type == "position_executor" and not hasattr(cfg, "position_action")
        row = receipt(
            cfg.id,
            cfg,
            sizes[cfg.trading_pair],
            order_prices[cfg.trading_pair],
            "OPEN",
            Decimal(".0002"),
        )
        tracked = SimpleNamespace(
            is_filled=True,
            is_done=True,
            order=SimpleNamespace(to_json=lambda row=row: row),
        )
        host = SimpleNamespace(
            _strategy=SimpleNamespace(current_timestamp=market_data.time()),
            _open_order=tracked,
            _close_order=None,
            _take_profit_limit_order=None,
            _held_position_orders=[],
            _sleep=sleep,
            stop=lambda: None,
        )
        host.all_orders_completed = lambda host=host: env["all_orders_completed"](host)
        env["early_stop"](host, keep_position=True)
        await env["position_shutdown"](host)
        assert (
            host.close_type == status.POSITION_HOLD
            and host._held_position_orders == [row]
        )
        entry_infos.append(completed(cfg, host._held_position_orders))

    def aggregator(mode):
        state = SimpleNamespace(
            active_executors={controller_id: []},
            positions_held={controller_id: []},
            executors_ids_position_held=[],
            strategy=SimpleNamespace(
                connectors={CONNECTOR: SimpleNamespace(position_mode=mode)}
            ),
            logger=lambda: logging.getLogger("statarb5985-holds"),
        )
        for k in ("_determine_position_side", "_find_existing_position"):
            setattr(state, k, env[k].__get__(state))
        return state

    def snapshots(state):
        summaries = []
        for held in state.positions_held[controller_id]:
            summary = held.get_position_summary(ack_prices[held.trading_pair])
            summaries.append((held, summary))
        return summaries

    state = aggregator(venue_mode)
    state.active_executors[controller_id].extend(entry_infos)
    env["_update_positions_from_done_executors"](state)
    before = snapshots(state)
    assert len(before) == 2 and all(h.side is None for h, _ in before)
    assert {(s.trading_pair, s.side.name) for _, s in before} == {
        (PAIRS[0], "SELL"),
        (PAIRS[1], "BUY"),
    }

    quant_config = env["StatArbConfig"](
        id=controller_id,
        connector_pair_dominant=market_data.dominant,
        connector_pair_hedge=market_data.hedge,
        min_amount_quote=78,
        total_amount_quote=156,
    )
    ctrl = env["StatArb"](quant_config, market_data_provider=market_data)
    ctrl.positions_held = [s for _, s in before]
    await ctrl.update_processed_data()
    assert ctrl.processed_data["signal"] == -1
    new_quotes = [a.executor_config for a in ctrl.get_executors_to_quote()]
    assert len(new_quotes) == 2
    admission_detail = []
    for next_order in new_quotes:
        pair = next_order.trading_pair
        old = next(s for _, s in before if s.trading_pair == pair)
        mid = ack_prices[pair]
        gap = Decimal(78) - old.amount_quote
        proposed = next_order.amount * mid
        assert 0 < gap < 3 and abs(proposed - 78) < Decimal("1e-24")
        admission_detail.append(
            {
                "pair": pair,
                "held_entry_notional": str(old.amount_quote),
                "target_gap": str(gap),
                "new_raw_quote_size": str(proposed),
            }
        )
    # Inject the opposite signal solely to exercise the exact reduction branch.
    ctrl.processed_data["signal"] = 1
    reductions = ctrl.get_executors_to_reduce_position_on_opposite_signal()
    assert len(reductions) == 2
    for i, action in enumerate(reductions):
        cfg = action.executor_config
        cfg.id = f"native-reduction-{i}"
        assert (
            cfg.position_action.name == "CLOSE"
            and cfg.execution_strategy.name == "MARKET"
        )
        row = receipt(
            cfg.id,
            cfg,
            cfg.amount,
            ack_prices[cfg.trading_pair],
            "CLOSE",
            Decimal(".0005"),
        )
        host = SimpleNamespace(
            _order=SimpleNamespace(
                is_open=False,
                is_filled=True,
                order=SimpleNamespace(to_json=lambda row=row: row),
            ),
            _held_position_orders=[],
            _partial_filled_orders=[],
            _sleep=sleep,
            stop=lambda: None,
        )
        await env["market_shutdown"](host)
        assert (
            host.close_type == status.POSITION_HOLD
            and host._held_position_orders == [row]
        )
        close_infos.append(completed(cfg, host._held_position_orders))
    state.active_executors[controller_id].extend(close_infos)
    env["_update_positions_from_done_executors"](state)
    after = snapshots(state)
    assert len(after) == 4
    for pair in PAIRS:
        residual = [(held, s) for held, s in after if s.trading_pair == pair]
        assert len(residual) == 2
        assert {s.side for _, s in residual} == {side_enum.BUY, side_enum.SELL}
        assert all(s.amount == sizes[pair] for _, s in residual)
    ctrl.positions_held = [s for _, s in after]
    duplicate_reductions = ctrl.get_executors_to_reduce_position_on_opposite_signal()
    assert len(duplicate_reductions) == 2
    assert [
        (a.executor_config.trading_pair, a.executor_config.amount)
        for a in duplicate_reductions
    ] == [
        (a.executor_config.trading_pair, a.executor_config.amount) for a in reductions
    ]
    control = aggregator(env["PositionMode"].ONEWAY)
    control.active_executors[controller_id].extend(entry_infos + close_infos)
    env["_update_positions_from_done_executors"](control)
    assert len(snapshots(control)) == 2 and all(
        s.amount == 0 for _, s in snapshots(control)
    )

    def describe(rows):
        return [
            {
                "pair": s.trading_pair,
                "lookup_side": h.side.name if h.side else None,
                "reported_side": s.side.name,
                "quantity": str(s.amount),
                "client_order_ids": sorted(h.order_ids),
            }
            for h, s in rows
        ]

    return {
        "executed_hooks": [
            "PositionExecutor.early_stop and control_shutdown_process",
            "StatArb.get_executors_to_reduce_position_on_opposite_signal",
            "OrderExecutor.control_shutdown_process",
            "ExecutorOrchestrator._update_positions_from_done_executors and HEDGE bucket resolution",
            "PositionHold.get_position_summary",
        ],
        "hedge_mode_holds_before_reductions": describe(before),
        "hedge_mode_report_after_balanced_close_receipts": describe(after),
        "oneway_routing_control_after_same_receipts": describe(snapshots(control)),
        "quote_gap_control_with_initial_pair_reported_held": admission_detail,
        "repeated_close_requests_from_residual_hedge_report": [
            {
                "pair": a.executor_config.trading_pair,
                "quantity": str(a.executor_config.amount),
                "side": a.executor_config.side.name,
            }
            for a in duplicate_reductions
        ],
        "fixture_scope": "Entry quantities and prices are anchored to an isolated public-capacity witness; backtest controller exposure, opposite signal and completed market reduction receipts are controlled inputs to native accounting, not historical execution claims.",
        "cause": "Native PositionExecutorConfig has no position_action field, so entry holdings are stored in None side buckets. Native OrderExecutor CLOSE configs do have position_action, so the paired market reductions resolve to explicit direction buckets. The exact lookup treats those labels as different from None, creates new holds and reports both sides after the fixture fills.",
        "remaining": "The source HEDGE accounting path needs a source-authorized handling of side identity, or separately sourced historical account-level position reconciliation. A quote-size adjustment alone cannot produce a verified native HEDGE flat state.",
    }


def market_assets(base):
    manifest = base.market_manifest()
    date = "2026-11-01"
    for asset, (trade_sha, agg_sha) in TRADE_SHA.items():
        sym = asset + "USDT"
        trade = sym + "-trades.csv.gz"
        agg = f"{sym}-aggTrades-{date}.zip"
        manifest[trade] = {
            "url": f"https://datasets.tardis.dev/v1/binance-futures/trades/2026/11/01/{sym}.csv.gz",
            "sha256": trade_sha,
        }
        manifest[agg] = {
            "url": f"https://data.binance.vision/data/futures/um/daily/aggTrades/{sym}/{agg}",
            "sha256": agg_sha,
        }
    return manifest


def minimum_parameters(base, published, books, rules):
    inputs = {}
    for pair in PAIRS:
        quote = books[pair][START]
        mid = (Decimal(quote[2]) + Decimal(quote[3])) / 2
        r = rules[pair]
        tick, w = r.min_price_increment, r.min_base_amount_increment
        lower = qfloor(mid * (1 - published.quoter_spread), tick)
        raw = r.min_notional_size / lower
        base_qty = max(
            r.min_order_size, (raw / w).to_integral_value(rounding=ROUND_CEILING) * w
        )
        usdt = (base_qty * mid).to_integral_value(rounding=ROUND_CEILING)
        inputs[pair] = {
            "mid": str(mid),
            "bid": quote[2],
            "ask": quote[3],
            "market_receipt_us": quote[1],
            "ordinary_min_notional": str(r.min_notional_size),
            "min_base_quantity": str(base_qty),
            "required_quote_ceiling_usdt": str(usdt),
        }
    unit = max(Decimal(x["required_quote_ceiling_usdt"]) for x in inputs.values())
    assert unit == 78
    config = {
        "id": "venue-minimum-only",
        "connector_pair_dominant": base.ConnectorPair(
            connector_name=CONNECTOR, trading_pair=PAIRS[0]
        ),
        "connector_pair_hedge": base.ConnectorPair(
            connector_name=CONNECTOR, trading_pair=PAIRS[1]
        ),
        "min_amount_quote": unit,
        "total_amount_quote": unit * 2,
    }
    return inputs, config


def qfloor(price, interval):
    return (price // interval) * interval


def tick_tape(base, folder, manifest, kind, pair, windows):
    name = f"{pair[:3]}USDT-{kind}.csv.gz"
    base.verified(folder / name, manifest[name]["sha256"])
    rows = []
    breaks = [start for start, _ in windows]
    previous = 0
    with gzip.open(folder / name, "rt", newline="") as stream:
        for r in csv.DictReader(stream):
            received = int(r["local_timestamp"])
            if received > windows[-1][1]:
                break
            j = bisect.bisect_right(breaks, received) - 1
            if j < 0 or received > windows[j][1]:
                continue
            actual = int(r["timestamp"])
            assert r["exchange"] == "binance-futures" and r["symbol"] == pair.replace(
                "-", ""
            )
            assert previous <= received and actual <= received
            previous = received
            if kind == "quotes":
                bid, ask = Decimal(r["bid_price"]), Decimal(r["ask_price"])
                assert bid < ask
                rows.append(
                    (
                        received,
                        bid,
                        ask,
                        Decimal(r["bid_amount"]),
                        Decimal(r["ask_amount"]),
                    )
                )
            else:
                rows.append(
                    (
                        received,
                        actual,
                        r["side"],
                        Decimal(r["price"]),
                        Decimal(r["amount"]),
                        int(r["id"]),
                    )
                )
    return [x[0] for x in rows], rows


def latest(book, us):
    timestamps, rows = book
    index = bisect.bisect_right(timestamps, us) - 1
    assert index >= 0 and 0 <= us - rows[index][0] < 3 * US
    return rows[index]


def capacity(trades, ack, end, side, limit, qty):
    timestamps, rows = trades
    for row in rows[
        bisect.bisect_right(timestamps, ack) : bisect.bisect_left(timestamps, end)
    ]:
        direction = "sell" if side == "BUY" else "buy"
        beyond = row[3] < limit if side == "BUY" else row[3] > limit
        if row[1] > ack and row[2] == direction and beyond and row[4] >= qty:
            return dict(
                zip(
                    (
                        "local_receipt_us",
                        "exchange_us",
                        "aggressor",
                        "print_price",
                        "print_size",
                        "trade_id",
                    ),
                    [row[0], row[1], row[2], str(row[3]), str(row[4]), row[5]],
                    strict=True,
                )
            )
    return None


def crosses(book, side, price):
    return price >= book[2] if side == "BUY" else price <= book[1]


async def isolated_windows(
    base, env, folder, provider, controller, rules, cfg, manifest
):
    probes = {}
    for i in range(300, 1441):
        provider.now = DAY + i * 60
        await controller.update_processed_data()
        if controller.processed_data["signal"]:
            probes[provider.now] = (
                int(controller.processed_data["signal"]),
                str(controller.processed_data["z_score"]),
                [a.executor_config for a in controller.determine_executor_actions()],
            )
    assert len(probes) == 102 and max(probes) + 32 < DAY + 86400
    all_windows = [((t - 2) * US, (t + 32) * US) for t in probes]
    books = {
        p: tick_tape(base, folder, manifest, "quotes", p, all_windows) for p in PAIRS
    }
    trades = {
        p: tick_tape(base, folder, manifest, "trades", p, all_windows) for p in PAIRS
    }
    summary = Counter()
    per_market = {p: Counter() for p in PAIRS}
    paired = []
    paired_cfg = []
    first = {}
    for second, (s, z, configs) in probes.items():
        assert len(configs) == 2
        row = []
        admitted_makers = []
        for spec in configs:
            p, side = spec.trading_pair, spec.side.name
            assert (
                Decimal(spec.amount) > 0
                and spec.triple_barrier_config.take_profit == cfg.take_profit
            )
            rules_here = rules[p]
            detail = {
                "pair": p,
                "side": side,
                "native_limit_price": str(spec.entry_price),
                "native_raw_quantity": str(spec.amount),
            }
            failed, accepted = await base.place(env, provider.connector, spec)
            if accepted is None:
                assert failed is not None
                per_market[p]["connector_minimum_rejected"] += 1
                detail.update(
                    disposition="native_connector_rejection", reason=failed[1]
                )
                row.append(detail)
                continue
            price, qty = accepted["price"], accepted["amount"]
            assert qty > 0 and price * qty >= rules_here.min_notional_size
            tick = rules_here.min_price_increment
            ack = second * US + ACK_US
            book = latest(books[p], ack)
            detail.update(
                {
                    "quantized_limit": str(price),
                    "quantized_quantity": str(qty),
                    "ack_us": ack,
                    "ack_book": {
                        "local_receipt_us": book[0],
                        "bid": str(book[1]),
                        "ask": str(book[2]),
                        "bid_size": str(book[3]),
                        "ask_size": str(book[4]),
                    },
                }
            )
            if crosses(book, side, price):
                per_market[p]["post_only_rejected"] += 1
                detail.update(disposition="post_only_crossed_at_ack")
                row.append(detail)
                continue
            hit = capacity(trades[p], ack, (second + 10) * US, side, price, qty)
            detail["strict_through_entry_capacity"] = hit
            if hit is None:
                per_market[p]["no_complete_strict_through_capacity_before_refresh"] += 1
                detail["disposition"] = "no_full_capacity"
                row.append(detail)
                continue
            per_market[p]["complete_strict_through_capacity_before_refresh"] += 1
            detail["disposition"] = "strict_through_capacity"
            tp_signal = ((hit["local_receipt_us"] + US - 1) // US) * US
            tp_book = latest(books[p], tp_signal)

            def get_price(_connector, _pair, price_type, tp_book=tp_book):
                return tp_book[2] if price_type.name == "BestAsk" else tp_book[1]

            holder = SimpleNamespace(
                config=spec,
                entry_price=price,
                get_price=get_price,
            )
            take_profit = qfloor(env["take_profit_price"].fget(holder), tick)
            tp_ack = tp_signal + 250_000
            out_side = "SELL" if side == "BUY" else "BUY"
            assert qty * take_profit >= rules_here.min_notional_size
            tp_ok = not crosses(latest(books[p], tp_ack), out_side, take_profit)
            maker_exit = (
                capacity(
                    trades[p], tp_ack, (second + 30) * US, out_side, take_profit, qty
                )
                if tp_ok
                else None
            )
            detail.update(
                {
                    "take_profit_candidate": str(take_profit),
                    "take_profit_ack_us": tp_ack,
                    "take_profit_post_only_admitted": tp_ok,
                    "strict_through_take_profit_capacity_before_hold": maker_exit,
                }
            )
            row.append(detail)
            admitted_makers.append(detail)
        summary[len(admitted_makers)] += 1
        parent = {
            "decision_at": utc(second),
            "decision_unix": second,
            "signal": s,
            "z_score": z,
            "orders": row,
        }
        if not first:
            first = parent
        if len(admitted_makers) == 2:
            assert not all(
                r["strict_through_take_profit_capacity_before_hold"] for r in row
            )
            paired.append(parent)
            paired_cfg.append(configs)
    assert paired
    return {
        "first_actionable_minute": first,
        "filled_legs_per_isolated_signal_minute": dict(sorted(summary.items())),
        "exact_admission_and_capacity_counts": per_market,
        "paired_capacity_windows": paired,
        "quotes_read_near_windows": {p: len(books[p][1]) for p in PAIRS},
        "trade_prints_read_near_windows": {p: len(trades[p][1]) for p in PAIRS},
        "isolated_complete_both_maker_TPs": 0,
    }, paired_cfg


def source_print_receipts(base, folder, manifest, matched):
    found = {}
    for item in matched:
        for order in item["orders"]:
            pair = order["pair"]
            hit = order["strict_through_entry_capacity"]
            symbol = pair.replace("-", "")
            filename = f"{symbol}-aggTrades-2026-11-01.zip"
            data = base.verified(folder / filename, manifest[filename]["sha256"])
            assert (folder / (filename + ".CHECKSUM")).read_text().split()[
                0
            ] == manifest[filename]["sha256"]
            with (
                ZipFile(io.BytesIO(data)) as archive,
                archive.open(archive.namelist()[0]) as raw,
            ):
                for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf8")):
                    first, last = int(row["first_trade_id"]), int(row["last_trade_id"])
                    if last < hit["trade_id"]:
                        continue
                    assert first <= hit["trade_id"] <= last
                    assert Decimal(row["price"]) == Decimal(hit["print_price"])
                    assert Decimal(row["quantity"]) >= Decimal(hit["print_size"])
                    assert (row["is_buyer_maker"].lower() == "true") == (
                        hit["aggressor"] == "sell"
                    )
                    assert (
                        abs(int(row["transact_time"]) * 1000 - hit["exchange_us"])
                        <= 100_000
                    )
                    found[f"{pair}/{hit['trade_id']}"] = row
                    break
            assert f"{pair}/{hit['trade_id']}" in found
    return found


async def evaluate(folder, base):
    env, _, published = base.runtime(folder)
    bind_lifecycle(base, env, folder)
    manifest = market_assets(base)
    candles, funding, sampled_books, counts = base.feed_data(
        folder, base.market_manifest()
    )
    rules, _ = await base.rule_data(folder)
    derived, params = minimum_parameters(base, published, sampled_books, rules)
    cfg = env["StatArbConfig"](**params)
    changed = [k for k, v in cfg.model_dump().items() if published.model_dump()[k] != v]
    assert changed == [
        "id",
        "total_amount_quote",
        "connector_pair_dominant",
        "connector_pair_hedge",
        "min_amount_quote",
    ]
    connector = env["PerpetualDerivativePyBase"](rules, [env["OrderType"].LIMIT_MAKER])
    provider = base.ReplayProvider(connector, candles, sampled_books)
    provider.dominant, provider.hedge = (
        cfg.connector_pair_dominant,
        cfg.connector_pair_hedge,
    )
    controller = env["StatArb"](cfg, market_data_provider=provider)
    evidence, configs = await isolated_windows(
        base, env, folder, provider, controller, rules, cfg, manifest
    )
    paired = evidence["paired_capacity_windows"]
    assert len(paired) == 1 and paired[0]["signal"] == -1
    first = paired[0]
    provider.now = first["decision_unix"]
    entry = {o["pair"]: Decimal(o["quantized_limit"]) for o in first["orders"]}
    sizes = {o["pair"]: Decimal(o["quantized_quantity"]) for o in first["orders"]}
    prices = {
        p: provider.get_price_by_type(CONNECTOR, p, env["PriceType"].MidPrice)
        for p in PAIRS
    }
    ledger_proof = await hold_lifecycle(env, provider, configs[0], entry, sizes, prices)
    agg_links = source_print_receipts(base, folder, manifest, paired)
    return {
        "strategy_id": 5985,
        "coverage": [
            [
                5985,
                "Pending · BTC/ETH size adaptation and HEDGE reconciliation defect",
                (
                    "A BBO-fixed 78 USDT per-leg sizing adaptation produces venue-admissible orders near the start. "
                    "Across 102 isolated actionable minutes, one supported both first maker legs. It produced no paired maker round trip before native position hold. "
                    "Exact HEDGE hold accounting preserved four reported positions after controlled balanced CLOSE receipts. "
                    "Historical portfolio closure and P&L remain unverified."
                ),
            ]
        ],
        "results": [],
        "commit": base.COMMIT,
        "r68_verifier_sha256": R68_SHA,
        "prior_evidence": "research/nonpine-round68-hummingbot-stat-arb-5985.json",
        "source_files": {
            f: {"url": base.GH + p, "sha256": h}
            for f, (p, h) in {**base.SOURCES, **MORE_SOURCE}.items()
        },
        "public_market_files": manifest,
        "documented_market_source": "https://github.com/hummingbot/hummingbot/pull/7554",
        "published_market": "Binance perpetual SOL-USDT dominant / POPCAT-USDT hedge, 10 USDT per order",
        "sizing_clock": utc(START),
        "sizing_inputs": derived,
        "prospective_shared_quote_usdt": "78",
        "sizing_capital_target_usdt": "156 (native controller target; remaining amounts are not capped per order)",
        "sizing_rule": "At the common first 300-bar closed cutoff, require timestamp-causal quote midpoints. Compute sufficient base quantity for both size and notional using the lower maker limit, round to lot increments, then round required quote up to the next whole USDT and take the maximum across both legs. Freeze the common per-order value for every subsequent attempt.",
        "source_only_settings_changes": changed,
        "config": cfg.model_dump(mode="json"),
        "actual_archive_quote_rows": counts,
        "archive_fee_and_funding_scope": "Public funding rates are preserved for context only. There are no attributed historical executions, wallet margin, or fee/funding cash flows.",
        "funding_observations": funding,
        "scope": [
            "The active scanner uses exact pinned signal and quote selection with each actionable minute initialized flat. It applies native lot/notional admission through PositionExecutor and the Binance USD-M inherited order path.",
            "A modeled 1s executor start and additional 250ms acknowledgment are predeclared. A maker candidate must remain noncrossing at acknowledgment and strictly worse-priced subsequent contra-aggressor size must cover the full amount in one observed public print. Entry capacity must precede native 10s quote refresh; TP capacity must precede native 30s position hold. Tape witnesses are isolated attempts, without a full 1s multi-order strategy simulation.",
            "The accounting fixture exercises the exact next conditional hold and market reduction paths with controlled fully filled order receipts. A supplied opposite signal selects the real reduction rule. Venue receipts are deliberately hypothetical for the market closes. The accounted residual is a software observation and does not imply the exchange position stayed open.",
            "The published defaults, original relative pair choice, pair beta versus deployed hedge, runtime native backtester defects and probe limitations remain in Round 68. Futures parameters and qualification remain explicit.",
        ],
        "quote_admission_replay": evidence,
        "official_binance_aggregate_trade_cross_checks": agg_links,
        "hedge_position_accounting_control": ledger_proof,
        "remaining": "A published or explicitly qualified BTC/ETH deployment with supported HEDGE accounting, paired execution traces and matched dated fees/funding. The isolated capacity and controlled receipt fixture supply no performance figures.",
        "versions": {"pandas": pd.__version__, "pydantic": pydantic.__version__},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT)
    primary = ROOT / "verify_statarb5985.py"
    sibling = ROOT.parent / "round68-statarb5985" / "verify_statarb5985.py"
    parser.add_argument(
        "--prior-verifier", type=Path, default=primary if primary.exists() else sibling
    )
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.inputs, base_verifier(args.prior_verifier)))
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    path = ROOT / REPORT
    if not args.build and not path.exists():
        path = ROOT.parent / REPORT
    if args.build:
        path.write_bytes(payload)
    else:
        assert path.read_bytes() == payload
    print("OK", REPORT, sha(payload))
    print(report["quote_admission_replay"]["filled_legs_per_isolated_signal_minute"])
    print(report["quote_admission_replay"]["exact_admission_and_capacity_counts"])
    print(
        "Orchestrator reports",
        len(
            report["hedge_position_accounting_control"][
                "hedge_mode_report_after_balanced_close_receipts"
            ]
        ),
        "nonzero holds after controlled balanced CLOSE receipts",
    )


if __name__ == "__main__":
    main()
