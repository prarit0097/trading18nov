"""Replay the unchanged pinned Hedge decisions on preregistered BTC books."""

import argparse
import asyncio
import csv
import gzip
import hashlib
import json
import logging
import sys
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

TAPE = Path(__file__).resolve().parent
DATES = ("2026-06-01", "2026-07-01", "2026-08-01")
VENUES = {"binance": "BTCUSDT", "kucoin": "BTC-USDT", "binance-futures": "BTCUSDT"}
PAIR = "BTC-USDT"
US = 1_000_000
FEE = D(".0005")
COLLATERAL = D(100000)
SEED = D(-1)
LEVERAGE = D(25)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_data(room, date, clocks):
    snapshots, inputs = {}, {}
    for venue, symbol in VENUES.items():
        path = room / f"{date}-{venue}.csv.gz"
        inputs[venue] = {
            "name": path.name,
            "url": f"https://datasets.tardis.dev/v1/{venue}/quotes/{date.replace('-', '/')}/{symbol}.csv.gz",
            "sha256": sha(path),
        }
        snapshot = {}
        snapshots[venue] = snapshot
        targets = iter(clocks)
        wanted = next(targets, None)
        previous = None
        with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
            reader = csv.reader(stream)
            assert next(reader) == ["exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]
            for row in reader:
                assert row[:2] == [venue, symbol]
                receipt = int(row[3])
                assert previous is None or int(previous[3]) <= receipt
                while wanted is not None and wanted < receipt:
                    snapshot[wanted] = parse_quote(previous)
                    wanted = next(targets, None)
                if wanted is None:
                    break
                previous = row
            while wanted is not None:
                snapshot[wanted] = parse_quote(previous)
                wanted = next(targets, None)
    return snapshots, inputs


def parse_quote(row):
    if row is None:
        return None
    exchange, local, ask_size, ask, bid, bid_size = row[2:]
    assert int(exchange) <= int(local)
    assert D(0) < D(bid) <= D(ask) and min(D(ask_size), D(bid_size)) > 0
    return int(exchange), int(local), D(bid), D(ask), D(bid_size), D(ask_size)


def fresh(quote, at):
    return quote is not None and 0 <= at - quote[1] <= 5 * US


def frozen_config(case):
    return case.config_map.model_dump() | {
        "connector_0": {"connector": "kucoin", "markets": [PAIR], "offsets": [0]},
        "connector_1": {"connector": "binance", "markets": [PAIR], "offsets": [0]},
    }


def make_strategy(native, env, start, tick, step):
    case = native.test_fixture(env)
    native.test_fixture(env).test_offsets()
    app = native.App(env["HedgeConfigMap"](**frozen_config(case)))
    asyncio.run(env["start"](app))
    assert app.initializations == [
        ("binance_perpetual", [PAIR]), ("kucoin", [PAIR]), ("binance", [PAIR])
    ]
    for venue, market in app.markets.items():
        origin = case.markets[venue]
        market.balances = origin.balances.copy()
        market._account_positions = origin.account_positions.copy()
    assert app.markets["kucoin"].get_balance("BTC") == D(1)
    assert app.markets["binance"].get_balance("BTC") == D(".5")
    perp = app.markets["binance_perpetual"]
    position = perp.account_positions[PAIR]
    assert position.amount == SEED and position.entry_price == D(95)
    assert perp.get_balance("USDT") == COLLATERAL
    perp.tick, perp.step = tick, step
    strategy = app.strategy
    assert strategy._value_mode and strategy._hedge_ratio == D(1)
    assert all(strategy.is_derivative(pair) for pair in strategy._hedge_market_pairs)
    assert all(not strategy.is_derivative(pair) for pair in strategy._market_pairs)
    strategy.start(None, start)
    assert perp.mode_calls == ["ONEWAY"] and perp.leverage_calls == [[PAIR, 25]]
    return app.markets, strategy


def replay(native, env, folder, date, rules):
    day = int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp())
    grid = [t * US for t in range(day + 60, day + 86400, 60)]
    clocks = [t + lag for t in grid for lag in (0, 100_000)]
    snapshots, archive = make_data(folder, date, clocks)
    filename = folder / f"{date}-funding.json"
    all_funding = json.loads(filename.read_bytes())
    funding = [row for row in all_funding if day <= row["fundingTime"] // 1000 < day + 86400]
    assert [(row["symbol"], row["fundingTime"] // 1000) for row in funding] == [
        ("BTCUSDT", day + offset) for offset in (0, 28800, 57600)
    ]
    funding_url = (
        f"https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT"
        f"&startTime={day*1000}&endTime={(day+86400)*1000}&limit=10"
    )
    tick, step, minimum = (D(rules[key]) for key in ("price_tick", "lot_step", "min_notional"))
    markets, strategy = make_strategy(native, env, day, tick, step)
    perp = markets["binance_perpetual"]
    signed, avg, equity = SEED, D(95), COLLATERAL
    anchor = None
    settle_i = 0
    cash = gross = fees = accrued = cycle_peak = cycle_drawdown = D(0)
    equity_min = COLLATERAL
    cycles, fills, funding_log = [], [], []
    cycle_fills = []
    usable = 0
    censored = None

    def settle(ts):
        nonlocal settle_i, equity, cash, accrued
        while settle_i < len(funding) and funding[settle_i]["fundingTime"] * 1000 <= ts:
            row = funding[settle_i]
            settle_i += 1
            mark, rate = D(row["markPrice"]), D(row["fundingRate"])
            whole = -signed * mark * rate
            increment = D(0) if anchor is None else -(signed - anchor) * mark * rate
            equity += whole
            accrued += increment
            cash += increment
            funding_log.append({
                "time_ms": row["fundingTime"], "mark": mark, "rate": rate,
                "position": signed, "full_cash_usdt": whole, "overlay_cash_usdt": increment,
            })

    def mark_overlay(quote):
        nonlocal cycle_peak, cycle_drawdown
        delta = D(0) if anchor is None else signed - anchor
        liquidation_mark = quote[2] if delta > 0 else quote[3]
        mtm = cash + delta * liquidation_mark
        cycle_peak = max(cycle_peak, mtm)
        cycle_drawdown = max(cycle_drawdown, cycle_peak - mtm)

    for t in grid:
        settle(t)
        bbo = {venue: quotes[t] for venue, quotes in snapshots.items()}
        if not all(fresh(q, t) for q in bbo.values()):
            continue
        usable += 1
        for venue, q in bbo.items():
            market = markets["binance_perpetual" if venue == "binance-futures" else venue]
            market.mid = (q[2] + q[3]) / 2
        quote = bbo["binance-futures"]
        mark_overlay(quote)
        free = equity + signed * (quote[3] - avg) - abs(signed) * quote[3] / LEVERAGE
        equity_min = min(equity_min, free)
        assert free > 0, (date, t, free)
        strategy.current_timestamp = t // US
        strategy.intent.clear()
        strategy.tick(t // US)
        if not strategy.intent:
            continue
        [(buy, pair, size, order)] = strategy.intent
        assert pair.market is perp and pair.trading_pair == PAIR
        assert order["order_type"].name == "LIMIT" and order["position_action"].name == "OPEN"
        assert size > 0 and size == perp.quantize_order_amount(PAIR, size)
        limit = order["price"]
        assert limit == perp.quantize_order_price(PAIR, limit), (limit, type(limit), tick, perp.quantize_order_price(PAIR, limit), strategy._value_mode)
        if size * limit < minimum:
            continue
        arrival = t + 100_000
        quote = snapshots["binance-futures"][arrival]
        if not fresh(quote, arrival):
            censored = {"decision_us": t, "reason": "stale arrival BBO"}
            break
        exchange, received, bid, ask, bid_size, ask_size = quote
        price, capacity = (ask, ask_size) if buy else (bid, bid_size)
        principal = size * price
        fee = principal * FEE
        if (price > limit if buy else price < limit) or size > capacity:
            censored = {
                "decision_us": t, "reason": "full arrival liquidity unverified",
                "limit": limit, "quote_price": price, "capacity": capacity, "size": size,
            }
            break
        if any(abs(int(row["fundingTime"]) * 1000 - arrival) <= 15 * US for row in funding):
            censored = {"decision_us": t, "reason": "position-change order near funding settlement"}
            break
        settle(arrival)
        position_after = signed + size if buy else signed - size
        assert position_after < 0
        if buy:
            equity += (avg - price) * size
        else:
            assert free >= principal / LEVERAGE + fee
            avg = (abs(signed) * avg + principal) / abs(position_after)
        equity -= fee
        fill = {
            "decision_us": t, "arrival_us": arrival, "quote_receipt_us": received,
            "quote_origin_us": exchange, "side": "BUY" if buy else "SELL",
            "quantity": size, "limit": limit, "price": price, "visible_capacity": capacity,
            "fee_usdt": fee, "pre_position": signed, "post_position": position_after,
            "decision_mids": {venue: (q[2] + q[3]) / 2 for venue, q in bbo.items()},
        }
        fills.append(fill)
        signed = position_after
        perp._account_positions[PAIR] = env["Position"](
            PAIR, env["PositionSide"].BOTH, D(0), avg, signed, LEVERAGE
        )
        if anchor is None:
            anchor = signed
            continue
        delta_cash = -principal if buy else principal
        gross += delta_cash
        fees += fee
        cash += delta_cash - fee
        cycle_fills.append(len(fills) - 1)
        mark_overlay(quote)
        if signed == anchor:
            assert len(cycle_fills) >= 2 and cash == gross - fees + accrued
            cycles.append({
                "fills": cycle_fills, "opened_us": fills[cycle_fills[0]]["arrival_us"],
                "closed_us": arrival, "gross_usdt": gross, "fee_usdt": fees,
                "funding_usdt": accrued, "net_usdt": cash, "max_bbo_drawdown_usdt": cycle_drawdown,
            })
            gross = fees = accrued = cash = cycle_peak = cycle_drawdown = D(0)
            cycle_fills = []
    return {
        "date": date, "inputs": archive,
        "funding_input": {"filename": filename.name, "url": funding_url, "sha256": sha(filename)},
        "eligible_tick_count": len(grid), "usable_tick_count": usable, "censored": censored,
        "minimum_margin_excess_usdt": equity_min, "initialization_anchor": anchor,
        "terminal_position": signed, "terminal_open_adjustment_fill_indexes": cycle_fills,
        "modeled_fills": fills, "funding": funding_log, "closed_adjustments": cycles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round66", required=True, type=Path)
    parser.add_argument("--data", default=TAPE, type=Path)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    sys.path.insert(0, str(args.round66))
    import verify_hedge5994 as native

    env, _, _ = native.runtime(args.round66)
    rules = native.venue_rules(args.round66)
    days = []
    for date in DATES:
        record = replay(native, env, args.data, date, rules)
        days.append(record)
        print(date, len(record["modeled_fills"]), len(record["closed_adjustments"]), record["censored"], flush=True)
    output = {"rules_witness": rules, "pinned_commit": native.COMMIT, "replays": days}
    (args.data / "source-replay.json").write_text(
        json.dumps(output, indent=2, default=str) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()

