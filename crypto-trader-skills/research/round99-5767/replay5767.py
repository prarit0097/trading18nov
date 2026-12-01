"""Run the pinned KuMEX order loop against predeclared exact-side quote witnesses."""

import argparse
from bisect import bisect_left
import builtins
import csv
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

from screen5767 import read_trades, PIN, DAY_MS, POLL_MS

MARKET_A = "XBTUSDM"
FEE = D("0.0006")


class Stopped(Exception):
    pass


def quote_events(folder, day, market):
    name = f"{day}-{market}-quotes.csv.gz"
    path = folder / name
    if not path.is_file():
        return None
    with path.open("rb") as raw:
        digest = hashlib.file_digest(raw, "sha256").hexdigest()
    year, month, date = day.split("-")
    source = f"https://datasets.tardis.dev/v1/kucoin-futures/quotes/{year}/{month}/{date}/{market}.csv.gz"
    return path, {"url": source, "sha256": digest}


class QuoteCursor:
    def __init__(self, path, market):
        self.stream = gzip.open(path, "rt", encoding="ascii", newline="")
        self.market = market
        self.rows = iter(csv.DictReader(self.stream))
        self.previous = None
        self.next_row = None
        self.checkpoint = -1
        self.advance()

    def advance(self):
        row = next(self.rows, None)
        self.next_row = row
        if row is None:
            return
        assert row["exchange"] == "kucoin-futures" and row["symbol"] == self.market
        timestamp, received = int(row["timestamp"]), int(row["local_timestamp"])
        assert timestamp <= received and received >= self.checkpoint
        self.checkpoint = received

    def observed(self, arrival):
        while self.next_row is not None and int(self.next_row["local_timestamp"]) < arrival:
            self.previous = self.next_row
            self.advance()
        return self.previous


class Model:
    def __init__(self, day, quarter, start, tapes, books, threshold, latency):
        self.day, self.quarter, self.now = day, quarter, start
        self.end = ((start // DAY_MS) + 1) * DAY_MS
        self.positions = {MARKET_A: 0, quarter: 0}
        self.tape = {s: (tuple(t[0] for t in rows), rows) for s, rows in tapes.items()}
        self.books = books
        self.threshold, self.latency = threshold, latency
        self.checked, self.orders, self.fills, self.polls = {}, [], [], 0
        self.count_on_poll = 0

    def get_ticker(self, symbol):
        times, rows = self.tape[symbol]
        ix = bisect_left(times, self.now) - 1
        assert ix >= 0
        tick, price, _, _ = rows[ix]
        assert tick < self.now
        self.checked[symbol] = [tick, str(price)]
        return {"price": str(price)}

    def get_position_details(self, symbol):
        return {"currentQty": self.positions[symbol], "realLeverage": 1}

    def create_limit_order(self, symbol, side, leverage, size, price):
        limit = D(str(price)).quantize(D("0.0000000001")).normalize()
        assert leverage == 1 and side in ("buy", "sell")
        tick, last = self.checked[symbol]
        last = D(last)
        assert limit in (last - 1, last + 1)
        arrival = self.now * 1000 + self.latency + self.count_on_poll * 25_000
        self.count_on_poll += 1
        row = self.books[symbol].observed(arrival)
        order = {"symbol": symbol, "side": side, "size": size, "limit": str(limit),
                 "poll_ms": self.now, "ticker_print_ms": tick, "ticker_price": str(last),
                 "arrival_us": arrival, "quote": row}
        self.orders.append(order)
        if size != 1:
            raise Stopped("native_quantity_rejected")
        if row is None:
            raise Stopped("no_causal_order_book")
        recv = int(row["local_timestamp"])
        assert recv < arrival
        if arrival - recv > 5_000_000:
            raise Stopped("stale_order_book")
        side_field = "ask" if side == "buy" else "bid"
        execution, capacity = D(row[side_field + "_price"]), D(row[side_field + "_amount"])
        assert D(row["ask_price"]) > D(row["bid_price"]) > 0
        marketable = limit >= execution if side == "buy" else limit <= execution
        if not marketable or capacity < size:
            raise Stopped("unverified_resting_or_partial_limit")
        self.positions[symbol] += 1 if side == "buy" else -1
        self.fills.append(order | {"fill_price": str(execution), "displayed_lots": str(capacity),
                                   "fee_btc": str(FEE / execution)})
        if len(self.fills) == 4:
            assert list(self.positions.values()) == [0, 0]
            raise Stopped("one_full_pair_closed")
        return {"orderId": f"replay-{len(self.fills)}"}

    def sleep(self, seconds):
        assert seconds == 60
        self.now += seconds * 1000
        self.polls += 1
        self.count_on_poll = 0
        if self.now >= self.end:
            raise Stopped("end_of_day")

    def run(self, code):
        cfg = {"symbol_a": MARKET_A, "symbol_b": self.quarter, "size": 1, "leverage": 1,
               "spread_mean": 35, "num_param": float(self.threshold), "is_sandbox": False,
               "api_key": "", "api_secret": "", "api_passphrase": ""}
        impl = {"json": json, "time": SimpleNamespace(sleep=self.sleep),
                "kumex.client": SimpleNamespace(Trade=lambda *a, **k: self, Market=lambda *a, **k: self)}
        local = {**vars(builtins), "__import__": lambda name, *a, **k: impl[name],
                 "print": lambda *a, **k: None, "open": lambda *a, **k: io.StringIO(json.dumps(cfg))}
        try:
            exec(code, {"__name__": "__main__", "__builtins__": local})
        except Stopped as exc:
            return {"threshold_usd": str(self.threshold), "order_initial_delay_us": self.latency,
                    "polls_before_stop": self.polls, "stop": str(exc), "positions_lots": self.positions,
                    "orders": self.orders, "modeled_fills": self.fills}
        raise AssertionError("Source loop unexpectedly ended without reaching a replay boundary")


def main(args):
    raw = (args.prior / "5767.md").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PIN
    src = raw.decode().replace("\r\n", "\n").split("``` python\n", 1)[1].split("\n```", 1)[0]
    code = compile(src, "FMZ-207009-source", "exec")
    report = args.data / "trade-clock-screen.json"
    screen = json.loads(report.read_bytes())
    out = []
    for case in screen["cases"]:
        if not any(case[k]["closing"] is not None for k in ("main", "zero_threshold")):
            continue
        day, b = case["date"], case["quarter"]
        legs = (MARKET_A, b)
        paths = {s: quote_events(args.data, day, s) for s in legs}
        if None in paths.values():
            raise AssertionError(f"Missing quote archive for {day}")
        tapes = dict(zip(legs, (read_trades(args.data, s, day)[0] for s in ("BTCUSDM", b)), strict=True))
        begin = case["main"]["first_poll"]
        assert begin % POLL_MS == 0
        receipt = {"date": day, "quarter": b, "quote_receipts": {s: paths[s][1] for s in legs}, "runs": []}
        for threshold, latency in [(D("14.999"), 100_000), (D(0), 100_000), (D("14.999"), 0), (D("14.999"), 250_000)]:
            cursors = {s: QuoteCursor(paths[s][0], s) for s in legs}
            model = Model(day, b, begin, tapes, cursors, threshold, latency)
            try:
                run = model.run(code)
            finally:
                for cursor in cursors.values():
                    cursor.stream.close()
            receipt["runs"].append(run)
            print(day, threshold, latency, run["stop"], len(run["modeled_fills"]), flush=True)
        out.append(receipt)
    args.output.write_text(json.dumps({"source_sha256": PIN, "trade_screen_sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
                                       "cases": out}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--prior", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    main(cli.parse_args())
