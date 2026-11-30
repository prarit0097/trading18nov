"""Verify publisher runs for #5211 and #5530 without assigning backtest scores."""

import csv
import itertools
import json
import math
import sys
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

HOUR = 3_600_000
DAY = 24 * HOUR
ARCHIVE_ROOT = "https://data.binance.vision/data/futures/um/monthly/klines"
FMZ_SETTINGS = "https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving"
FMZ_MATCHING = "https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching"
DOC = "https://www.fmz.com/doc/9293"
BASELINE_SHA = "b543166d95c4efd6106b7e6974808111e6bc0ecbd57f3744f470bfa3c7184793"
SOURCE_5211 = "87d1baaa9640ed7295e3f287e91ecd6f8e2ef5d478016dea22f7411285f37f6d"
SOURCE_5530 = "5c125dea008e6af98abbb053d77d3da81f93e9ba5ff5a6492a7816e2455d522a"
PRIOR_5211 = "bf52d6b719961897778845586a30161423de5d4a7032635f51ae8c857357627d"
PRIOR_5530 = "74d03d795f3879fb8087338689ca54b46f83b45ce4d75c937bad6f241aa67700"
IMAGE_5211 = "240e9b42928c0d6d0ff6625f373a4184b1f3c35ec3d0d45db9b953b7408875ed"
IMAGE_5530 = "20a7a47679fae66bc5de54f6d45308231b4acd32d92d4f3a659a9255a8fd5653"


def attested(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest
    return raw


def timestamp(text):
    return int(datetime.fromisoformat(text).astimezone(UTC).timestamp() * 1000)


def datetime_utc(stamp):
    return datetime.fromtimestamp(stamp / 1000, UTC)


def read_archive(path, symbol, interval):
    digest = sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix(".zip.CHECKSUM").read_text().split() == [digest, path.name]
    step = HOUR if interval == "1h" else 300_000
    with ZipFile(path) as zipped:
        [member] = zipped.namelist()
        data = [
            (int(row[0]), *map(D, row[1:6]))
            for row in csv.reader(zipped.read(member).decode().splitlines())
            if row[0].isdigit()
        ]
    assert [r[0] for r in data] == list(range(data[0][0], data[-1][0] + step, step))
    return data, {
        "archive": f"{ARCHIVE_ROOT}/{symbol}/{interval}/{path.name}",
        "sha256": digest,
    }


def unique_terminal(source, fast, month, start, end, reported, volume):
    result = {}
    for cadence, folder in (("1h", source), ("5m", fast)):
        rows, receipt = read_archive(
            folder / f"BTCUSDT-{cadence}-{month}.zip", "BTCUSDT", cadence
        )
        step = HOUR if cadence == "1h" else 300_000
        expected = tuple(map(D, reported))
        matches = []
        for offset, (stamp, opening, _, _, _, _) in enumerate(rows):
            if opening != expected[0]:
                continue
            high = low = opening
            size = D(0)
            for t, _, h, low_price, close, qty in rows[offset : offset + DAY // step]:
                high, low, size = max(high, h), min(low, low_price), size + qty
                if high > expected[1] or low < expected[2]:
                    break
                if (opening, high, low, close) == expected:
                    matches.append((stamp, t + step, size))
        assert matches == [(start, end, D(volume))]
        result[cadence] = dict(receipt, matching_child_bars=(end - start) // step)
    return result


def wilder_rsi(values, period):
    changes = [float(b - a) for a, b in itertools.pairwise(values)]
    gain = math.fsum(max(change, 0) for change in changes[:period]) / period
    loss = math.fsum(max(-change, 0) for change in changes[:period]) / period
    output = [None] * period
    for change in [None, *changes[period:]]:
        if change is not None:
            gain += (max(change, 0) - gain) / period
            loss += (max(-change, 0) - loss) / period
        output.append(100 if loss == 0 else 100 - 100 / (1 + gain / loss))
    assert len(output) == len(values)
    return output


def replay_signals(daily, boolean_numeric):
    values = [
        None if result is None else math.tanh(10 * (result - 50))
        for result in wilder_rsi([row[2] for row in daily], 5)
    ]

    def comparator(value):
        return (
            1.0
            if boolean_numeric and value < -0.8
            else 0.0
            if boolean_numeric
            else -0.8
        )

    orders = []
    prior_side = 0
    for (today, tomorrow), (prior, current) in zip(
        itertools.pairwise(daily), zip([None, *values], values), strict=False
    ):
        if prior is None or current is None:
            continue
        if current > 0.8 and prior <= 0.8:
            side = 1
        elif current < comparator(current) and prior >= comparator(prior):
            side = -1
        else:
            continue
        if side != prior_side:
            assert tomorrow[0] == today[0] + DAY
            orders.append((tomorrow[0], side, tomorrow[1]))
            prior_side = side
    return orders


def case_5530(source, start, end, prior):
    receipts = []
    cases = {}
    months = ("2022-11", "2022-12", *(f"2023-{x:02d}" for x in range(1, 12)))
    for symbol in ("BTCUSDT", "ETHUSDT"):
        hours = []
        for month in months:
            rows, receipt = read_archive(
                source / f"{symbol}-1h-{month}.zip", symbol, "1h"
            )
            hours.extend(row for row in rows if start <= row[0] < end)
            receipts.append(receipt)
        assert [row[0] for row in hours] == list(range(start, end, HOUR))
        daily = []
        for stamp in range(start // DAY * DAY, end, DAY):
            chunk = hours[
                max(0, (stamp - start) // HOUR) : (stamp + DAY - start) // HOUR
            ]
            daily.append((stamp, chunk[0][1], chunk[-1][4]))
        first_complete, partial = daily[1:], daily
        source_outcomes = {}
        for seed, group in (
            ("first_complete_bar", first_complete),
            ("include_initial_stub", partial),
        ):
            for mode, convert in (
                ("1_0_boolean_diagnostic", True),
                ("negative_0_8_diagnostic", False),
            ):
                found = replay_signals(group, convert)
                source_outcomes[seed, mode] = found
        first, second = (
            source_outcomes["first_complete_bar", mode]
            for mode in ("1_0_boolean_diagnostic", "negative_0_8_diagnostic")
        )
        if symbol == "BTCUSDT":
            assert first == second
            assert first[-1][:2] == (timestamp("2023-11-18T00:00:00+00:00"), 1)
            assert first[-1][2] == D("36621.9")
        else:
            assert first != second
        cases[symbol] = {
            mode: {
                "directional_entries": len(history),
                "entry_and_reversal_fill_legs": 2 * len(history) - 1,
                "last_fill_daily_open": str(history[-1][2]),
                "last_fill_open_utc": datetime_utc(history[-1][0]).isoformat(),
                "last_side": "long" if history[-1][1] == 1 else "short",
            }
            for (seed, label), history in source_outcomes.items()
            for mode in [f"{seed}/{label}"]
        }
    assert all(
        cases["BTCUSDT"][f"{seed}/{policy}"]["entry_and_reversal_fill_legs"] == 135
        for seed in ("first_complete_bar", "include_initial_stub")
        for policy in ("1_0_boolean_diagnostic", "negative_0_8_diagnostic")
    )
    assert prior["markets"][1]["diagnostic_sell_gate_differences"] == [
        [19, "2022-12-03", 1, 0]
    ]
    return cases, receipts


def main(baseline, documents, images, ref, source, fast, output):
    data = json.loads(attested(baseline, BASELINE_SHA))
    status = {
        row["id"]: row for row in data["disposition"] if row["id"] in (5211, 5530)
    }
    doc1 = attested(documents / "source-5211.md", SOURCE_5211)
    doc2 = attested(documents / "source-5530.md", SOURCE_5530)
    assert status[5211]["pinned_document_sha256"] == SOURCE_5211
    assert status[5530]["pinned_document_sha256"] == SOURCE_5530
    assert all(v["status"].startswith("Pending") for v in status.values())
    assert b"commission_value=0.07" in doc1 and b"default_qty_value = 100" in doc1
    assert b'strategy.exit("Trail stop"' in doc1 and b"qty_percent=long_tp1_qty" in doc1
    assert b"crossunder(v,b)" in doc2 and b"b=v<-0.8" in doc2
    assert all(b"basePeriod: 1h" in item for item in (doc1, doc2))
    assert b"end: 2023-12-21 00:00:00" in doc1 and b"end: 2023-11-20 00:00:00" in doc2
    attested(images / "5211-0.png", IMAGE_5211)
    attested(images / "5530-0.png", IMAGE_5530)
    prior1 = json.loads(attested(ref / "fmz-round46-5211-amendments.json", PRIOR_5211))
    prior2 = json.loads(attested(ref / "fmz-round40-5530-evidence.json", PRIOR_5530))
    btc1 = next(row for row in prior1["cases"] if row["market"] == "BTCUSDT")
    assert all(
        len(p["entries"]) + len(p["exit_events"]) == 6
        for p in btc1["policies"].values()
    )
    rows = {}
    for ident, day, local_end, price, published_volume, archived_volume, settings in (
        (
            5211,
            "2023-12-20",
            "2023-12-21",
            ("42298.2", "44384.6", "42218.3", "44079"),
            "242243.55",
            "242243.631",
            ("436221", "1efde492e2934cff8e9", IMAGE_5211, SOURCE_5211, PRIOR_5211),
        ),
        (
            5530,
            "2023-11-19",
            "2023-11-20",
            ("36580.9", "36720.9", "36380", "36575.1"),
            "67761.32",
            "67761.394",
            ("432783", "16880deee5b6151bec0", IMAGE_5530, SOURCE_5530, PRIOR_5530),
        ),
    ):
        start = timestamp(f"{day}T00:00:00+00:00")
        end = timestamp(f"{local_end}T00:00:00+08:00")
        assert end - start == 16 * HOUR
        page, asset, image_sha, source_sha, prior_sha = settings
        archives = unique_terminal(
            source, fast, day[:7], start, end, price, archived_volume
        )
        rows[ident] = {
            "source": status[ident]["source"],
            "source_sha256": source_sha,
            "prior_report_sha256": prior_sha,
            "publisher": f"https://www.fmz.com/strategy/{page}",
            "publisher_image": f"https://www.fmz.com/upload/asset/{asset}.png",
            "publisher_image_sha256": image_sha,
            "terminal_bar": {
                "ohlc": price,
                "start_utc": datetime_utc(start).isoformat(),
                "exclusive_cutoff_utc": datetime_utc(end).isoformat(),
                "published_volume_btc": published_volume,
                "archived_volume_btc": archived_volume,
                "archive_minus_published_volume_btc": str(
                    D(archived_volume) - D(published_volume)
                ),
                "independently_matching_aggregations": archives,
            },
        }
    fee_bound = D("1.883") * D(20000) * D("0.0007")
    assert fee_bound == D("26.362") > D("20.714466908")
    rows[5211]["publisher_receipt"] = {
        "market": "Binance USD-M BTCUSDT perpetual",
        "initial_capital_usdt": "50000",
        "printed_trade_events": 4,
        "visible_entry_units": ["1.883", "1.919"],
        "visible_close_count": 2,
        "terminal_margin_usdt": "0",
        "closeout_profit_usdt": "3743.359936",
        "commission_usdt": "20.714466908",
        "estimated_returns_usdt": "3725.6783411279976",
        "maximum_drawdown_pct": "0.000",
    }
    rows[5211]["discriminating_checks"] = {
        "prior_BTC_split_reservation_fill_legs": 6,
        "fee_floor_usdt_with_1_883_btc_and_20000_usdt_price_at_archived_rate": str(
            fee_bound
        ),
        "fee_floor_basis": (
            "The visible first BTC entry glyph is around 26,500 USDT. The deliberately "
            "lower 20,000 level bounds the fee for just that entry at the source's 0.07%."
        ),
        "remaining": (
            "The publisher chart displays two close markers and an ending flat account. It cannot validate six "
            "fill legs in the partial reservation controls. The publisher fee total also cannot follow the "
            "archived fee rate on its first plotted order alone. The active fee override "
            "or engine fee treatment and close execution ledger remain needed."
        ),
    }
    start = timestamp("2022-11-14T00:00:00+08:00")
    end = timestamp("2023-11-20T00:00:00+08:00")
    controls, receipts = case_5530(source, start, end, prior2)
    rows[5530]["publisher_receipt"] = {
        "market": "Binance USD-M BTCUSDT perpetual",
        "initial_capital_usdt": "50000",
        "printed_trade_events": 133,
        "visible_directions": ["long", "short"],
        "terminal_margin_usdt": "3662.1901",
        "closeout_profit_usdt": "5072.968",
        "position_profit_usdt": "50.099",
        "commission_usdt": "353.7891601",
        "estimated_returns_usdt": "4249.329682961004",
        "maximum_drawdown_pct": "17.491",
    }
    rows[5530]["diagnostic_controls"] = controls
    rows[5530]["diagnostic_market_receipts"] = receipts
    rows[5530]["discriminating_checks"] = {
        "last_position_inference": (
            "At 1 BTC and 10x leverage, margin would imply an entry price of 36621.901, "
            "only 0.001 from both candidate rules' Nov 18 opening entry. The leverage was not "
            "displayed. This corroborates the calendar and terminal signal only."
        ),
        "remaining": (
            "The genuine publisher short orders rule out a no-orders interpretation. "
            "Both explicit numeric controls reproduce the same BTC directional-entry history but produce 135 "
            "fill legs on the exact terminal clock and both initial observations. The "
            "publisher reports 133. ETH differs under the first-full-bar initialization. "
            "Archived input/engine semantics and complete fills remain necessary."
        ),
    }
    report = {
        "baseline_coverage_sha256": BASELINE_SHA,
        "rows": rows,
        "references": [DOC, FMZ_SETTINGS, FMZ_MATCHING],
        "coverage": [
            [
                5211,
                "Pending · FMZ hosted partial exit and fee parity",
                "The BTC publisher receipt prints four trade events versus six in all split-reservation controls. The reported fee total also falls below the archive's fee for the first charted order. Exact run configuration, close ledger and ETH policy are unverified.",
            ],
            [
                5530,
                "Pending · FMZ hosted mixed Boolean crossover semantics",
                "The original publisher BTC chart proves both actual directions. Both numeric diagnostics produce 135 BTC fill legs versus its 133; ETH gates can also differ with start seed. The hosted mode and fill ledger remain unverified.",
            ],
        ],
        "results": [],
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
