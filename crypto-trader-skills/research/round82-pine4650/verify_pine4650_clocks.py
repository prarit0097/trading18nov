from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile


DOC_SHA = "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
PINE_SHA = "251454afa869ffeab91e75dba7531cbca2d5e076a16a755c527c1ce89a2acdf2"
CHART_SHA = "344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae"
RELEASE = "fmz-native-round82-4650-pine-order-clock-evidence.json"
ARCHIVE = "https://data.binance.vision/data/futures/um"
DAY = datetime(2023, 2, 9, tzinfo=UTC)
HOUR = 3_600_000
HASHES = {
    "BTCUSDT-1h-2023-02.zip": "1ace9802f4da961db025a7b76a6171ef2c516c5307e5dee24267182f059110e0",
    "ETHUSDT-1h-2023-02.zip": "f01571f2420b9eb6486e69b884fe1572abfa59bc226c4003c9d78735c559acc5",
    "BTCUSDT-aggTrades-2023-02-09.zip": "2d0f06dafc3594a470b782d812c18b9ecfa8d90b7ea7cf1b1056dc509884e465",
    "ETHUSDT-aggTrades-2023-02-09.zip": "5e783b5320094800f21479085039b6eb5c9be1635f28e4aa1feb444006b381dc",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def ms(day):
    return int(day.timestamp() * 1_000)


def stamp(value):
    return datetime.fromtimestamp(value / 1_000, UTC).isoformat(timespec="milliseconds")


def rows(path):
    with ZipFile(path) as z:
        assert len(z.namelist()) == 1
        with z.open(z.namelist()[0]) as body:
            yield from csv.DictReader(TextIOWrapper(body))


def source(folder):
    assert digest(folder / "4650.md") == DOC_SHA
    assert digest(folder / "publisher-2023.pine") == PINE_SHA
    assert digest(folder / "publisher.png") == CHART_SHA
    md = (folder / "4650.md").read_text("utf8")
    pin = re.search(r"``` pinescript\n(.*?)\n```", md, re.S).group(1)
    captured = (folder / "publisher-2023.pine").read_text("utf8")
    canonical = lambda v: "\n".join(line.rstrip() for line in v.splitlines()).strip()
    assert canonical(pin) == canonical(captured)
    assert 'period: 1d\nbasePeriod: 1h\nexchanges: [{"eid":"Futures_Binance","currency":"BTC_USDT"}]' in pin
    assert "\nargs:" not in pin
    assert 'default_qty_type = strategy.percent_of_equity, default_qty_value = 100, pyramiding = 0' in pin
    assert 'sma(ohlc4, 3)' in pin
    assert 'lo = input(-5.0,' in pin and 'tp = input(5.0,' in pin and 'sl = input(2.0,' in pin
    assert 'strategy.entry("Long", strategy.long, limit = long)' in pin
    assert 'strategy.entry("Take", strategy.short, 0, limit = avg + ((avg / 100) * tp))' in pin
    assert 'strategy.entry("Stop", strategy.short, 0, stop = avg - ((avg / 100) * sl))' in pin
    assert re.search(r'if strategy.position_size == 0\s+strategy.cancel\("Take"\)\s+strategy.cancel\("Stop"\)', pin)
    assert 'strategy.exit(' not in pin and 'strategy.close(' not in pin and 'close_all(' not in pin
    assert pin.count("offset = 1, color = ") == 3
    return {"catalogue_document_sha256": DOC_SHA, "captured_2023_pine_sha256": PINE_SHA,
            "normalized_pine_equivalent": True, "declared_strategy": "Pine v4",
            "embedded_run_mode_override": None, "positive_short_quantity": None,
            "supplied_exit_quantity": {"Take": 0, "Stop": 0}, "plot_forward_bar_offset": 1}


def hourly_context(folder, pair):
    all_rows = list(rows(folder / f"{pair}-1h-2023-02.zip"))
    assert [int(r["open_time"]) for r in all_rows] == list(
        range(ms(datetime(2023, 2, 1, tzinfo=UTC)), ms(datetime(2023, 3, 1, tzinfo=UTC)), HOUR)
    )
    pre = []
    for days in (3, 2, 1):
        start = DAY - timedelta(days=days)
        block = [r for r in all_rows if ms(start) <= int(r["open_time"]) < ms(start) + HOUR * 24]
        assert len(block) == 24
        pre.append([D(block[0]["open"]), max(D(r["high"]) for r in block),
                    min(D(r["low"]) for r in block), D(block[-1]["close"])])
    return pre


def event(row, limit):
    return {"aggregate_trade_id": int(row["agg_trade_id"]),
            "utc": stamp(int(row["transact_time"])), "market_price": row["price"],
            "printed_qty_base": row["quantity"], "predecision_limit": str(limit),
            "seller_aggressor": row["is_buyer_maker"].lower() == "true"}


def market(folder, pair):
    prev = hourly_context(folder, pair)
    fixed_limit = sum(map(sum, prev)) * D(".95") / 12
    prev2 = sum(map(sum, prev[1:]))
    fixed, moving = None, None
    open_px, hi, lo, prev_px = None, None, None, None
    running, closest = None, None
    last_ts, last_id = 0, 0
    count, repeated_time = 0, 0
    start, end = ms(DAY), ms(DAY + timedelta(days=1))
    for row in rows(folder / f"{pair}-aggTrades-2023-02-09.zip"):
        time = int(row["transact_time"])
        agg_id = int(row["agg_trade_id"])
        assert start <= time < end and time >= last_ts and agg_id > last_id
        repeated_time += time == last_ts
        sell = row["is_buyer_maker"].lower() == "true"
        p = D(row["price"])
        if sell and fixed is None and p < fixed_limit:
            fixed = event(row, fixed_limit)
        if sell and running is not None:
            gap = p - running
            if closest is None or gap < closest[0]:
                closest = (gap, event(row, running))
            if moving is None and gap < 0:
                moving = event(row, running)
                moving["previous_aggregate_trade_id"] = last_id
                moving["previous_aggregate_time_utc"] = stamp(last_ts)
                moving["partial_day_ohlc_before_print"] = list(map(str, (open_px, hi, lo, prev_px)))
        # Freeze each threshold before testing the later event. Process equal-time trades in aggregate-id order.
        if open_px is None:
            open_px, hi, lo = p, p, p
        else:
            hi, lo = max(hi, p), min(lo, p)
        prev_px = p
        running = (prev2 + open_px + hi + lo + prev_px) * D(".95") / 12
        last_ts, last_id = time, agg_id
        count += 1
    assert fixed and closest
    assert (moving is None) == (closest[0] >= 0)
    if moving is not None:
        assert moving["previous_aggregate_trade_id"] < moving["aggregate_trade_id"]
        assert D(moving["market_price"]) < D(moving["predecision_limit"])
    return {"pair": pair, "day": DAY.date().isoformat(), "raw_trade_count": count,
            "same_millisecond_successors": repeated_time,
            "prior_three_utc_daily_ohlc": [list(map(str, e)) for e in prev],
            "fixed_closed_day_threshold": str(fixed_limit),
            "first_seller_aggressor_print_below_fixed_threshold": fixed,
            "first_seller_aggressor_print_below_rolling_intraday_threshold": moving,
            "minimum_seller_aggressor_price_minus_rolling_threshold": {"gap": str(closest[0]), "trade": closest[1]}}


def adapter(folder):
    receipt = json.loads((folder / "adapter-zero-receipt.json").read_bytes())
    assert receipt["source_normalized_sha256"] == "09ac6197d66085f86f51b05ecbac61ec4fa6a3c15d5eb215a8c7dd5f35c196dc"
    assert sha256((folder / "fmz-native-current.js").read_text("utf8").encode()).hexdigest() == receipt["source_normalized_sha256"]
    assert len(receipt["cases"]) == 16
    zeros = [c for c in receipt["cases"] if c["quantity"] == 0]
    assert len(zeros) == 8 and all(not c["issued"] and c["initial"] == c["ending"] for c in zeros)
    positives = [c for c in receipt["cases"] if c["quantity"] > 0 and not c["error"]]
    assert len(positives) == 6 and all(len(c["issued"]) == 1 for c in positives)
    return {"source_normalized_sha256": receipt["source_normalized_sha256"], "cases": 16,
            "direct_zero_cases_no_order": len(zeros), "positive_successful_order_controls": len(positives),
            "other_controls": "Direct OpenShort with an opposite position rejects before venue placement.",
            "boundary": "2026 lower-level adapter mock. A prior 2023 Pine planner could have passed a separately expanded quantity to CloseLong or OpenShort. This adapter result cannot identify how the planner interpreted literal zero."}


def chart():
    closeout, open_pnl, commission = map(D, ("-9606.009416", "-9767.301", "198.304677033"))
    estimated = D("-18640.641016474")
    equity = D("50000")
    assert (100 * estimated / equity).quantize(D(".001")) == D("-37.281")
    return {"sha256": CHART_SHA, "provenance": "Manual transcription from the author's 2023 published screenshot.",
            "initial_usdt": str(equity), "trade_count_field": 59,
            "closed_pnl_display_usdt": str(closeout), "open_pnl_display_usdt": str(open_pnl),
            "commission_display_usdt": str(commission), "estimated_return_display_usdt": str(estimated),
            "marked_return_pct_display": "-37.281", "marked_drawdown_pct_display": "38.862",
            "visible_terminal_short": True,
            "reconciliation": {"estimated_minus_closed_minus_open": str(estimated - closeout - open_pnl),
                               "estimated_minus_closed_minus_open_plus_commission": str(estimated - closeout - open_pnl + commission),
                               "limits": "Residual arithmetic only. The screenshot does not provide enough accounting detail to assign the residual to funding, fee inclusion or another mark or simulator adjustment."}}


def manifest(folder):
    data = []
    for name, expected in HASHES.items():
        assert digest(folder / name) == expected
        symbol, dtype, *_ = name.split("-")
        if dtype == "1h":
            url = f"{ARCHIVE}/monthly/klines/{symbol}/1h/{name}"
        else:
            url = f"{ARCHIVE}/daily/aggTrades/{symbol}/{name}"
        if symbol == "ETHUSDT" and dtype == "aggTrades":
            h, f = (folder / (name + ".CHECKSUM")).read_text().split()
            assert h == expected and f == name
        data.append({"file": name, "archive_url": url, "sha256": expected, "checksum_url": url + ".CHECKSUM"})
    return data


def report(folder):
    return {
        "strategy_id": 4650,
        "coverage": [[4650, "Pending · original zero-qty planner and marked screenshot unresolved",
            "Exact 2023 Pine source and current adapter controls reconcile. Official BTC/ETH signed prints show clock-dependent price eligibility under documented FMZ model interpretations. Both authored protective orders supply literal zero; published native screenshot shows a residual short no direct-zero or close-only model can create from flat. Dated compiler plan, fills, fees and complete settlement remain unverified."]],
        "results": [],
        "sources": {
            "publisher": "https://www.fmz.com/strategy/431665",
            "2023_archive": "https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665",
            "publisher_chart": "https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png",
            "fmz_2022_tutorial": "https://www.fmz.com/bbs-topic/9390",
            "fmz_documented_execution_modes_and_entry": "https://www.fmz.com/doc/9293",
            "pine_v4_reference_reversal_semantics": "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
            "fmz_adapter": "https://www.fmz.com/strategy/358374",
            "fmz_local_limitations": "https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine",
            "binance_public_data": "https://github.com/binance/binance-public-data/",
        },
        "futures_archive_manifest": manifest(folder), "source_audit": source(folder),
        "clock_rule": {
            "fixed": "Prior three completed UTC 1d OHLC4 values and a 5% discount. A time-ordered sell aggressor print strictly lower is a price eligibility witness.",
            "rolling": "Prior two completed UTC 1d OHLC4 values, plus the current day OHLC4 known before the candidate in aggregate trade sequence. This is an exploratory causal real-time clock consistent with descriptive model semantics, with no claim of exact original FMZ feed or call order.",
            "limits": "The author selected BTC_USDT on Binance USD-M. ETH is a market-data comparison using the same formula. Neither source clock nor public prices prove order placement before a print, available depth, position state, fees or a closing fill. The published basePeriod 1h combination does not assert real full-tick processing.",
            "book_probe": "Official historic BTCUSDT daily bookTicker and bookDepth archive locations for 2023-02-09 returned 404.",
        },
        "qualification": {
            "current_docs": "The optional entry quantity defaults to NaN when omitted. FMZ documents close-before-reversal for an eligible plan and different timing modes. TradingView v4 also describes reversal when an opposite order has been generated. Neither document specifies whether a numeric zero is eligible or converted by the 2023 FMZ planner.",
            "missing_source": "An authenticated date-appropriate Pine planner and order trace or equivalent author order ledger. The current published low-level adapter and archived source do not provide that earlier planner.",
            "why_terminal_short_matters": "Starting flat, a pure zero reject can only remain in or keep opening the Long direction. A zero close-only branch may close longs but cannot create a short. Unspecified default substitution or injected sizing would be separate unsupported hypotheses.",
        },
        "lower_adapter": adapter(folder),
        "market_clock_observations": [market(folder, p) for p in ("BTCUSDT", "ETHUSDT")],
        "publisher_chart_unscored": chart(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    release = report(args.folder)
    output = args.folder / RELEASE
    blob = (json.dumps(release, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf8")
    if args.write:
        output.write_bytes(blob)
    else:
        assert output.read_bytes() == blob
    print("Verified genuine original source, signed BTC and ETH clocks, and 16 isolated adapter cases.")
    print(sha256(blob).hexdigest())
