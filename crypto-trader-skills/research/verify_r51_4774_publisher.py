"""Verify the publisher's #4774 terminal BTC candle against two official bar archives."""

import csv
import json
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

D = Decimal
SOURCE_HASH = "9abb31f19fb652b250a4c3b60cc4657f8c37542bfa94fb4cb4016fc8ac3333bf"
IMAGE_HASH = "32319afcec34268517b529fc1088579af4c9a25ce1fddba0bb24424738ebd35a"
AUDIT_HASH = "730c9f6efba017aec05ec73e382fc0363d579d17b2d864ac4b3989af64602de7"
EXPECTED = tuple(map(D, ("42630.2", "43460", "42503.3", "43341.8")))
PUBLISHER_VOLUME = D("75301.17")
START = 1706702400000
END = 1706716800000
BASE_URL = "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT"


def attest(archive, cadence, step, children):
    digest = sha256(archive.read_bytes()).hexdigest()
    assert archive.with_suffix(".zip.CHECKSUM").read_text().split() == [
        digest,
        archive.name,
    ]
    with ZipFile(archive) as zipped:
        [member] = zipped.namelist()
        bars = [
            (int(v[0]), *map(D, v[1:6]))
            for v in csv.reader(zipped.read(member).decode().splitlines())
            if v[0].isdigit()
        ]
    assert len(bars) == 31 * 24 * 3600000 // step
    assert [b[0] for b in bars] == [bars[0][0] + i * step for i in range(len(bars))]
    matches = []
    for i, start_bar in enumerate(bars[: -children + 1]):
        if start_bar[1] != EXPECTED[0]:
            continue
        chunk = bars[i : i + children]
        ohlc = (
            start_bar[1],
            max(b[2] for b in chunk),
            min(b[3] for b in chunk),
            chunk[-1][4],
        )
        if ohlc == EXPECTED:
            matches.append(
                (start_bar[0], chunk[-1][0] + step, sum(b[5] for b in chunk))
            )
    assert matches == [(START, END, D("75301.219"))]
    return {
        "url": f"{BASE_URL}/{cadence}/{archive.name}",
        "sha256": digest,
        "matching_child_count": children,
        "matching_partial_bar_count_in_month": len(matches),
    }


def main(source, image, baseline, quarter, minute, output):
    raw = source.read_bytes()
    assert sha256(raw).hexdigest() == SOURCE_HASH
    assert sha256(image.read_bytes()).hexdigest() == IMAGE_HASH
    assert sha256(baseline.read_bytes()).hexdigest() == AUDIT_HASH
    assert b"needshort = input(false, defval = false" in raw
    assert b"needshort == false ? 0 : lot, stop = dn" in raw
    assert b"end: 2024-01-31 23:59:59" in raw and b"period: 6h" in raw
    pending = next(
        row
        for row in json.loads(baseline.read_bytes())["disposition"]
        if row["id"] == 4774
    )
    assert pending["status"].startswith("Pending")
    utc_end = datetime.fromtimestamp(END / 1000, UTC)
    saved_end = datetime.fromisoformat("2024-01-31T23:59:59+08:00")
    assert saved_end == utc_end - timedelta(seconds=1)
    evidence = {
        "source": pending["source"],
        "source_sha256": SOURCE_HASH,
        "baseline_coverage_sha256": AUDIT_HASH,
        "publisher": "https://www.fmz.com/strategy/442248",
        "author_image": "https://www.fmz.com/upload/asset/ef74cb8c02fc0b6d53.png",
        "author_image_sha256": IMAGE_HASH,
        "publisher_receipt": {
            "venue": "Binance USD-M BTCUSDT perpetual",
            "initial_capital_usdt": 50000,
            "printed_trade_count": 90,
            "closed_pnl_usdt": "528.1806999999999",
            "commission_usdt": "432.29259301",
            "estimated_return_usdt": "110.50204988000041",
            "max_drawdown_percent": "3.223",
            "terminal_position_pnl": 0,
            "terminal_margin": 0,
            "nonzero_short_markers": ["Short 1", "Position short"],
            "nonzero_long_marker": "Long 1.221",
        },
        "terminal_chart_witness": {
            "opening_utc": datetime.fromtimestamp(START / 1000, UTC).isoformat(),
            "exclusive_end_utc": utc_end.isoformat(),
            "opening_local_utc_plus_8": "2024-01-31T20:00:00+08:00",
            "saved_end_local_utc_plus_8": saved_end.isoformat(),
            "ohlc": list(map(str, EXPECTED)),
            "publisher_volume": str(PUBLISHER_VOLUME),
            "archive_volume": "75301.219",
            "archive_minus_publisher_volume": "0.049",
            "archive_witnesses": [
                attest(quarter, "15m", 900000, 16),
                attest(minute, "1m", 60000, 240),
            ],
        },
        "coverage": [
            [
                4774,
                "Pending · publisher clock verified, archived short settings unresolved",
                "The author's January 2024 receipt matches the archived BTC instrument and UTC+8 partial final candle. It shows genuine short exposure. The source default Short=false submits qty=0, while the receipt omits its input overrides and order log. An exact configuration and zero-quantity order trace remain necessary.",
            ]
        ],
        "results": [],
    }
    output.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
