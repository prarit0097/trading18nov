"""Verify independent indicator results and exact inverse BTC accounting."""

import csv
import gzip
import hashlib
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal as D
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
DATES = ("2020-01-01", "2020-02-01", "2020-03-01")
CONTRACT = "BTC-USD-200327"
US = 1_000_000
BAR = 900 * US
FEE = D("0.0005")


def hash_file(file):
    with (ROOT / file).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def rows(date, kind):
    with gzip.open(
        ROOT / f"{date}-{kind}.csv.gz", "rt", newline="", encoding="utf-8"
    ) as data:
        for row in csv.DictReader(data):
            assert row["symbol"] == CONTRACT and row["exchange"] == "okex-futures"
            local, venue = int(row["local_timestamp"]), int(row["timestamp"])
            yield max(local, venue), local, venue, row


def trend(bars):
    average_sum = average_weight = 0.0
    trend_up = trend_down = 0.0
    direction = 1
    prior = bars[-1][-1]
    timeline = []
    for n, (_, hi, lo, close) in enumerate(bars):
        movement = hi - lo if n == 0 else max(hi - lo, abs(hi - prior), abs(lo - prior))
        average_sum = movement + average_sum * (6 / 7)
        average_weight = 1 + average_weight * (6 / 7)
        up = 0.0 if n < 6 else (hi + lo) / 2 - 3 * (average_sum / average_weight)
        down = 0.0 if n < 6 else (hi + lo) / 2 + 3 * (average_sum / average_weight)
        newest = 1 if close > trend_down else -1 if close < trend_up else direction
        trend_up = max(up, trend_up) if prior > trend_up else up
        trend_down = min(down, trend_down) if prior < trend_down else down
        prior, direction = close, newest
        timeline.append(newest)
    return timeline[-2:]


def audit_signals(case):
    captured = iter(rows(case["date"], "trades"))
    event = next(captured, None)
    traces = iter(case["signals"])
    warmup = case["start_us"] // (86400 * US) * (86400 * US)
    bars = {}
    previous = 0
    expected_orders = []
    for now in range(case["start_us"], case["end_us"], 60 * US):
        while event is not None and event[0] <= now:
            _, _, venue, item = event
            timestamp = venue // BAR * BAR
            if timestamp >= warmup:
                price = float(item["price"])
                if timestamp not in bars:
                    bars[timestamp] = [price] * 4
                else:
                    bar = bars[timestamp]
                    bar[1], bar[2], bar[3] = (
                        max(bar[1], price),
                        min(bar[2], price),
                        price,
                    )
            event = next(captured, None)
        times = sorted(bars)
        closed = times[:-1]
        if closed[-1] <= previous:
            continue
        previous = closed[-1]
        assert next(traces) == {
            "clock_us": now,
            "bar_open_us": previous,
            "bar_count": len(closed),
        }
        assert previous + BAR <= now
        before, after = trend([bars[t] for t in closed])
        if before != after:
            expected_orders.append((now, after))
    assert next(traces, None) is None
    seen = [
        (o["clock_us"], o["side"])
        for o in case["orders"]
        if not o["direction"].startswith("close")
    ]
    assert expected_orders == seen, (case["date"], expected_orders, seen)


def audit_account(case):
    active = case["orders"]
    levels = defaultdict(int)
    quantity = 0
    entry = entry_fee = D(0)
    cash = peak = D(1)
    drawdown = D(0)
    marks = iter(rows(case["date"], "derivative_ticker"))
    mark = next(marks, None)
    quotes = iter(rows(case["date"], "quotes"))
    quote = next(quotes, None)
    observed_quote = None
    recorded = None
    closed = []

    def equity(value):
        nonlocal peak, drawdown
        if quantity:
            value = cash + (1 if quantity > 0 else -1) * (
                entry - D(abs(quantity)) * 100 / value
            )
        else:
            value = cash
        peak = max(peak, value)
        drawdown = max(drawdown, peak - value)
        return value

    def consume_marks(clock):
        nonlocal mark, recorded
        while mark is not None and mark[0] <= clock:
            if mark[3]["mark_price"]:
                recorded = [str(value) for value in [*mark[:3], mark[3]["mark_price"]]]
                equity(D(recorded[-1]))
            mark = next(marks, None)

    for order in active:
        clock = order["clock_us"]
        consume_marks(clock)
        assert [D(x) for x in recorded] == [D(x) for x in order["mark"]]
        while quote is not None and quote[0] <= clock:
            row = quote[3]
            observed_quote = [
                D(x)
                for x in [
                    *quote[:3],
                    row["bid_price"],
                    row["ask_price"],
                    row["bid_amount"],
                    row["ask_amount"],
                ]
            ]
            quote = next(quotes, None)
        assert observed_quote == [D(x) for x in order["quote"]]
        values = order["levels"]
        assert sum(clip["contracts"] for clip in values) == order["amount"]
        assert [D(clip["price"]) for clip in values] == sorted(
            (D(clip["price"]) for clip in values), reverse=order["side"] < 0
        )
        value = D(0)
        for clip in values:
            price = D(clip["price"])
            size = clip["contracts"]
            level = order["side"], price, clip["l2_clock_us"]
            assert (
                clip["l2_clock_us"]
                == max(clip["l2_local_us"], clip["l2_exchange_us"])
                <= clock
            )
            assert (price - D(order["limit"])) * order["side"] <= 0
            assert levels[level] == clip["previous_consumption"]
            levels[level] += size
            assert levels[level] <= clip["book_available"]
            value += 100 * D(size) / price
        fee = value * FEE
        assert fee == D(order["fee_btc"])
        if order["direction"].startswith("close"):
            by = -order["side"]
            assert quantity == order["amount"] * by
            pnl = by * (entry - value)
            fees = entry_fee + fee
            # Apply the two fees in separate steps as the audited receipt does.
            net = pnl - entry_fee - fee
            assert abs(net - (pnl - fees)) <= D("1e-28")
            closed.append((pnl, fees, net))
            cash += pnl
            quantity = 0
            entry = entry_fee = D(0)
        else:
            assert quantity == 0
            quantity = order["side"] * order["amount"]
            entry, entry_fee = value, fee
        cash -= fee
        assert cash == D(order["wallet_btc"]) and quantity == order["position_after"]
        equity(D(recorded[-1]))
    consume_marks(case["end_us"])
    assert [D(x) for x in recorded] == [D(x) for x in case["final_mark"]]
    assert equity(D(recorded[-1])) == D(case["final_marked_equity_btc"])
    assert drawdown == D(case["marked_dd_btc"])
    assert closed == [
        tuple(D(r[k]) for k in ("gross_btc", "fees_btc", "net_btc"))
        for r in case["ledger"]
    ]
    return closed


def audit_l2(case):
    target = defaultdict(list)
    for order in case["orders"]:
        target[order["clock_us"]].append(order)
    if not target:
        return
    polls = iter(sorted(target))
    poll = next(polls)
    bids, asks = {}, {}
    snapshot = None
    updated = 0
    consumed = defaultdict(int)

    def verify_orders(at):
        assert max(bids) < min(asks) and 0 <= at - updated <= 10 * US
        for order in target[at]:
            side = order["side"]
            book = asks if side > 0 else bids
            remaining = order["amount"]
            chosen = []
            for price in sorted(book, reverse=side < 0):
                if (price - D(order["limit"])) * side > 0:
                    break
                quantity, local, venue = book[price]
                clock = max(local, venue)
                key = side, price, clock
                used = consumed[key]
                use = min(remaining, quantity - used)
                if use > 0:
                    chosen.append((price, use, quantity, used, clock, local, venue))
                    remaining -= use
                    consumed[key] += use
                if not remaining:
                    break
            assert remaining == 0
            found = [
                (
                    D(x["price"]),
                    x["contracts"],
                    x["book_available"],
                    x["previous_consumption"],
                    x["l2_clock_us"],
                    x["l2_local_us"],
                    x["l2_exchange_us"],
                )
                for x in order["levels"]
            ]
            assert chosen == found, (case["date"], at, chosen, found)

    def fold(part):
        nonlocal snapshot, updated
        if part.empty:
            return
        snap = part.loc[part["is_snapshot"], ["local_timestamp", "timestamp"]]
        if not snap.empty:
            last = tuple(snap.iloc[-1])
            if last != snapshot:
                first = snap.index[
                    (snap["local_timestamp"] == last[0])
                    & (snap["timestamp"] == last[1])
                ][0]
                part = part.loc[first:]
                bids.clear()
                asks.clear()
                snapshot = last
        if snapshot is None:
            return
        final = part.iloc[-1]
        updated = max(final["local_timestamp"], final["timestamp"])
        fields = ["side", "price", "amount", "local_timestamp", "timestamp"]
        latest = part[fields].drop_duplicates(["side", "price"], keep="last")
        for side, price, amount, lrec, trec in latest.itertuples(
            index=False, name=None
        ):
            book = bids if side == "bid" else asks
            tick = D(price)
            if amount:
                book[tick] = (amount, lrec, trec)
            else:
                book.pop(tick, None)

    file = ROOT / f"{case['date']}-incremental_book_L2.csv.gz"
    dtype = {
        "exchange": "category",
        "symbol": "category",
        "is_snapshot": "bool",
        "side": "category",
        "price": "str",
    }
    prior = 0
    for part in pd.read_csv(file, dtype=dtype, chunksize=200_000):
        assert set(part["exchange"].unique()) == {"okex-futures"}
        assert set(part["symbol"].unique()) == {CONTRACT}
        assert set(part["side"].unique()) <= {"ask", "bid"}
        clock = np.maximum(
            part["local_timestamp"].to_numpy(), part["timestamp"].to_numpy()
        )
        assert prior <= clock[0] and np.all(clock[:-1] <= clock[1:])
        prior = clock[-1]
        offset = 0
        while poll < prior:
            stop = np.searchsorted(clock, poll, side="right")
            fold(part.iloc[offset:stop])
            verify_orders(poll)
            offset = stop
            poll = next(polls, None)
            if poll is None:
                return
        fold(part.iloc[offset:])
    raise AssertionError(("L2 capture ended before order", case["date"], poll))


def max_closed_dd(series):
    running = peak = out = D(0)
    for delta in series:
        running += delta
        peak = max(peak, running)
        out = max(out, peak - running)
    return float(out)


def row(case, closed):
    gross = [x[0] for x in closed]
    fees = [x[1] for x in closed]
    net = [x[2] for x in closed]
    return {
        "id": 961,
        "group": "FMZ Python exact quarter bounded replay",
        "period": f"{case['date']} 06:00–23:00 UTC",
        "market": f"OKEX inverse {CONTRACT}",
        "quote_currency": "BTC",
        "interval": "15m causal closed bars, 1m polls",
        "exit": "Authored SuperTrend flip with crossing limit and archived L2 fill capacity",
        "gross": float(sum(gross)),
        "fees": float(sum(fees)),
        "after_fees": float(sum(net)),
        "net": float(sum(net)),
        "gross_dd": max_closed_dd(gross),
        "fee_dd": max_closed_dd(net),
        "net_dd": max_closed_dd(net),
        "net_dd_pct": max_closed_dd(net),
        "trades": len(closed),
        "gross_wins": sum(x > 0 for x in gross),
        "fee_wins": sum(x > 0 for x in net),
        "net_wins": sum(x > 0 for x in net),
        "unsettled": int(case["last_position_qty"] != 0),
        "execution": 0,
        "funding": 0,
        "marked_drawdown_btc": float(case["marked_dd_btc"]),
        "end_marked_pnl_btc": float(D(case["final_marked_equity_btc"]) - 1),
    }


def verify_case(case):
    audit_signals(case)
    audit_l2(case)
    closed = audit_account(case)
    value = row(case, closed)
    print(
        case["date"],
        len(case["signals"]),
        len(case["orders"]),
        len(closed),
        value["net"],
        flush=True,
    )
    return value


def author_binding():
    page = ROOT / "author-200625.html"
    document = (ROOT / "961.md").read_text(encoding="utf-8")
    source = document.split("``` python\n", 1)[1].split("\n```", 1)[0].rstrip()
    html = page.read_text(encoding="utf-8")
    marker = "window.__reactRouterContext.streamController.enqueue("
    start = html.rfind(marker, 0, html.rfind("OpenInterest"))
    assert start >= 0
    body = json.JSONDecoder().raw_decode(html[start + len(marker) :])[0]
    page_data = json.loads(body)
    example = page_data[page_data.index("source") + 1].replace("\r\n", "\n").rstrip()
    assert source == example
    defaults = json.loads(page_data[page_data.index("args") + 1])
    values = {entry[0]: entry[3] for entry in defaults}
    assert values == {"Factor": 3, "Pd": 7, "vol": 10}
    return {
        "source_body_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "author_page_sha256": hash_file(page.name),
        "publisher_defaults": values,
    }


def build():
    binding = author_binding()
    provenance = json.loads((ROOT / "okx961-archive-provenance.json").read_bytes())
    for item in provenance["market"]:
        assert item["status"] == 200 and hash_file(item["name"]) == item["sha256"]
    cases = [
        json.loads((ROOT / f"{date}-source-replay.json").read_bytes()) for date in DATES
    ]
    with ProcessPoolExecutor(max_workers=len(cases)) as pool:
        results = list(pool.map(verify_case, cases))
    assert any(item["trades"] for item in results)
    report = {
        "schema": "Exact FMZ Python inverse quarter pre-expiry research scenarios",
        "coverage": [
            [
                961,
                "Tested · dated BTC-USD-200327 bounded Python replays",
                "The unmodified saved strategy ran on three public complete day extracts for the exact OKEX inverse quarter, with same-day warmup, causal close-only bars, L2 crossing fills and BTC fees. The March 27 delivery and post-expiry handoff in the saved January–April interval remain outside these runs.",
            ]
        ],
        "results": results,
        "case_audits": cases,
        "provenance": provenance,
        "scope": "Named independent 06:00–23:00 UTC first-of-month scenarios with earlier same-day data. Warmup reproduces the source formula without introducing prior unavailable history. Quote and L2 arrivals are both timestamp-gated; no assumed maker fill. The BBO crossing is reflected in the executed book prices, so there is no additional execution charge. 1 BTC starting collateral at a 1x capital floor. Modeled benchmark taker fees of 0.05% per matched side, no funding fields in the dated captures. Open positions stay open at each end and are marked rather than counted as closed. OpenInterest is provided as an unused compatibility slot. The original broker latency, fee tier, launch warmup and quarterly alias rollover remain unverified.",
        "lifecycle": {
            "saved_period": "January 1 through April 1, 2020; source omits a time zone",
            "march_contract_delivery_utc": "2020-03-27T08:00:00Z",
            "delivery_proof": "https://www.okx.com/help/adjustment-of-face-value-for-usdt-margined-perpetual-swap-futures-trading",
            "current_public_delivery_history_retention": "Last 3 months per https://www.okx.com/docs-v5/en/#public-data-rest-api-get-delivery-exercise-history",
            "unverified_transition": "The expiry-day exact archive requires access beyond the public sample. April 1 public access is denied for the March expiry but available on the distinct June contract. The exact March delivery settlement price and the FMZ legacy alias transition were not inferred from any proxy. HTTP status alone does not establish market activity.",
        },
        "proof": {
            "publisher_code_and_parameters": binding,
            "source": "https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/SuperTrend-V1.md",
            "author": "https://www.fmz.com/strategy/200625",
            "source_document_sha256": hash_file("961.md"),
            "replay_sha256": hash_file("replay_r57_okx961.py"),
            "verifier_sha256": hash_file("verify_r57_okx961.py"),
            "archive_manifest_sha256": hash_file("okx961-archive-provenance.json"),
            "case_sha256": {
                date: hash_file(f"{date}-source-replay.json") for date in DATES
            },
            "settlement_units": "https://www.okx.com/help/expiry-futures",
            "historical_fmz_preload_semantics": "https://www.fmz.com/bbs-topic/5447",
            "venue_public_archive_start": "https://www.okx.com/historical-data",
            "fee_benchmark": "https://www.okx.com/help/how-to-calculate-the-contract-transaction-fee",
        },
    }
    (ROOT / "fmz-native-round57-961-okex-quarter.json").write_bytes(
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()
    )


if __name__ == "__main__":
    build()
