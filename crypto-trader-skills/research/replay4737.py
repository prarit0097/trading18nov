"""Replay the unchanged FMZ snow-grid on archived Huobi BTC/ETH quote days."""

import argparse
import csv
import gzip
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import file_digest, sha256
from pathlib import Path
from types import ModuleType, SimpleNamespace

STEP_US = 10_000_000
STALE_US = 60_000_000
DAYS = ("2021-03-01", "2021-06-01")
SYMBOLS = ("BTCUSDT", "ETHUSDT")
PARAMS = {
    "base_price": 3,
    "sale_buy_diff": 0.03,
    "two_distance": 0.01,
    "trade_amount": 2,
    "sale_price_max": 5,
    "buy_price_min": 1,
}


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source(document, publisher):
    body = (
        document.read_text(encoding="utf8")
        .split("``` python\n", 1)[1]
        .split("\n```", 1)[0]
    )
    payload = publisher.read_text(encoding="utf8").split(
        ".streamController.enqueue(", 1
    )[1]
    text, _ = json.JSONDecoder().raw_decode(payload)
    parts = json.loads(text)
    assert body in parts
    arguments = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["base_price",')
    )
    assert {q[0]: q[3] for q in arguments} == PARAMS
    return body


def stage_quotes(path, day, symbol):
    midnight = datetime.fromisoformat(day).replace(tzinfo=UTC)
    start = int(midnight.timestamp()) * 1_000_000
    end = start + 86400 * 1_000_000
    previous = 0
    clock = start
    last = None
    tape = []
    stats = Counter()
    mins = [float("inf"), float("inf")]
    with gzip.open(path, "rt", encoding="utf8", newline="") as stream:
        rows = csv.reader(stream)
        assert next(rows) == [
            "exchange",
            "symbol",
            "timestamp",
            "local_timestamp",
            "ask_amount",
            "ask_price",
            "bid_price",
            "bid_amount",
        ]
        for venue, code, ts, arrived, ask_amount, ask, bid, bid_amount in rows:
            assert venue == "huobi" and code == symbol
            ts, arrived = int(ts), int(arrived)
            assert ts <= arrived and arrived >= previous
            previous = arrived
            while clock < min(arrived, end):
                tape.append((clock, last))
                clock += STEP_US
            if not start <= arrived < end:
                continue
            stats["capture_rows"] += 1
            bid, ask = float(bid), float(ask)
            mins = [min(mins[0], bid), min(mins[1], ask)]
            assert 0 < bid < ask and float(ask_amount) >= 0 and float(bid_amount) >= 0
            last = (arrived, bid, ask, float(bid_amount), float(ask_amount))
        while clock < end:
            tape.append((clock, last))
            clock += STEP_US
    assert len(tape) == 8640 and all(n > PARAMS["sale_price_max"] for n in mins)
    available = [(clock, q) for clock, q in tape if q is not None]
    assert len(tape) - len(available) == 1 and len(available) == 8639
    assert all(0 <= clock - q[0] <= STALE_US for clock, q in available)
    stats["frames"] = len(tape)
    stats["no_startup_quote"] = 1
    return available, dict(stats), mins


class EndOfReplay(Exception):
    """The captured UTC session ended."""


def replay(program, tape, options):
    counters = Counter()
    tick = 0
    events = []
    source_flags = []

    def date_now():
        clock = tape[tick][0]
        return datetime.fromtimestamp(clock // 1_000_000, tz=UTC) + timedelta(
            microseconds=clock % 1_000_000
        )

    def advance(seconds):
        nonlocal tick
        assert seconds == 10 and len(events) == tick + 1
        tick += 1
        if tick == len(tape):
            raise EndOfReplay

    def account():
        counters["accounts"] += 1
        return SimpleNamespace(Balance=10000, Stocks=0)

    def orders():
        counters["orders"] += 1
        return []

    def depth():
        counters["depth"] += 1
        _, bid, ask, bq, aq = tape[tick][1]
        return SimpleNamespace(
            Bids=[SimpleNamespace(Price=bid, Amount=bq)],
            Asks=[SimpleNamespace(Price=ask, Amount=aq)],
        )

    def log(*args):
        if args[0] == "当前卖价：":
            source_flags.append(tick)
        if isinstance(args[0], dict):
            events.append((tick, args[0]["price"], args[0]["trade_type"]))

    def rejected(*args):
        raise AssertionError(
            f"The out-of-band scope reached an order operation: {args}"
        )

    limited_time = ModuleType("time")
    limited_time.sleep = advance
    limited_datetime = ModuleType("datetime")
    limited_datetime.datetime = SimpleNamespace(now=date_now)
    modules = {
        "time": limited_time,
        "datetime": limited_datetime,
        "copy": __import__("copy"),
    }

    def import_local(name, *args, **kwargs):
        return modules[name]

    exchange = SimpleNamespace(
        GetAccount=account,
        GetOrders=orders,
        GetDepth=depth,
        Sell=rejected,
        Buy=rejected,
        CancelOrder=rejected,
        GetOrder=rejected,
    )
    builtins = {
        k: getattr(__import__("builtins"), k)
        for k in ("__build_class__", "float", "len", "range", "str")
    }
    env = {
        "__builtins__": dict(builtins, __import__=import_local),
        "__name__": "offline",
        "exchange": exchange,
        "Log": log,
        **options,
    }
    exec(program, env)  # noqa: S102 - exact pinned source, isolated host objects
    try:
        env["main"]()
    except EndOfReplay:
        pass
    assert counters["orders"] == counters["depth"] == len(tape) == len(events)
    assert all((i, 0, "") == event for i, event in enumerate(events))
    expected = [
        i for i, (_, q) in enumerate(tape) if q[3] > options["trade_amount"] * 1.5
    ]
    assert source_flags == expected
    return {
        "calls": dict(counters),
        "sell_signals_before_cap": len(source_flags),
        "orders_submitted": 0,
        "completed_round_trips": 0,
        "worst_quote_arrival_age_us": max(clock - q[0] for clock, q in tape),
    }


def metrics(day, symbol):
    return {
        "id": 4737,
        "period": day,
        "group": "FMZ native / recorded spot quotes",
        "market": f"Huobi {symbol}",
        "exit": "Published 5 USDT ceiling rejects all observed quotes",
        "trades": 0,
        "unsettled": 0,
        "gross_wins": 0,
        "fee_wins": 0,
        "net_wins": 0,
        "gross": 0,
        "fees": 0,
        "after_fees": 0,
        "execution": 0,
        "net": 0,
        "gross_dd": 0,
        "fee_dd": 0,
        "net_dd": 0,
        "net_dd_pct": 0,
        "archive_interval": "Recorded quotes",
        "order_family": "Spot grid",
        "interval": "10 seconds",
        "currency": "USDT",
    }


def run(args):
    assert digest(args.document) == args.pinned_sha
    body = source(args.document, args.publisher)
    program = compile(body, "published-fmz-175807", "exec")
    scenarios = {}
    rows = []
    for day in DAYS:
        for symbol in SYMBOLS:
            name = f"{day}-huobi-{symbol}-quotes.csv.gz"
            path = args.quotes / name
            tape, stats, minima = stage_quotes(path, day, symbol)
            primary = replay(program, tape, PARAMS)
            # GitHub's table exports the minimum as a Boolean while the publisher emits 1.
            archived = replay(program, tape, dict(PARAMS, buy_price_min=True))
            assert primary == archived
            scenarios[f"{day} {symbol}"] = {
                "archive": f"https://datasets.tardis.dev/v1/huobi/quotes/{day.replace('-', '/')}/{symbol}.csv.gz",
                "sha256": digest(path),
                "quote_statistics": stats,
                "min_bid": minima[0],
                "min_ask": minima[1],
                "publisher_replay": primary,
                "github_minimum_boolean_control": archived,
            }
            rows.append(metrics(day, symbol))
    total = sum(x["publisher_replay"]["calls"]["depth"] for x in scenarios.values())
    pre = sum(
        x["publisher_replay"]["sell_signals_before_cap"] for x in scenarios.values()
    )
    reason = (
        f"Unchanged publisher defaults on four recorded Huobi BTCUSDT/ETHUSDT sessions "
        f"on March 1 and June 1, 2021 evaluated {total:,} causal 10-second polls. "
        f"The authored 5 USDT cap suppressed every order, including {pre:,} raw sell "
        "signals. Zero submitted or completed orders. Configurations with other price bounds remain unmeasured."
    )
    return {
        "schema": "FMZ snow-grid original defaults on historical BTC and ETH quotes",
        "publisher": "https://www.fmz.com/strategy/175807",
        "publisher_html_sha256": digest(args.publisher),
        "pinned_document_sha256": args.pinned_sha,
        "source_sha256": sha256(body.encode()).hexdigest(),
        "parameters": PARAMS,
        "replay_clock": "Latest recorded capture arrival no later than each 10-second poll. "
        "First tick without a quote skipped. Maximum accepted quote age 60 seconds.",
        "starting_wallet": "10,000 simulated USDT and no base inventory on each independent session.",
        "costs": "No execution occurred and costs were zero. Win rates are undefined.",
        "scope": "Historical defaults coverage of the entry gate. The published order and exit paths "
        "remain unmeasured because the original price cap rejected all four USDT sessions.",
        "inputs": scenarios,
        "coverage": [
            [4737, "Tested - historical original defaults, no orders", reason]
        ],
        "results": rows,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("document", type=Path)
    cli.add_argument("publisher", type=Path)
    cli.add_argument("quotes", type=Path)
    cli.add_argument("pinned_sha")
    cli.add_argument("output", type=Path)
    opts = cli.parse_args()
    opts.output.write_text(
        json.dumps(run(opts), ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
