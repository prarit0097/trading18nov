"""Run unchanged FMZ Python at one-minute polls over dated inverse-futures captures."""

import ast
import builtins
import csv
import gzip
import hashlib
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pandas as pd

ROOT = Path(__file__).parent
SYMBOL = "BTC-USD-200327"
PINNED_SHA = "a8f8d44d4ddf06b83599b884fb971e7ac6936d2f13893b0529000388e0e0f6f3"
US = 1_000_000
MINUTE = 60 * US
BAR = 15 * MINUTE
FEE = Decimal("0.0005")
FACE = Decimal(100)
START_BTC = Decimal(1)
FRESH_US = 10 * US


class Record(NamedTuple):
    Time: int
    Open: float
    High: float
    Low: float
    Close: float
    Volume: int
    OpenInterest: int


class Finished(Exception):
    """Halt the authored loop at the first poll past the case window."""


def market(date, kind):
    path = ROOT / f"{date}-{kind}.csv.gz"
    with gzip.open(path, "rt", newline="", encoding="utf-8") as data:
        earlier = 0
        for row in csv.DictReader(data):
            assert row["exchange"] == "okex-futures" and row["symbol"] == SYMBOL
            local, exchange = int(row["local_timestamp"]), int(row["timestamp"])
            now = max(local, exchange)
            assert now >= earlier, (date, kind, earlier, now)
            earlier = now
            yield now, local, exchange, row


class Cursor:
    def __init__(self, date, kind):
        self.events = iter(market(date, kind))
        self.next = next(self.events, None)
        self.count = 0

    def before(self, instant):
        while self.next is not None and self.next[0] <= instant:
            row = self.next
            self.next = next(self.events, None)
            self.count += 1
            yield row


class Case:
    def __init__(self, date, open_hour=6, close_hour=23):
        self.date = date
        self.midnight = (
            int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp()) * US
        )
        self.start = self.midnight + open_hour * 60 * MINUTE
        self.end = self.midnight + close_hour * 60 * MINUTE
        self.now = self.start
        self.cursors = {
            k: Cursor(date, k)
            for k in ("trades", "quotes", "incremental_book_L2", "derivative_ticker")
        }
        self.bars = {}
        self.direction = None
        self.contract = None
        self.book = {"bid": {}, "ask": {}}
        self.snapshot_id = None
        self.latest_book_clock = None
        self.quote = None
        self.mark = None
        self.quantity = 0
        self.basis = Decimal(0)
        self.entry_fees = Decimal(0)
        self.wallet = START_BTC
        self.peak = self.minimum_eq = START_BTC
        self.marked_dd = Decimal(0)
        self.preload_bars = 0
        self.submission = []
        self.ledger = []
        self.signals = []
        self.trade_count = 0
        self.used_levels = defaultdict(int)
        self.observed_funding_fields = 0
        self.min_margin_headroom = START_BTC

    def update_ticks(self):
        mark_source = self.cursors["derivative_ticker"]
        for clk, local, exch, row in mark_source.before(self.now):
            self.observed_funding_fields += int(
                bool(row["funding_timestamp"] or row["funding_rate"])
            )
            if row["mark_price"]:
                self.mark = (clk, local, exch, Decimal(row["mark_price"]))
                self.mark_equity()
        for clk, local, exch, row in self.cursors["quotes"].before(self.now):
            self.quote = (
                clk,
                local,
                exch,
                Decimal(row["bid_price"]),
                Decimal(row["ask_price"]),
                int(Decimal(row["bid_amount"])),
                int(Decimal(row["ask_amount"])),
            )
        for clk, local, exch, row in self.cursors["incremental_book_L2"].before(
            self.now
        ):
            if row["is_snapshot"] == "true" and (local, exch) != self.snapshot_id:
                self.snapshot_id = (local, exch)
                self.book = {"bid": {}, "ask": {}}
            if self.snapshot_id is None:
                continue
            price, size = Decimal(row["price"]), int(Decimal(row["amount"]))
            assert price > 0 and size >= 0
            levels = self.book[row["side"]]
            if size:
                levels[price] = (size, clk, local, exch)
            else:
                levels.pop(price, None)
            self.latest_book_clock = clk
        for _clk, _local, exchange, row in self.cursors["trades"].before(self.now):
            if exchange < self.midnight:
                continue
            stamp = exchange // BAR * BAR
            price, size = float(row["price"]), int(Decimal(row["amount"]))
            if stamp not in self.bars:
                self.bars[stamp] = [price, price, price, price, size]
            else:
                b = self.bars[stamp]
                b[1], b[2], b[3], b[4] = (
                    max(b[1], price),
                    min(b[2], price),
                    price,
                    b[4] + size,
                )
            self.trade_count += 1

    def mark_equity(self):
        if self.quantity:
            position_value = Decimal(abs(self.quantity)) * FACE / self.mark[3]
            signed = 1 if self.quantity > 0 else -1
            equity = self.wallet + signed * (self.basis - position_value)
            self.min_margin_headroom = min(
                self.min_margin_headroom, equity - position_value
            )
        else:
            equity = self.wallet
        self.peak = max(self.peak, equity)
        self.minimum_eq = min(self.minimum_eq, equity)
        self.marked_dd = max(self.marked_dd, self.peak - equity)
        return equity

    def SetContractType(self, value):
        assert value == "quarter"
        self.contract = SYMBOL

    def GetAccount(self):
        return {"Stocks": str(self.wallet)}

    def GetRecords(self, period):
        assert period == 900 and self.contract == SYMBOL
        self.update_ticks()
        assert len(self.bars) >= 2
        return [
            Record(stamp // 1000, *bar, 0) for stamp, bar in sorted(self.bars.items())
        ]

    def GetPosition(self):
        return [] if not self.quantity else [{"Amount": abs(self.quantity)}]

    def GetTicker(self):
        clk, _, _, bid, ask, *_ = self.quote
        assert self.now - clk <= FRESH_US and 0 < bid < ask, (
            self.date,
            self.now,
            self.quote,
        )
        return SimpleNamespace(Buy=float(bid), Sell=float(ask))

    def SetDirection(self, direction):
        assert direction in ("buy", "sell", "closesell", "closebuy")
        self.direction = direction

    def Buy(self, price, amount):
        self.fill(1, price, amount)

    def Sell(self, price, amount):
        self.fill(-1, price, amount)

    def fill(self, side, submitted, amount):
        assert self.contract == SYMBOL and amount > 0 and amount == int(amount)
        assert side == (1 if self.direction in ("buy", "closesell") else -1)
        assert 0 <= self.now - self.latest_book_clock <= FRESH_US
        assert 0 <= self.now - self.mark[0] <= FRESH_US
        side_key = "ask" if side == 1 else "bid"
        assert 0 < max(self.book["bid"]) < min(self.book["ask"])
        limit = Decimal(str(submitted))
        quote_expected = self.quote[4 if side > 0 else 3] * Decimal(
            "1.01" if side > 0 else "0.99"
        )
        assert abs(limit - quote_expected) < Decimal("1e-8")
        remaining = int(amount)
        values = []
        levels = self.book[side_key]
        for level in sorted(levels, reverse=side < 0):
            if (side > 0 and level > min(limit, quote_expected)) or (
                side < 0 and level < max(limit, quote_expected)
            ):
                break
            totals, clk, local, exch = levels[level]
            key = side_key, level, clk
            already = self.used_levels[key]
            take = min(remaining, totals - already)
            if take:
                values.append(
                    {
                        "price": str(level),
                        "contracts": take,
                        "book_available": totals,
                        "previous_consumption": already,
                        "l2_clock_us": clk,
                        "l2_local_us": local,
                        "l2_exchange_us": exch,
                    }
                )
                remaining -= take
                self.used_levels[key] += take
            if not remaining:
                break
        assert not remaining, (self.date, self.now, self.direction, amount, remaining)
        total_inverted = sum(
            Decimal(r["contracts"]) * FACE / Decimal(r["price"]) for r in values
        )
        charge = total_inverted * FEE
        close = self.direction.startswith("close")
        pnl = Decimal(0)
        if close:
            assert self.quantity == -side * amount
            pnl = -side * (self.basis - total_inverted)
            self.ledger.append(
                {
                    "clock_us": self.now,
                    "contract_qty": int(amount),
                    "gross_btc": str(pnl),
                    "fees_btc": str(self.entry_fees + charge),
                    "net_btc": str(pnl - self.entry_fees - charge),
                }
            )
            self.quantity = 0
            self.basis = self.entry_fees = Decimal(0)
        else:
            assert self.quantity == 0 and amount == (10 if side > 0 else 20)
            assert total_inverted + charge < self.wallet
            self.quantity = side * amount
            self.basis, self.entry_fees = total_inverted, charge
        self.wallet += pnl - charge
        self.mark_equity()
        self.submission.append(
            {
                "clock_us": self.now,
                "side": side,
                "direction": self.direction,
                "amount": int(amount),
                "limit": str(limit),
                "quote": [str(x) for x in self.quote],
                "mark": [str(x) for x in self.mark],
                "levels": values,
                "fee_btc": str(charge),
                "position_after": int(self.quantity),
                "wallet_btc": str(self.wallet),
            }
        )

    def Sleep(self, ms):
        assert ms == 60_000
        self.now += ms * 1000
        if self.now >= self.end:
            raise Finished


def audited_source():
    raw = (ROOT / "961.md").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PINNED_SHA
    text = raw.decode("utf-8").split("``` python\n", 1)[1].split("\n```", 1)[0]
    tree = ast.parse(text)
    assert [
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    ] == ["pandas", "time"]
    assert not any(isinstance(n, ast.ImportFrom) for n in ast.walk(tree))
    return text


def run(case, source):
    def guarded_import(module, *args, **kwargs):
        assert module in ("pandas", "time")
        return builtins.__import__(module, *args, **kwargs)

    scope = {
        "__builtins__": {
            "__import__": guarded_import,
            "len": len,
            "max": max,
            "min": min,
            "range": range,
        },
        "exchange": case,
        "Log": lambda *values: None,
        "Sleep": case.Sleep,
        "_C": lambda fn: fn(),
        "PERIOD_M15": 900,
        "Factor": 3,
        "Pd": 7,
        "vol": 10,
    }
    # The source hash, parsed imports and host capabilities are checked before replay.
    exec(compile(source, "pinned-author-961.py", "exec"), scope)  # noqa: S102
    original = scope["doTicker"]

    def log_signal(records):
        timestamp = records[-1].Time * 1000
        assert timestamp + BAR <= case.now
        if not case.signals:
            case.preload_bars = len(records)
            assert case.preload_bars >= 7
        case.signals.append(
            {"clock_us": case.now, "bar_open_us": timestamp, "bar_count": len(records)}
        )
        return original(records)

    scope["doTicker"] = log_signal
    with pd.option_context("mode.copy_on_write", False):
        try:
            scope["main"]()
        except Finished:
            pass
        else:
            raise AssertionError("Original loop unexpectedly returned")
    case.update_ticks()
    assert case.observed_funding_fields == 0
    assert case.min_margin_headroom > 0
    mark_equity = case.mark_equity()
    return {
        "date": case.date,
        "start_us": case.start,
        "end_us": case.end,
        "warmup_bars": case.preload_bars,
        "entry_position_qty": 0,
        "last_position_qty": int(case.quantity),
        "signals": case.signals,
        "trade_rows_consumed": case.trade_count,
        "market_rows_consumed": {k: v.count for k, v in case.cursors.items()},
        "observed_funding_fields": case.observed_funding_fields,
        "orders": case.submission,
        "ledger": case.ledger,
        "wallet_btc": str(case.wallet),
        "final_marked_equity_btc": str(mark_equity),
        "marked_dd_btc": str(case.marked_dd),
        "minimum_1x_equity_minus_notional_btc": str(case.min_margin_headroom),
        "final_mark": [str(x) for x in case.mark],
    }


if __name__ == "__main__":
    archived = audited_source()
    for day in sys.argv[1:]:
        receipt = run(Case(day), archived)
        (ROOT / f"{day}-source-replay.json").write_bytes(
            (json.dumps(receipt, indent=2) + "\n").encode()
        )
        print(
            day,
            len(receipt["orders"]),
            len(receipt["ledger"]),
            receipt["last_position_qty"],
            flush=True,
        )
