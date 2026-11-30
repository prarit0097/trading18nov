"""Reproduce and verify the publisher's saved #5252 BTC open-only scope."""

import csv
import json
import math
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

SOURCE = "99679cb4be389e97d4420eee05e5a04e1c0eaf43ba672bd1afe2aa64459f6097"
BASELINE = "8bd4865386e6f824b91266d09a17351877e3a2438ef987f83f068dc2d837860b"
PRIOR = "de410a2798a54ba0afddc2322e3be13d5a6f7f65270554052731361d0e89a58c"
IMAGE = "a4262912056573c553eec822f1877316dddc23f426125cc21cf87364d8f5584d"
PUBLISHER = "https://www.fmz.com/strategy/442550"
ASSET = "https://www.fmz.com/upload/asset/1159a773149e732e153.png"
ARCHIVES = "https://data.binance.vision/data/futures/um/monthly"
MINUTE15 = 900_000
H4 = 16 * MINUTE15
WEEK = 42 * H4
FEE = D("0.0001")
CAPITAL = D(50000)


def ts(s):
    return int(datetime.fromisoformat(s).timestamp() * 1000)


def iso(t):
    return datetime.fromtimestamp(t / 1000, UTC).isoformat()


def checked(path, expected):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected
    return raw


def read_archive(path, url, receipts):
    archive_sha = sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix(".zip.CHECKSUM").read_text().split() == [
        archive_sha,
        url.rsplit("/", 1)[1],
    ]
    receipts.append({"url": url, "sha256": archive_sha})
    with ZipFile(path) as zipped:
        [member] = zipped.namelist()
        return [
            (int(row[0]), *map(D, row[1:6]))
            for row in csv.reader(zipped.read(member).decode().splitlines())
            if row[0].isdigit()
        ]


def aggregate(rows, stamp):
    return (
        stamp,
        rows[0][1],
        max(r[2] for r in rows),
        min(r[3] for r in rows),
        rows[-1][4],
        sum(r[5] for r in rows),
    )


def full_weeks(daily):
    buckets = defaultdict(list)
    for row in daily:
        opened = datetime.fromtimestamp(row[0] / 1000, UTC)
        monday = opened - timedelta(days=opened.weekday())
        buckets[int(monday.timestamp() * 1000)].append(row)
    return [aggregate(chunks, t) for t, chunks in buckets.items() if len(chunks) == 7]


def smooth(weeks, offset):
    a = math.exp(-1.414 * 3.14159 / 4)
    c2 = 2 * a * math.cos(1.414 * 3.14159 / 4)
    c3 = -a * a
    c1 = 1 - c2 - c3
    origin, previous, latest = 0.0, 0.0, 0.0
    series = []
    for week in weeks:
        price = float(week[offset])
        value = c1 * (price + origin) / 2 + c2 * latest + c3 * previous
        series.append(value)
        origin, previous, latest = price, latest, value
    return series


def decisions(weeks, chart):
    short_line = smooth(weeks, 4)
    long_line = smooth(weeks, 1)
    causal, future = [], []
    for start, *_ in chart:
        current = max(i for i, w in enumerate(weeks) if w[0] <= start)
        confirmed = max(i for i, w in enumerate(weeks) if w[0] + WEEK <= start + H4)
        causal.append(short_line[confirmed] < long_line[confirmed])
        future.append(short_line[current] < long_line[current])
    week_lines = [
        {
            "week_start": iso(week[0]),
            "week_close": iso(week[0] + WEEK),
            "smoothed_close_minus_open": round(short - long, 10),
        }
        for week, short, long in zip(
            weeks[-6:], short_line[-6:], long_line[-6:], strict=True
        )
    ]
    return causal, future, week_lines


def forecast_entry(chart, flags, tick):
    for (_, entry), flag in zip(pairwise(chart), flags[:-1], strict=True):
        if flag:
            return entry[0], entry[1] - tick
    raise AssertionError("No market entry in the selected policy")


def prices(root, receipts, symbol, months, interval, kind, cached_names=False):
    rows = []
    for month in months:
        name = f"{symbol}-{interval}-{month}.zip"
        local_name = (
            f"{symbol}-markprice-{interval}-{month}.zip" if cached_names else name
        )
        url = f"{ARCHIVES}/{kind}/{symbol}/{interval}/{name}"
        rows.extend(read_archive(root / local_name, url, receipts))
    return rows


def account_witness(scratch, receipts, symbol, filled, entry, marks, cutoff):
    funding_file = f"{symbol}-fundingRate-2024-01.zip"
    funding_url = f"{ARCHIVES}/fundingRate/{symbol}/{funding_file}"
    raw = scratch / funding_file
    digest = sha256(raw.read_bytes()).hexdigest()
    assert raw.with_suffix(".zip.CHECKSUM").read_text().split() == [
        digest,
        funding_file,
    ]
    receipts.append({"url": funding_url, "sha256": digest})
    with ZipFile(raw) as zipped:
        [member] = zipped.namelist()
        events = [
            (int(t), D(rate))
            for t, _, rate in list(
                csv.reader(zipped.read(member).decode().splitlines())
            )[1:]
            if filled <= int(t) < cutoff
        ]
    by_open = {row[0]: row[1] for row in marks}
    lookup = {t: rate * by_open[t // MINUTE15 * MINUTE15] for t, rate in events}
    fee = entry * FEE
    running, peak, marked_dd, marked_dd_pct = D(0), CAPITAL, D(0), D(0)
    i = 0
    equity = CAPITAL
    for bar in marks:
        opening = bar[0]
        if not filled <= opening < cutoff:
            continue
        while i < len(events) and events[i][0] < opening + MINUTE15:
            running += lookup[events[i][0]]
            i += 1
        equity = CAPITAL + entry - bar[4] - fee + running
        peak = max(peak, equity)
        marked_dd = max(marked_dd, peak - equity)
        marked_dd_pct = max(marked_dd_pct, (peak - equity) / peak * 100)
    assert i == len(events) == 71
    return {
        "open_fee_usdt": str(fee),
        "funding_event_count": len(events),
        "open_hold_funding_usdt": str(running),
        "marked_dd_usdt": str(marked_dd),
        "marked_dd_pct": str(marked_dd_pct),
        "terminal_marked_equity_usdt": str(equity),
        "mark_period": "15m closing mark prices; first funding candle open at the funding interval boundary",
    }


def data_for_scope(scratch, daily_path, quarter_path, symbol, start, end):
    receipts = []
    daily = prices(
        daily_path,
        receipts,
        symbol,
        ("2023-10", "2023-11", "2023-12", "2024-01"),
        "1d",
        "klines",
    )
    ticks = [
        row
        for row in prices(
            quarter_path, receipts, symbol, ("2023-12", "2024-01"), "15m", "klines"
        )
        if start <= row[0] < end
    ]
    assert [row[0] for row in ticks] == list(range(start, end, MINUTE15))
    chart = [
        aggregate(ticks[i : i + 16], ticks[i][0]) for i in range(0, len(ticks), 16)
    ]
    assert len(chart) == 144
    weeks = full_weeks(daily)
    tick = D("0.1" if symbol == "BTCUSDT" else "0.01")
    warmups = ("2023-10-02", "2023-10-30", "2023-11-27", "2023-12-04")
    timing = []
    for warmup in warmups:
        training = [week for week in weeks if iso(week[0])[:10] >= warmup]
        causal, future, week_lines = decisions(training, chart)
        assert causal[0] and not future[0]
        first_stamp, entry = forecast_entry(chart, causal, tick)
        comparison, _ = forecast_entry(chart, future, tick)
        assert first_stamp == start + H4 < comparison
        timing.append(
            {
                "warmup_utc": warmup,
                "first_causal_fill": iso(first_stamp),
                "first_lookahead_control_fill": iso(comparison),
                "changed_short_flags": sum(
                    a != b for a, b in zip(causal, future, strict=True)
                ),
                "week_lines": week_lines,
            }
        )
    marks = prices(
        scratch,
        receipts,
        symbol,
        ("2023-12", "2024-01"),
        "15m",
        "markPriceKlines",
        cached_names=True,
    )
    accounting = account_witness(
        scratch, receipts, symbol, first_stamp, entry, marks, end
    )
    return {
        "market": symbol,
        "bars": len(chart),
        "base_rows": len(ticks),
        "entry": {
            "utc": iso(first_stamp),
            "side": "short",
            "price_usdt": str(entry),
            "qty": 1,
        },
        "closed_lots": 0,
        "open_lots": 1,
        "terminal_chart_ohlcv": [str(v) for v in chart[-1][1:]],
        "causal_controls": timing,
        "reconstructed_mark_accounting": accounting,
        "market_receipts": receipts,
    }, chart


def main(baseline, reports, scratch, daily_path, quarter_path, output):
    original = checked(scratch / "5252-source.md", SOURCE)
    checked(scratch / "5252-1.png", IMAGE)
    data = json.loads(checked(baseline, BASELINE))
    pending = next(row for row in data["disposition"] if row["id"] == 5252)
    assert pending["status"].startswith("Pending")
    assert pending["pinned_document_sha256"] == SOURCE
    prior = json.loads(checked(reports / "fmz-round31-5252-evidence.json", PRIOR))
    assert [
        (row["market"], row["changed_short_flags"]) for row in prior["evidence"]
    ] == [("BTCUSDT", 41), ("ETHUSDT", 100)]
    assert all(
        line in original
        for line in (
            b"//@version=2",
            b"useRes1 = true",
            b"off   = 0",
            b"off2    = 0",
            b"request.security(syminfo.tickerid",
            b'timeframe.period=="240" ? "W"',
            b"n=1",
            b"n2ma=2*wma(close,round(n/2))",
            b"shortCond    = (ma_short < ma_long)",
            b'from_entry = "Bearish Trend", when = longCond',
            b'from_entry = "Bull Trend", when = shortCond',
            b"start: 2024-01-01 00:00:00",
            b"end: 2024-01-24 23:59:59",
        )
    )
    assert original.count(b"delayOffset") == 1
    start = ts("2024-01-01T00:00:00+08:00")
    end = ts("2024-01-25T00:00:00+08:00")
    btc, chart = data_for_scope(
        scratch, daily_path, quarter_path, "BTCUSDT", start, end
    )
    eth, _ = data_for_scope(scratch, daily_path, quarter_path, "ETHUSDT", start, end)
    assert btc["entry"]["utc"] == "2023-12-31T20:00:00+00:00"
    assert btc["entry"]["price_usdt"] == "42659.80"
    assert chart[-1][0] == ts("2024-01-24T12:00:00+00:00")
    assert chart[-1][1:] == tuple(
        map(D, ("40195.1", "40287.8", "39754.4", "40046.7", "62130.902"))
    )
    observed_entry = D("42659.8")
    observed_fee = D("4.26598")
    observed_margin = D("4265.98")
    prior_daily_timestamp = ts("2024-01-23T16:00:00+00:00")
    prior_daily_mark = next(r[1] for r in chart if r[0] == prior_daily_timestamp)
    assert (
        observed_entry * FEE
        == observed_fee
        == D(btc["reconstructed_mark_accounting"]["open_fee_usdt"])
    )
    assert observed_entry / 10 == observed_margin
    assert observed_entry - prior_daily_mark == D("3462.3")
    return_funding = D(btc["reconstructed_mark_accounting"]["open_hold_funding_usdt"])
    free_cash = CAPITAL - observed_margin - observed_fee + return_funding
    assert D("46130.1") <= free_cash < D("46130.2")
    report = {
        "source": pending["source"],
        "source_sha256": SOURCE,
        "baseline_coverage_sha256": BASELINE,
        "prior_round31_sha256": PRIOR,
        "publisher": PUBLISHER,
        "publisher_image": ASSET,
        "publisher_image_sha256": IMAGE,
        "period": {"start_utc": iso(start), "cutoff_utc_exclusive": iso(end)},
        "publisher_verification": {
            "printed_trade_events": 1,
            "ended_short": True,
            "gross_realized_usdt": "0",
            "entry_fee_usdt": str(observed_fee),
            "margin_usdt": str(observed_margin),
            "unrealized_at_prior_day_boundary_usdt": "3462.3",
            "prior_day_boundary_utc": iso(prior_daily_timestamp),
            "prior_day_boundary_trade_open_usdt": str(prior_daily_mark),
            "published_ending_free_usdt": "46130.1",
            "reconstructed_ending_free_usdt": str(free_cash),
            "displayed_estimated_return_usdt": "3850.4570048179958",
            "displayed_drawdown_pct": "8.002",
            "reported_terminal_volume_btc": "62130.79",
            "archived_minus_reported_volume_btc": str(chart[-1][5] - D("62130.79")),
        },
        "btc_verified_scope": btc,
        "eth_unverified_execution_control": eth,
        "scope_notes": [
            "The archived UTC+8 start admits Dec31 16:00 and 20:00 UTC chart candles missing in the prior UTC-only replay. The published one-tick-below-open fill, margin, exact historical P&L mark and fee align with the confirmed-week variant.",
            "The first available confirmed week is bearish; the future-read control sees a bullish unfinished week and cannot place this opening short. This verifies a narrow saved BTC execution, without generalizing that the mixed v2/v5 source always has causal semantics.",
            "Pine Compat tests the literal zero Hull length as inert and both price-less exit calls as inert. The BTC publisher confirms one opening fill with no closes. No held-position release or ETH-host execution is inferred.",
            "Public mark and funding accounting are a separate standard reconstruction. The result row records settled cash only; held-position fees, funding, marked drawdown and publisher estimates remain separate. No terminal liquidation is applied.",
        ],
        "references": [
            PUBLISHER,
            ASSET,
            "https://www.fmz.com/doc/9293",
            "https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
            "https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/#lookahead",
        ],
        "coverage": [
            [
                5252,
                "Tested · publisher-verified BTC confirmed-week opening",
                "Checksummed exact-window causal BTC replay confirms the publisher's sole 1 BTC short, its fee and carry; zero lots closed. ETH position path remains a control without native execution confirmation.",
            ]
        ],
        "results": [
            {
                "id": 5252,
                "market": "Binance BTCUSDT USD-M perpetual",
                "quote_currency": "USDT",
                "period": "2023-12-31 16:00 – 2024-01-24 16:00 UTC",
                "interval": "4h chart, 15m base, confirmed weekly filter",
                "group": "Original FMZ saved Pine / publisher-verified BTC open-only scope",
                "exit": "No closure; one short remains open",
                "gross": 0,
                "fees": 0,
                "after_fees": 0,
                "net": 0,
                "execution": 0,
                "funding": 0,
                "gross_dd": 0,
                "fee_dd": 0,
                "net_dd": 0,
                "net_dd_pct": 0,
                "gross_wins": 0,
                "fee_wins": 0,
                "net_wins": 0,
                "trades": 0,
                "unsettled": 1,
            }
        ],
    }
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
