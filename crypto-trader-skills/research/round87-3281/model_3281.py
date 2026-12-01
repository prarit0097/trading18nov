from csv import reader
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_DOWN
from pathlib import Path
from zipfile import ZipFile
import json

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
START = 1705593600000  # 2024-01-18 16:00 UTC
END = 1708185600000    # 2024-02-17 16:00 UTC
HOUR = 3_600_000
DAY = 24 * HOUR
FIRST_DAY, LAST_DAY = START // DAY, END // DAY - 1
WIDTHS = (1, 10, 15, 30)
MINUTE = HOUR // 60
NEXT_TICK = MINUTE * 4
CAPITAL = D("50000")
UNIT_QTY = D(1)
FEE = D("0.0001")


def timestamp(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp() * 1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def bar_data(pattern, step):
    rows = {}
    for path in sorted(PUBLIC.glob(pattern)):
        with ZipFile(path) as archive:
            for row in reader(archive.read(archive.namelist()[0]).decode().splitlines()):
                if row[0].isdigit():
                    key = int(row[0]) // step
                    assert key not in rows
                    rows[key] = tuple(D(x) for x in row[1:6])
    assert list(rows) == list(range(min(rows), max(rows) + 1))
    return rows


def signal_flags(daily, i, policy="developing", phase=0):
    flags = []
    for width in WIDTHS:
        start = i - (i - phase) % width
        end = start + width - 1
        if policy == "developing":
            end = i
        if policy == "confirmed" and i < end or policy == "prior_confirmed":
            start, end = start - width, end - width
        flags.append(daily[start][0] < daily[end][3])
    return flags


def keltner(daily, i):
    source = range(i - 19, i + 1)
    mean = sum(daily[j][3] for j in source) / 20
    true_ranges = [max(daily[j][1] - daily[j][2],
        abs(daily[j][1] - daily[j - 1][3]), abs(daily[j][2] - daily[j - 1][3])) for j in source]
    width = sum(true_ranges) / 20 * D("1.5")
    return mean - width, mean + width


def first_synthetic_dot(hour, tick):
    open_, high, low, close, _ = hour
    assert high > open_ > low and high > close > low
    # The normal, two-wick branch of the FMZ publisher's hourly tick recipe.
    price = open_ - (open_ - low) * D("0.75") if close > open_ else open_ + (high - open_) * D("0.75")
    return price.quantize(tick, rounding=ROUND_DOWN)


def plan_market(market, daily, hourly, broker="ordered"):
    tick = D("0.1" if market == "BTCUSDT" else "0.01")
    orders, decisions = [], []
    side = 0
    for i in range(FIRST_DAY, LAST_DAY + 1):
        flags = signal_flags(daily, i)
        lo, hi = keltner(daily, i)
        close = daily[i][3]
        direction = 1 if all(flags) else -1 if not any(flags) else 0
        time = DAY * (i + 1)
        assert START < time < END
        market_open = hourly[time // HOUR][0]
        assert market_open == daily[i + 1][0]
        old_side = side
        long_exit, short_exit = close < hi, close > lo

        def close_order(at, price):
            orders.append({"kind": "close", "time": at, "side": -side, "reference_price": price})

        def open_order():
            orders.append({"kind": "entry", "time": time, "side": direction, "reference_price": market_open})

        if direction and direction != side:
            if side:
                close_order(time, market_open)
            open_order()
            side = direction
        should_close = (side > 0 and long_exit) or (side < 0 and short_exit)
        if should_close and (broker == "ordered" or side == old_side):
            after_entry = side != old_side
            delay = NEXT_TICK if after_entry else 0
            price = first_synthetic_dot(hourly[time // HOUR], tick) if delay else market_open
            close_order(time + delay, price)
            side = 0
        decisions.append({
            "available_from_utc": iso(time), "flags": list(map(int, flags)), "prior_side": old_side,
            "next_side": side, "direction": direction, "daily_close": close,
            "kc_lower": lo, "kc_upper": hi, "long_exit": long_exit, "short_exit": short_exit,
        })
    assert side in (0, 1)
    assert all(a["time"] <= b["time"] for a, b in zip(orders, orders[1:]))
    return orders, decisions, side


def produce():
    out = {}
    for market in ("BTCUSDT", "ETHUSDT"):
        daily = bar_data(f"{market}-1d-*.zip", DAY)
        hourly = bar_data(f"{market}-1h-*.zip", HOUR)
        orders, decisions, side = plan_market(market, daily, hourly)
        deferred, _, _ = plan_market(market, daily, hourly, "deferred")
        out[market] = {"orders": orders, "decisions": decisions, "deferred_orders": deferred, "end_side": side}
    return out


if __name__ == "__main__":
    assert (iso(START), iso(END)) == ("2024-01-18T16:00:00+00:00", "2024-02-17T16:00:00+00:00")
    out = produce()
    (ROOT / "plan-3281.json").write_bytes((json.dumps(out, indent=2, default=str) + "\n").encode("utf-8"))
    print("Order counts:", [len(p["orders"]) for p in out.values()], "paired close and end inventory preserved")
