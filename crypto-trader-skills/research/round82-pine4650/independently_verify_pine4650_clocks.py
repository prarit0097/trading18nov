from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from decimal import Decimal
import io
import json
from pathlib import Path
from zipfile import ZipFile


NAME = "fmz-native-round82-4650-pine-order-clock-evidence.json"
DAY_MS = 86_400_000


def read_csv(path):
    with ZipFile(path) as packet, packet.open(packet.namelist()[0]) as stream:
        yield from csv.DictReader(io.TextIOWrapper(stream))


def cents(s):
    integer, decimal = s.split(".") if "." in s else (s, "")
    assert not decimal[2:].strip("0")
    return int(integer) * 100 + int(decimal[:2].ljust(2, "0"))


def stamped(ts):
    return datetime.fromtimestamp(ts / 1000, UTC).isoformat(timespec="milliseconds")


def calculate(folder, rec):
    pair = rec["pair"]
    open_ms = int(datetime.fromisoformat(rec["day"]).replace(tzinfo=UTC).timestamp() * 1000)
    windows = {offset: [] for offset in (-3, -2, -1)}
    for r in read_csv(folder / f"{pair}-1h-2023-02.zip"):
        relative_day = (int(r["open_time"]) - open_ms) // DAY_MS
        if relative_day in windows:
            windows[relative_day].append([cents(r[k]) for k in ["open", "high", "low", "close"]])
    days = []
    for group in windows.values():
        assert len(group) == 24
        days.append([group[0][0], max(r[1] for r in group), min(r[2] for r in group), group[-1][3]])
    assert days == [[cents(v) for v in row] for row in rec["prior_three_utc_daily_ohlc"]]

    fixed_integer = 95 * sum(map(sum, days))
    two_close = sum(map(sum, days[-2:]))
    fixed, rolling, nearest = None, None, None
    previous, count = None, 0
    for r in read_csv(folder / f"{pair}-aggTrades-{rec['day']}.zip"):
        count += 1
        p, t, agg = cents(r["price"]), int(r["transact_time"]), int(r["agg_trade_id"])
        sale = r["is_buyer_maker"].lower() == "true"
        if sale and p * 1200 < fixed_integer and fixed is None:
            fixed = (agg, t)
        if previous is None:
            day_open, high, low = p, p, p
        else:
            if sale:
                diff = p * 1200 - 95 * (two_close + day_open + high + low + previous[2])
                if nearest is None or diff < nearest[0]:
                    nearest = (diff, agg, t)
                if diff < 0 and rolling is None:
                    rolling = (agg, t, previous)
            high, low = max(high, p), min(low, p)
        previous = agg, t, p

    assert count == rec["raw_trade_count"]
    f = rec["first_seller_aggressor_print_below_fixed_threshold"]
    assert (f["aggregate_trade_id"], f["utc"]) == (fixed[0], stamped(fixed[1]))
    assert abs(Decimal(rec["fixed_closed_day_threshold"]) * 120_000 - fixed_integer) < Decimal("1e-15")
    rp = rec["first_seller_aggressor_print_below_rolling_intraday_threshold"]
    if rolling is None:
        assert rp is None
    else:
        assert (rp["aggregate_trade_id"], rp["utc"]) == (rolling[0], stamped(rolling[1]))
        assert (rp["previous_aggregate_trade_id"], rp["previous_aggregate_time_utc"]) == (
            rolling[2][0], stamped(rolling[2][1]),
        )
    closest = rec["minimum_seller_aggressor_price_minus_rolling_threshold"]
    assert abs(120_000 * Decimal(closest["gap"]) - nearest[0]) < Decimal("1e-15")
    assert (closest["trade"]["aggregate_trade_id"], closest["trade"]["utc"]) == (nearest[1], stamped(nearest[2]))
    return count


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    a = p.parse_args()
    report = json.loads((a.folder / NAME).read_text("utf8"))
    assert report["strategy_id"] == 4650 and report["results"] == []
    total = sum(calculate(a.folder, row) for row in report["market_clock_observations"])
    assert total == 2_516_933
    print("Independent integer-cent calculation reconciled all four BTC/ETH clock observations and both nearest thresholds.")
