"""Verify new #2954/#4650 publisher evidence without assigning performance."""

import json
import sys
from decimal import Decimal as D
from pathlib import Path

from verify_r54_5252_confirmed_week import (
    ARCHIVES,
    BASELINE,
    aggregate,
    checked,
    iso,
    prices,
    ts,
)

CASES = (
    (
        2954,
        "430572",
        "195b667574c43be95b7",
        "dcff70ee9a791c692b4a102b90ef28f0f5b7ee8336442bc0db7b8b61925ab070",
        "ed099604f8541a3a733814fcbcc6391c4d82f3d147bd61ff65ed85ba15c3ba36",
        "fmz-round41-pine-zigzag-evidence.json",
        "c46a374652b46d05c637c88c3b18fcb31291f138466f7c73fae0ad962a3f8fe9",
        "2023-04-13",
        "2023-04-14",
        ("29874.9", "30648.9", "29836.7", "30422.5"),
        "320672.46",
        "320672.549",
        {
            "events": 11,
            "initial": "50000",
            "realized": "-1817.1074439999998",
            "unrealized": "25952.724064",
            "margin": "4400.5803936",
            "fee": "24.740128461",
            "estimate": "23091.300544357",
            "max_dd_pct": "19.447",
            "observed_chart": ["long exposure", "short exposure", "closes"],
        },
        "Pending · signed FMZ ZigZag fills and active overrides",
        "The saved publisher chart confirms actual shorts, closes and an ending long. The archive default explicitly submits zero short quantity. Input overrides or host zero-quantity interpretation and weekly decision/fill timing remain unresolved.",
    ),
    (
        4650,
        "431665",
        "d761aeb2d9d27ca74e",
        "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c",
        "344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae",
        "fmz-round39-pine-zero-panel-evidence.json",
        "ab5056c1551e048074ce195a38b7718529d5223e1bf6f0342d8686047f2bbfc6",
        "2023-11-08",
        "2023-11-09",
        ("35406.5", "35485", "35073", "35231.3"),
        "122465.23",
        "122465.337",
        {
            "events": 59,
            "initial": "50000",
            "realized": "-9606.009416",
            "unrealized": "-9767.301",
            "margin": "2496.1199",
            "fee": "198.304677033",
            "estimate": "-18640.641016474",
            "max_dd_pct": "38.862",
            "observed_chart": ["long exposure", "short exposure", "Stop", "closes"],
        },
        "Pending · FMZ named zero-quantity Stop lifecycle",
        "Saved publisher chart shows Stop labels, closes and both directions. That rejects the compatibility no-exit model for the displayed native run. Neither the original exact order ledger nor the host's stop sizing and amendment sequencing have been recovered.",
    ),
)


def main(baseline, reports, scratch, hourly, five_minute, output):
    original = {
        row["id"]: row
        for row in json.loads(checked(baseline, BASELINE))["disposition"]
        if row["id"] in {2954, 4650}
    }
    evidence, coverage = {}, []
    for (
        ident,
        page,
        asset,
        doc_hash,
        image_hash,
        prior,
        prior_sha,
        day,
        end,
        ohlc,
        vol,
        archive_vol,
        receipt,
        status,
        reason,
    ) in CASES:
        raw = checked(scratch / f"{ident}-source.md", doc_hash)
        assert asset.encode() in raw
        checked(scratch / f"{ident}-1.png", image_hash)
        checks = json.loads(checked(reports / prior, prior_sha))
        assert not checks["results"]
        assert original[ident]["pinned_document_sha256"] == doc_hash
        assert original[ident]["status"].startswith("Pending")
        assert f"end: {end} 00:00:00".encode() in raw and b"basePeriod: 1h" in raw
        if ident == 2954:
            assert (
                b"needshort = input(false," in raw
                and b"needshort == false ? 0 : lot" in raw
            )
        else:
            assert b'strategy.entry("Stop", strategy.short, 0' in raw
            assert b'strategy.entry("Take", strategy.short, 0' in raw
            assert checks["per_scope_diagnostic_counts"][0]["literal_closes"] == 0
        start = ts(f"{day}T00:00:00+00:00")
        cutoff = ts(f"{end}T00:00:00+08:00")
        archive_checks = []
        expected_bar = (start, *map(D, ohlc), D(archive_vol))
        for interval, delta, root in (
            ("1h", 3_600_000, hourly),
            ("5m", 300_000, five_minute),
        ):
            bars = prices(
                root, archive_checks, "BTCUSDT", (day[:7],), interval, "klines"
            )
            matched = [
                aggregate(bars[i : i + (cutoff - start) // delta], row[0])
                for i, row in enumerate(bars[: -(cutoff - start) // delta + 1])
                if row[1] == D(ohlc[0])
            ]
            assert [row for row in matched if row[1:5] == expected_bar[1:5]] == [
                expected_bar
            ]
        coverage.append([ident, status, reason])
        evidence[ident] = {
            "source": original[ident]["source"],
            "source_sha256": doc_hash,
            "prior_report_sha256": prior_sha,
            "publisher": f"https://www.fmz.com/strategy/{page}",
            "publisher_image": f"https://www.fmz.com/upload/asset/{asset}.png",
            "publisher_image_sha256": image_hash,
            "publisher_receipt_usdt": receipt,
            "terminal_ohlc": ohlc,
            "terminal_utc_open": iso(start),
            "cutoff_utc_exclusive": iso(cutoff),
            "terminal_volume_btc": {
                "publisher": vol,
                "archive": archive_vol,
                "delta": str(D(archive_vol) - D(vol)),
            },
            "tested_archives": archive_checks,
        }
    result = {
        "baseline_coverage_sha256": BASELINE,
        "cases": evidence,
        "coverage": coverage,
        "references": [
            ARCHIVES,
            "https://www.fmz.com/doc/9293",
            "https://www.tradingview.com/pine-script-docs/v3/essential/strategies/",
        ],
        "results": [],
    }
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
