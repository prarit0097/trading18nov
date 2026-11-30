"""Verify the #4098 publisher receipt and its terminal bar without assigning results."""

import csv
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

PUBLISHER = "https://www.fmz.com/strategy/439199"
IMAGE_URL = "https://www.fmz.com/upload/asset/16b784a24e2c97c28cb.png"
IMAGE_SHA = "586c21078204827e0fab72cb539a3f0eef997fd52b4e88711a7c4897443c15e5"
SOURCE_SHA = "b9b1c66d19c4c6b6eb8b8cf98a07db7cfdcecc018611dd2ceeac140cb05a1dfc"
BASELINE_SHA = "80234a3436935bf0f3f4005325b5e3086a3159e58b147f989b53e7b4de598e6d"
CODE_PROBE_SHA = "6ca43ffb7122c7bdc0009847d7a0277051fd1be7f0d6d3415070ff2a7bd946a4"
ARCHIVE_URL = "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT"
EXPECTED = tuple(map(D, ("42515", "43333", "42050", "43251.7")))
PUBLISHER_VOLUME = D("195984.46")
ARCHIVE_VOLUME = D("195984.535")
START = 1705363200000
END = 1705420800000
INTERVALS = {
    "1h": (3600000, "bf673f3d10804a951e8bac56dd2473486f113025971d43ebe5258ec40f9bfeb3"),
    "15m": (900000, "76953983fcd4cc35ac181c4a1c69d28cbb4ef8b983021aac84a111ea4e82ef69"),
    "1m": (60000, "21eeac04a76a7a35b10467e5e752fb2f8cff77cdeb57df6b50a23ce8d69bb190"),
}


def analyze_archive(path, cadence):
    step, expected_digest = INTERVALS[cadence]
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == expected_digest
    assert path.with_suffix(".zip.CHECKSUM").read_text().split() == [digest, path.name]
    with ZipFile(path) as zipped:
        [member] = zipped.namelist()
        rows = [
            (int(row[0]), *map(D, row[1:6]))
            for row in csv.reader(zipped.read(member).decode().splitlines())
            if row[0].isdigit()
        ]
    assert [row[0] for row in rows] == list(range(1704067200000, 1706745600000, step))
    max_count = 24 * 3600000 // step
    matches = []
    for index, (timestamp, opening, _, _, _, _) in enumerate(rows):
        if opening != EXPECTED[0]:
            continue
        high = low = opening
        volume = D(0)
        for partial in rows[index : index + max_count]:
            end_bar, _, bar_high, bar_low, close, bar_volume = partial
            high = max(high, bar_high)
            low = min(low, bar_low)
            volume += bar_volume
            if high > EXPECTED[1] or low < EXPECTED[2]:
                break
            if (opening, high, low, close) == EXPECTED:
                matches.append((timestamp, end_bar + step, volume))
    correct = (START, END, ARCHIVE_VOLUME)
    assert correct in matches
    return {
        "url": f"{ARCHIVE_URL}/{cadence}/{path.name}",
        "sha256": digest,
        "month_bars": len(rows),
        "matched_bar_count": (END - START) // step,
        "distinct_ohlc_matches_in_month": len(matches),
        "distinct_ohlc_and_volume_matches_in_month": sum(
            volume == ARCHIVE_VOLUME for _, _, volume in matches
        ),
    }


def main(source, image, baseline, probe, hour, quarter, minute, output):
    raw = source.read_bytes()
    assert sha256(raw).hexdigest() == SOURCE_SHA
    assert sha256(image.read_bytes()).hexdigest() == IMAGE_SHA
    assert sha256(baseline.read_bytes()).hexdigest() == BASELINE_SHA
    assert sha256(probe.read_bytes()).hexdigest() == CODE_PROBE_SHA
    archive = next(
        row
        for row in json.loads(baseline.read_bytes())["disposition"]
        if row["id"] == 4098
    )
    assert archive["status"].startswith("Pending")
    assert archive["pinned_document_sha256"] == SOURCE_SHA
    assert b"//@version=3" in raw and b"request.security(" in raw
    assert b"buy==1" in raw and b'strategy.entry("Long", 1, when=longCondition)' in raw
    assert b'orderType = "LongsOnly"' in raw
    assert b"end: 2024-01-17 00:00:00" in raw and b"basePeriod: 1h" in raw
    assert b'strategy.close("Long", when=longClose )' in raw
    diagnostic = json.loads(probe.read_bytes())["diagnostic_fixtures"]
    assert diagnostic["lex-v3-exact-comparison"]["counts"] == {"E_OPERATOR_TYPE": 1}
    assert diagnostic["lex-v5-exact-comparison"]["fixture_orders"] == 1
    start = datetime.fromtimestamp(START / 1000, UTC)
    end = datetime.fromtimestamp(END / 1000, UTC)
    assert datetime.fromisoformat("2024-01-17T00:00:00+08:00") == end
    archives = {
        cadence: analyze_archive(path, cadence)
        for cadence, path in (("1h", hour), ("15m", quarter), ("1m", minute))
    }
    assert archives["1h"]["distinct_ohlc_matches_in_month"] == 1
    status = "Pending · FMZ #4098 order and configuration provenance"
    reason = (
        "The publisher's hosted BTC run printed 218 fill events and visible 1 BTC longs. "
        "Three Binance data granularities independently identify its terminal partial candle. "
        "The public artifact lacks an order ledger, confirmed active strategy parameters, "
        "and pinned runner or matching semantics for faithful BTC/ETH replay."
    )
    evidence = {
        "source": archive["source"],
        "source_sha256": SOURCE_SHA,
        "baseline_coverage_sha256": BASELINE_SHA,
        "prior_compiler_diagnostic_report_sha256": CODE_PROBE_SHA,
        "publisher": PUBLISHER,
        "author_image": IMAGE_URL,
        "author_image_sha256": IMAGE_SHA,
        "publisher_receipt_transcription": {
            "venue": "Binance USD-M BTCUSDT perpetual",
            "chart_period": "1d",
            "completion_pct": "100.0",
            "visible_orders": ["Long 1", "Close"],
            "printed_trade_events": 218,
            "initial_capital_usdt": "50000",
            "closeout_profit_usdt": "13626.282",
            "position_profit_usdt": "0",
            "commission_usdt": "651.76331",
            "estimated_profit_usdt": "11860.637448914",
            "drawdown_pct": "10.996",
            "terminal_margin_usdt": "0",
            "start_display_clock": "2023-01-11 00:00:00",
            "terminal_asset_update_display_clock": "2024-01-16 08:00:02",
        },
        "terminal_candle": {
            "verified_open_time_utc": start.isoformat(),
            "verified_cutoff_utc_exclusive": end.isoformat(),
            "matching_saved_end_display_clock": "2024-01-17 00:00:00 UTC+08:00",
            "open_high_low_close": list(map(str, EXPECTED)),
            "publisher_volume_btc": str(PUBLISHER_VOLUME),
            "archive_volume_btc": str(ARCHIVE_VOLUME),
            "archive_minus_publisher_btc": str(ARCHIVE_VOLUME - PUBLISHER_VOLUME),
            "clock_scope": "UTC+8 is an inference for the saved end and display alignment.",
            "archives": archives,
        },
        "remaining_dependencies": [
            "The campaign-local pure Pine v3 rejection cannot describe the author's active hosted BTC run.",
            "The hosted screenshot contains aggregate P&L and partial plot markers. The complete matched fills, active input snapshot, hosted runtime version, fee/funding accounting, and fill timing remain unrecovered.",
            "FMZ documents that base-bar observations and spread/slippage depend on configured backtest mode. Exact mode and historical engine behavior are unproven for this saved run.",
            "BTC win rate and every ETH performance metric remain without publisher order-level evidence or validated replay.",
        ],
        "references": [
            PUBLISHER,
            IMAGE_URL,
            "https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving",
            "https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
        ],
        "coverage": [[4098, status, reason]],
        "results": [],
    }
    output.write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
