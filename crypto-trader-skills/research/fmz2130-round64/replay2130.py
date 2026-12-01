"""Replay original FMZ #2130 against the independently pinned #2131 BTC spot capture."""

import argparse
import builtins
import gzip
import json
import math
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from heapq import merge
from pathlib import Path
from types import SimpleNamespace

import numpy as np

COIN = 100_000_000
Q = 100 * COIN * 1000
CASH = 25000 * Q
NAMES = ("Binance", "Huobi")
PARAMS = {"LoopInterval": 200, "waitinterval": 200, "r": 0.95, "p": 1, "q": 0.2}
FULL = 1
PENDING = 0
CANCELED = 2
MIN_NOTIONAL = 10 * Q
MARKETS = {
    "BTCUSDT": (90_000_000, 1000, (0, 2)),
    "ETHUSDT": (12 * COIN, 10_000, (1, 2)),
}
STATUS_DOC = "https://www.fmz.com/bbs-topic/672"


class EndOfReplay(Exception):
    """The selected observed time window ended."""


class UnknownDepth(Exception):
    """The model exhausted every visible priced level."""


class NoClockProgress(Exception):
    """Several literal status polls repeated without a time advance."""


@dataclass
class Order:
    id: int
    group: int
    side: int
    price: int
    quantity: int
    remaining: int
    submit: int
    status: int = PENDING
    fills: list = field(default_factory=list)


@dataclass
class Market:
    stock: int
    cash: int = CASH
    fees: int = 0
    depth: list | None = None
    quote: list | None = None
    available_depth: tuple | None = None
    used: Counter = field(default_factory=Counter)
    working: dict = field(default_factory=dict)


def source_body(path, html):
    raw = path.read_bytes()
    body = raw.decode().split("``` python\n", 1)[1].split("\n```", 1)[0]
    encoded, _ = json.JSONDecoder().raw_decode(
        html.read_text(encoding="utf8").split(".streamController.enqueue(", 1)[1]
    )
    parts = json.loads(encoded)
    assert body in parts
    arg_list = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["LoopInterval",')
    )
    assert {x[0]: x[3] for x in arg_list} == PARAMS
    return body


def truncate(value, digits=4):
    return math.trunc(value * 10**digits + math.copysign(1e-8, value)) / 10**digits


def channel_events(venue, kind, rows):
    for row in rows:
        yield row[0], venue, kind, row


def feed(venue, data):
    sources = ("depth", "quotes", "trades")
    return merge(
        *(channel_events(venue, kind, data[name]) for kind, name in enumerate(sources)),
        key=lambda x: x[:3],
    )


class Replay:
    def __init__(self, data, delay, market):
        self.stock, self.amount_step, self.fee_rates = MARKETS[market]
        self.market = [Market(self.stock), Market(self.stock)]
        self.data = data
        self.at = data["begin"]
        self.events = iter(
            merge(feed(0, data["venues"][0]), feed(1, data["venues"][1]))
        )
        self.next = next(self.events, None)
        self.delay = delay * 1000
        self.ops = Counter()
        self.marked_peak = [0, 0]
        self.marked_dd = [0, 0]
        self.group = 0
        self.placement = {}
        self.order_log = []
        self.outstanding = []
        self.termination = None
        self.last_poll = None
        self.consecutive_polls = 0
        self.advance(self.at)

    def cash_and_stock(self, venue):
        m = self.market[venue]
        quote_frozen = sum(
            o.remaining * o.price * (1000 + self.fee_rates[venue])
            for o in m.working.values()
            if o.side == 1
        )
        base_frozen = sum(o.remaining for o in m.working.values() if o.side == -1)
        assert m.cash >= quote_frozen and m.stock >= base_frozen
        return m.cash - quote_frozen, m.stock - base_frozen

    def mark(self):
        if not all(m.quote for m in self.market):
            return [0, 0]
        net = sum(
            m.cash - CASH + (m.stock - self.stock) * (m.quote[3] + m.quote[5]) * 500
            for m in self.market
        )
        gross = net + sum(m.fees for m in self.market)
        for i, value in enumerate((gross, net)):
            self.marked_peak[i] = max(self.marked_peak[i], value)
            self.marked_dd[i] = max(self.marked_dd[i], self.marked_peak[i] - value)
        return [gross, net]

    def fill(self, venue, order, quantity, price, kind, witness):
        m = self.market[venue]
        assert 0 < quantity <= order.remaining
        assert order.side * (price - order.price) <= 0
        quote = quantity * price * 1000
        fee = quantity * price * self.fee_rates[venue]
        m.cash -= order.side * quote + fee
        m.stock += order.side * quantity
        m.fees += fee
        order.remaining -= quantity
        if order.remaining == 0:
            order.status = FULL
            del m.working[order.id]
        order.fills.append([self.at, quantity, price, fee, kind, witness])
        self.cash_and_stock(venue)
        self.mark()

    def signed(self, venue, row):
        remaining = row[6]
        eligible = [
            o
            for o in self.market[venue].working.values()
            if row[1] > o.submit
            and (
                (o.side == 1 and row[4] == 0 and row[5] < o.price)
                or (o.side == -1 and row[4] == 1 and row[5] > o.price)
            )
        ]
        for order in sorted(eligible, key=lambda o: (-o.side * o.price, o.id)):
            qty = min(remaining, order.remaining)
            self.fill(venue, order, qty, order.price, "through_print", row)
            remaining -= qty
            if remaining == 0:
                break

    def advance(self, target):
        end = min(target, self.data["end"] - 1)
        while self.next is not None and self.next[0] <= end:
            self.at, venue, kind, row = self.next
            m = self.market[venue]
            if kind == 0:
                m.depth = row
            elif kind == 1:
                m.quote = row
                self.mark()
            elif m.working:
                self.signed(venue, row)
            self.next = next(self.events, None)
        self.at = end
        if target >= self.data["end"]:
            raise EndOfReplay

    def receive(self, name):
        self.ops[name] += 1
        self.advance(self.at + self.delay)

    def new_order(self, venue, side, price, quantity):
        self.receive("Buy" if side == 1 else "Sell")
        tick = round(price * 100)
        qty = math.floor(quantity * COIN / self.amount_step + 1e-8) * self.amount_step
        assert abs(tick / 100 - price) < 1e-8
        m = self.market[venue]
        quote, stock = self.cash_and_stock(venue)
        if qty * tick * 1000 < MIN_NOTIONAL:
            reason = "min_notional"
        elif side == 1 and qty * tick * (1000 + self.fee_rates[venue]) > quote:
            reason = "insufficient_cash"
        elif side == -1 and qty > stock:
            reason = "insufficient_stock"
        else:
            reason = None
        record = {
            "id": len(self.order_log) + 1,
            "group": self.group,
            "venue": venue,
            "side": side,
            "limit_cents": tick,
            "quantity_atoms": qty,
            "input_qty": quantity,
            "at_us": self.at,
            "rejection": reason,
        }
        self.order_log.append(record)
        if reason:
            return None
        order = Order(record["id"], self.group, side, tick, qty, qty, self.at)
        self.placement[order.id] = order
        m.working[order.id] = order
        candidate = m.depth if m.depth[0] >= m.quote[0] else m.quote
        witness = tuple(candidate[:3])
        if m.available_depth != witness:
            m.available_depth = witness
            m.used.clear()
        scanned_all = True
        for i in range(3 if side == 1 else 5, len(candidate), 4):
            p, size = candidate[i : i + 2]
            if side * (p - tick) > 0:
                scanned_all = False
                break
            size_left = size - m.used[(side, p)]
            qty_at_price = min(order.remaining, size_left)
            if qty_at_price:
                assert self.at - witness[1] <= 2_000_000
                self.fill(
                    venue,
                    order,
                    qty_at_price,
                    p,
                    "visible_book",
                    [*witness, i, m.used[(side, p)]],
                )
                m.used[(side, p)] += qty_at_price
            if not order.remaining:
                break
        if scanned_all and order.remaining:
            raise UnknownDepth(f"Order {order.id} needs unobserved depth")
        return order.id

    def account(self, venue):
        self.receive("GetAccount")
        cash, stock = self.cash_and_stock(venue)
        return SimpleNamespace(Balance=cash / Q, Stocks=stock / COIN)

    def depth(self, venue):
        self.receive("GetDepth")
        row = self.market[venue].depth
        assert row and 0 <= self.at - row[0] <= 2_000_000
        asks = [
            SimpleNamespace(Price=row[i] / 100, Amount=row[i + 1] / COIN)
            for i in range(3, len(row), 4)
        ]
        bids = [
            SimpleNamespace(Price=row[i] / 100, Amount=row[i + 1] / COIN)
            for i in range(5, len(row), 4)
        ]
        return SimpleNamespace(Asks=asks, Bids=bids)

    def get_order(self, identity):
        self.receive("GetOrder")
        key = (self.at, self.ops["Sleep"])
        if self.last_poll == key:
            self.consecutive_polls += 1
        else:
            self.consecutive_polls = 0
        self.last_poll = key
        if self.consecutive_polls > 50:
            raise NoClockProgress
        if identity is None:
            return None
        order = self.placement[identity]
        return SimpleNamespace(
            Status=order.status, Price=order.price / 100, Amount=order.quantity / COIN
        )

    def cancel(self, venue, identity):
        self.receive("CancelOrder")
        order = self.placement[identity]
        if order.status == PENDING:
            del self.market[venue].working[identity]
            order.status = CANCELED
            self.ops["cancel_pending"] += 1
            return True
        self.ops["cancel_already_terminal"] += 1
        return False

    def sleep(self, millis):
        self.ops["Sleep"] += 1
        self.advance(self.at + millis * 1000)

    def log(self, *args):
        if args[0] in ("buy from B sell at A", "buy from A sell at B"):
            self.group += 1
        if args[0] in ("deal transactioned", "deal cancelled"):
            self.ops[args[0]] += 1
        if args[0] in (
            "ready to sell",
            "buyTrue started",
            "insufficient money, sell some",
        ):
            self.ops[args[0]] += 1

    def hosts(self, venue):
        m = NAMES[venue]
        return SimpleNamespace(
            GetName=lambda: m,
            GetLabel=lambda: m,
            IO=lambda mode: mode == "websocket",
            GetAccount=lambda: self.account(venue),
            GetDepth=lambda: self.depth(venue),
            GetOrder=self.get_order,
            CancelOrder=lambda key: self.cancel(venue, key),
            Buy=lambda p, q: self.new_order(venue, 1, p, q),
            Sell=lambda p, q: self.new_order(venue, -1, p, q),
        )

    def run(self, body):
        fake_modules = {
            "time": SimpleNamespace(),
            "sys": SimpleNamespace(version="3.13 offline"),
            "numpy": np,
        }

        def import_module(name, *_args, **_kwargs):
            return fake_modules[name]

        safe = {
            k: getattr(builtins, k) for k in ("min", "__build_class__", "len", "range")
        }

        def status(*_args):
            return None

        def logged_profit(amount):
            self.ops["LogProfit"] += 1
            self.order_log.append({"published_LogProfit": amount, "at_us": self.at})

        g = {
            "__builtins__": dict(safe, __import__=import_module),
            "__name__": "public_replay",
            "LogReset": status,
            "LogProfitReset": status,
            "Log": self.log,
            "LogProfit": logged_profit,
            "LogStatus": status,
            "_D": lambda: self.at,
            "_N": truncate,
            "_C": lambda task: task(),
            "Sleep": self.sleep,
            "exchanges": [self.hosts(0), self.hosts(1)],
            **PARAMS,
        }
        exec(compile(body, "original-fmz-53512", "exec"), g)  # noqa: S102 - hash-pinned source with limited host
        try:
            g["main"]()
        except (EndOfReplay, AttributeError, UnknownDepth, NoClockProgress) as error:
            self.termination = {
                "reason": type(error).__name__,
                "detail": str(error),
                "at_us": self.at,
            }
        assert self.termination is not None

    def result(self):
        events = []
        for log in self.order_log:
            if "published_LogProfit" in log:
                events.append(log)
                continue
            o = self.placement.get(log["id"])
            events.append(
                dict(log, fills=o.fills if o else [], status=o.status if o else None)
            )
        return {
            "terminal": self.termination,
            "events": events,
            "operations": dict(self.ops),
            "marked_gross_and_net_scaled": self.mark(),
            "marked_dd_scaled": self.marked_dd,
            "end_balances": [
                {"cash_scaled": m.cash, "stock_atoms": m.stock, "fees_scaled": m.fees}
                for m in self.market
            ],
        }


def main():
    p = argparse.ArgumentParser()
    for arg in ("source", "publisher", "tape", "output"):
        p.add_argument(arg, type=Path)
    p.add_argument("document_digest")
    p.add_argument("market", choices=MARKETS)
    opts = p.parse_args()
    raw = opts.tape.read_bytes()
    tape = json.loads(gzip.decompress(raw))
    assert opts.document_digest == sha256(opts.source.read_bytes()).hexdigest()
    body = source_body(opts.source, opts.publisher)
    results = {}
    for delay in (50, 25, 100):
        replay = Replay(tape, delay, opts.market)
        replay.run(body)
        results[str(delay)] = replay.result()
        print(
            delay,
            replay.termination,
            replay.ops,
            len(replay.order_log),
            replay.mark(),
            flush=True,
        )
    out = {
        "source": {
            "md_sha256": opts.document_digest,
            "code_sha256": sha256(body.encode()).hexdigest(),
            "page_sha256": sha256(opts.publisher.read_bytes()).hexdigest(),
            "parameters": PARAMS,
        },
        "tape_sha256": sha256(raw).hexdigest(),
        "tape_provenance": tape["provenance"],
        "poll_range_us": [tape["begin"], tape["end"]],
        "market": opts.market,
        "quote_scale": Q,
        "wallet": {
            "cash_per_venue": CASH,
            "stock_each": replay.stock,
            "amount_step_atoms": replay.amount_step,
            "fees_per_mille": replay.fee_rates,
            "min_order_notional_scaled": MIN_NOTIONAL,
        },
        "results": results,
    }
    opts.output.write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
