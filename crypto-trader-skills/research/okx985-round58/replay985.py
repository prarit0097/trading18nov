"""Verify exact TD decisions with unknown-prehistory controls and dated book fills."""

import ast
import builtins
import hashlib
import json
import sys
from collections import deque
from decimal import Decimal as D
from pathlib import Path
from typing import NamedTuple

from market985 import evidence, table
from phase985 import DATES, ENTRIES, HOUR, STEP, utc

ROOT = Path(__file__).parent
DOC_SHA = "a6b591bc2d0c95549c4076de8296df73cba4900ff83bb4c467d9d687ed25062a"
BODY_SHA = "39e022c8a1379d761ade0c956e43ab06ff0c6381ca4f21018f9a1ae91154f333"
FACE = D(100)
FEE = D("0.0005")


class Record(NamedTuple):
    Time: int
    Open: float
    High: float
    Low: float
    Close: float
    Volume: int
    OpenInterest: int


class Done(Exception):
    """Stop the pinned infinite loop after the last audited poll."""


def digest(name):
    with (ROOT / name).open("rb") as raw:
        return hashlib.file_digest(raw, "sha256").hexdigest()


def source_code():
    assert digest("985.md") == DOC_SHA
    pinned = (
        (ROOT / "985.md")
        .read_text(encoding="utf-8")
        .split("``` python\n", 1)[1]
        .split("\n```", 1)[0]
        .rstrip()
    )
    assert hashlib.sha256(pinned.encode()).hexdigest() == BODY_SHA
    author = (ROOT / "author-262467.html").read_text(encoding="utf-8")
    marker = "window.__reactRouterContext.streamController.enqueue("
    start = author.rfind(marker, 0, author.rfind("OpenInterest"))
    assert start >= 0
    envelope = json.loads(
        json.JSONDecoder().raw_decode(author[start + len(marker) :])[0]
    )
    assert (
        pinned == envelope[envelope.index("source") + 1].replace("\r\n", "\n").rstrip()
    )
    assert json.loads(envelope[envelope.index("args") + 1]) == []
    tree = ast.parse(pinned)
    assert [
        n.name for x in ast.walk(tree) if isinstance(x, ast.Import) for n in x.names
    ] == ["time", "pandas", "numpy"]
    assert not any(isinstance(n, ast.ImportFrom) for n in ast.walk(tree))
    return compile(tree, "audited-author-985.py", "exec")


def plans(window):
    """Independent reference for the source's pre-order position snapshot."""
    counts = {0: 0, 1: 0}
    orders = []
    for event in window:
        t, td = event["poll_us"], event["independent_td"]
        active = [side for side, size in counts.items() if size]
        assert len(active) <= 1
        if abs(td) in ENTRIES:
            side = int(td > 0)
            counts[side] += 1
            orders.append((t, "sell" if side else "buy"))
        if active:
            side = active[0]
            if side == 1 and td <= -2 or side == 0 and td >= 2:
                counts[side] -= 1
                orders.append((t, "closesell" if side else "closebuy"))
    return orders, counts


PATTERNS = {
    "flat_100": (100, lambda n: 1.0),
    "rising_100": (100, lambda n: 10_000 + n * 20_000),
    "falling_100": (100, lambda n: 2_500_000 - n * 20_000),
    "alternating_128": (128, lambda n: 1.0 if (n // 4) % 2 else 100_000_000.0),
}


class Host:
    def __init__(self, case, polls, seed, books):
        self.case, self.polls, self.seed, self.books = case, polls, seed, books
        self.at = 0
        self.counts = {0: 0, 1: 0}
        self.orders, self.indicators, self.sleeps = [], [], []
        self.direction = None

    def SetContractType(self, symbol):
        assert symbol == "quarter"

    def GetRecords(self, period):
        assert period == 3600
        real = [
            Record(t // 1000, o, h, l, c, v, 0)
            for t, o, h, l, c, v in self.polls[self.at]["hourly"]
        ]
        if self.seed is None:
            assert len(real) < 100
            return real
        size, formula = PATTERNS[self.seed]
        missing = size - len(real)
        before = self.case["day_start_us"]
        pad = []
        for n in range(missing):
            p = formula(n)
            pad.append(
                Record((before - (missing - n) * HOUR) // 1000, p, p, p, p, 0, 0)
            )
        return pad + real

    def GetPosition(self):
        # The authored body is unchanged. The host only attests to the computed local value.
        t = self.polls[self.at]
        actual = int(sys._getframe(1).f_locals["TDindex"])
        assert self.seed is not None and actual == t["independent_td"]
        self.indicators.append([t["poll_us"], actual])
        result = [
            {"Type": side, "Amount": qty} for side, qty in self.counts.items() if qty
        ]
        assert len(result) <= 1
        return result

    def SetDirection(self, value):
        assert value in ("buy", "sell", "closebuy", "closesell")
        self.direction = value

    def Sleep(self, ms):
        self.sleeps.append(ms)
        if self.seed is None:
            assert ms == 1000
            return
        assert ms * 1000 == STEP
        self.at += 1
        if self.at == len(self.polls):
            raise Done

    def trade(self, order_side, price, qty):
        assert price == -1 and qty == 1
        direction = self.direction
        assert order_side == ("buy" if direction in ("buy", "closesell") else "sell")
        tick = self.polls[self.at]["poll_us"]
        top = self.books[tick]
        book_side = "ask" if order_side == "buy" else "bid"
        price, available, local, venue = top["book"][book_side]
        assert available >= qty and max(local, venue) <= tick
        close = direction.startswith("close")
        side = int(direction in ("sell", "closesell"))
        self.counts[side] += -qty if close else qty
        assert (
            min(self.counts.values()) >= 0
            and len([n for n in self.counts.values() if n]) <= 1
        )
        self.orders.append(
            {
                "clock_us": tick,
                "direction": direction,
                "price_usd": price,
                "matched_contracts": qty,
                "book_side": book_side,
                "shown_contracts": available,
                "level_local_us": local,
                "level_venue_us": venue,
                "book_clock_us": top["book_clock_us"],
                "quote": top["quote"],
            }
        )
        return len(self.orders)

    def Sell(self, price, qty):
        return self.trade("sell", price, qty)

    def Buy(self, price, qty):
        return self.trade("buy", price, qty)


def authored(source, host):
    def import_allowed(name, *args, **kwargs):
        assert name in ("time", "pandas", "numpy")
        return builtins.__import__(name, *args, **kwargs)

    scope = {
        "__builtins__": {"__import__": import_allowed, "range": range, "len": len},
        "exchange": host,
        "PERIOD_H1": 3600,
        "Sleep": host.Sleep,
        "Log": lambda *args: None,
    }
    exec(source, scope)  # noqa: S102 - exact publisher/catalogue source, offline host
    try:
        scope["main"]()
    except Done:
        assert host.seed is not None
    else:
        assert (
            host.seed is None
            and host.sleeps == [1000]
            and not host.indicators
            and not host.orders
        )
    return {
        "orders": host.orders,
        "td_polls": host.indicators,
        "end_positions": list(host.counts.values()),
        "sleeps": host.sleeps,
    }


def ledger(case, window, orders):
    book = {0: deque(), 1: deque()}
    wallet = peak = D(1)
    closed = []
    marked_drawdown = D(0)
    marked_count = 0
    current = None
    refs = iter(table("derivative_ticker")) if orders else iter(())
    mark_row = next(refs, None)
    start, end = window[0]["poll_us"], window[-1]["poll_us"] + STEP

    def mark():
        nonlocal peak, marked_drawdown
        value = wallet
        if current is not None:
            value += sum(
                FACE * (1 if side == 0 else -1) * (1 / cost - 1 / current)
                for side, lots in book.items()
                for cost, _, _ in lots
            )
        peak = max(value, peak)
        marked_drawdown = max(marked_drawdown, peak - value)
        return value

    def expose(t):
        nonlocal mark_row, marked_count, current
        while mark_row is not None and mark_row[0] <= t:
            raw = mark_row[3]
            if mark_row[0] >= start:
                assert not raw["funding_timestamp"] and not raw["funding_rate"]
            if raw["mark_price"]:
                current = D(raw["mark_price"])
                if mark_row[0] >= start:
                    marked_count += 1
                    mark()
            mark_row = next(refs, None)

    for order in orders:
        t, direction = order["clock_us"], order["direction"]
        expose(t)
        side = int(direction in ("sell", "closesell"))
        price = D(order["price_usd"])
        fee = FACE / price * FEE
        if direction.startswith("close"):
            entry, entry_fee, entry_time = book[side].popleft()
            gross = FACE * (1 if side == 0 else -1) * (1 / entry - 1 / price)
            net = gross - entry_fee - fee
            closed.append(
                {
                    "open_utc": utc(entry_time),
                    "close_utc": utc(t),
                    "open_usd": str(entry),
                    "close_usd": str(price),
                    "gross_btc": str(gross),
                    "fees_btc": str(entry_fee + fee),
                    "net_btc": str(net),
                }
            )
            wallet += gross - fee
        else:
            book[side].append((price, fee, t))
            wallet -= fee
        assert wallet > sum(FACE / x[0] for lots in book.values() for x in lots)
        mark()
    expose(end)
    final = mark()
    return {
        "date": case["date"],
        "raw_mark_events": marked_count,
        "closed": closed,
        "ending_inventory": [len(book[0]), len(book[1])],
        "wallet_btc": str(wallet),
        "marked_equity_btc": str(final),
        "marked_drawdown_btc": str(marked_drawdown),
    }


def dd(seq):
    peak = valley = running = D(0)
    for increase in seq:
        running += increase
        peak = max(peak, running)
        valley = max(valley, peak - running)
    return float(valley)


def result(account):
    a = account["closed"]
    gross, fees, net = [
        [D(x[k]) for x in a] for k in ("gross_btc", "fees_btc", "net_btc")
    ]
    return {
        "id": 985,
        "group": "TD exact dated subwindow · warmup conditional",
        "period": f"{account['date']} 12:00–23:00 UTC",
        "market": "OKEX inverse BTC-USD-210326",
        "quote_currency": "BTC",
        "interval": "15m polling, causal forming 1H bar close",
        "exit": "Authored ±2 per-contract market close, dated L2 top capture",
        "gross": float(sum(gross)),
        "fees": float(sum(fees)),
        "after_fees": float(sum(net)),
        "net": float(sum(net)),
        "gross_dd": dd(gross),
        "fee_dd": dd(net),
        "net_dd": dd(net),
        "net_dd_pct": dd(net),
        "trades": len(a),
        "gross_wins": sum(x > 0 for x in gross),
        "fee_wins": sum(x > 0 for x in net),
        "net_wins": sum(x > 0 for x in net),
        "unsettled": sum(account["ending_inventory"]),
        "execution": 0,
        "funding": 0,
        "marked_drawdown_btc": float(account["marked_drawdown_btc"]),
    }


def main():
    source = source_code()
    cases = json.loads((ROOT / "td985-phase-certificate.json").read_bytes())
    assert tuple(x["date"] for x in cases) == DATES
    summaries, audits, files = [], [], []
    for case in cases:
        day = case["day_start_us"]
        window = [
            r
            for r in case["polls"]
            if day + 12 * HOUR <= r["poll_us"] < day + 23 * HOUR
        ]
        assert len(window) == 44 and all(
            r["independent_td"] is not None for r in window
        )
        for item in window:
            assert item["latest_observed_hour_us"] <= item["poll_us"]
            seq = item["compared_signs"]
            reset = item["reset_index"]
            check = 0 if seq[-1] == 0 else seq[-1] * (len(seq) - 1 - reset)
            assert check == item["independent_td"]
            if check:
                assert seq[reset] != seq[-1] and all(
                    x == seq[-1] for x in seq[reset + 1 :]
                )
        expected, ending = plans(window)
        assert bool(expected) == (case["date"] == "2021-03-01")
        quotes, provenance = evidence(sorted({x[0] for x in expected}))
        files.extend(provenance)
        cold = authored(source, Host(case, window, None, {}))
        tested = [
            authored(source, Host(case, window, variant, quotes))
            for variant in PATTERNS
        ]
        assert all(data == tested[0] for data in tested[1:])
        proof = tested[0]
        assert [(o["clock_us"], o["direction"]) for o in proof["orders"]] == expected
        assert proof["end_positions"] == list(ending.values())
        account = ledger(case, window, proof["orders"])
        assert account["ending_inventory"] == list(ending.values()) == [0, 0]
        summaries.append(result(account))
        audits.append(
            {
                "date": case["date"],
                "confirmed_poll_count": len(proof["td_polls"]),
                "archive": case["market_archive"],
                "certified_td": [
                    [x["time_utc"], x["independent_td"], x["reset_index"]]
                    for x in window
                ],
                "observed_only_cold_start": {
                    "record_count": window[0]["real_hours"],
                    "sleep_ms": cold["sleeps"],
                    "exits_before_get_position_or_order": True,
                },
                "adversarial_warm_gate_controls": list(PATTERNS),
                "orders": proof["orders"],
                "account": account,
            }
        )
        print(
            case["date"],
            len(proof["orders"]),
            len(account["closed"]),
            summaries[-1]["net"],
            flush=True,
        )
    assert [a["trades"] for a in summaries] == [0, 0, 4]
    metadata = json.loads((ROOT / "tadis-okex-meta.json").read_bytes())
    instrument = next(
        item for item in metadata["availableSymbols"] if item["id"] == "BTC-USD-210326"
    )
    assert instrument["availableSince"] == "2020-09-11T00:00:00.000Z"
    access = json.loads((ROOT / "exact-history-access985.json").read_bytes())
    report = {
        "schema": "FMZ TD exact dated, analytically invariant conditional subwindows and observed-only start controls",
        "coverage": [
            [
                985,
                "Tested · dated causal TD decisions under the documented warm gate",
                "Three bounded UTC subwindows have fee-aware validated BTC outcomes conditional on the source’s minimum 100 H1 records. All scored decisions are independent of missing pre-day prices after an observed counter reset. The actual warmup and continuous saved deployment remain unverified.",
            ]
        ],
        "results": summaries,
        "case_audits": audits,
        "market_execution_archives": files,
        "architecture": "The source reads the forming H1 bar every 900 seconds. Each trace is conditioned on startup ≥100 records, as FMZ documents a typical backtest preload of 1000 bars. Earlier prices are not observed. Flat/rising/falling/alternating record placeholders exercise the gate and produce identical orders. A preceding opposite/equal comparison entirely inside the observed exact H1 tape resets incompatible counters at every scored poll, mathematically eliminating dependence on earlier values. Without warm records the original code sleeps 1s and returns, verified independently in each same-day archive. The source is unchanged; the 7th record field is padding unused by the strategy.",
        "scope": "Independent flat-start 12:00–23:00 UTC research windows, 1 BTC initial collateral, modeled 100 USD inverse contract and 0.05% benchmark taker fee. Each order is one contract and matches causal displayed L2 and an independent raw quote at the poll. Immediate fill timing and FIFO close attribution are scenario assumptions. The closed drawdown starts from zero; separately recorded marked drawdown starts from 1 BTC and includes every available raw derivative mark and entry fees. No roll or full deployment portfolio claim.",
        "coverage_of_exact_instrument": instrument,
        "exact_history_probes": access,
        "proof": {
            "published_url": "https://www.fmz.com/strategy/262467",
            "publisher_page_sha256": digest("author-262467.html"),
            "archived_source_sha256": DOC_SHA,
            "exact_source_body_sha256": BODY_SHA,
            "market_provider_metadata": "https://api.tardis.dev/v1/exchanges/okex-futures",
            "market_provider_metadata_sha256": digest("tadis-okex-meta.json"),
            "hourly_signal_proof_sha256": digest("td985-phase-certificate.json"),
            "historical_fmz_preload": "https://www.fmz.com/bbs-topic/5447",
            "inverse_settlement_spec": "https://www.okx.com/help/expiry-futures",
            "taker_fee_benchmark": "https://www.okx.com/help/how-to-calculate-the-contract-transaction-fee",
            "scripts": {
                x: digest(x)
                for x in (
                    "probe_history985.py",
                    "phase985.py",
                    "market985.py",
                    "replay985.py",
                )
            },
        },
    }
    (ROOT / "fmz-native-round58-985-okex-td-quarter.json").write_bytes(
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()
    )


if __name__ == "__main__":
    main()
