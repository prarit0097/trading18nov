"""Bind the published Pine charts to their sources and check possible archive clocks."""

import argparse
import csv
import io
import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
M = 60_000
CASES = {
    1985: ("441065", "df20367480981f1e97", "2024-02-03 23:55:00", 5,
           ("43113.8", "43113.8", "43050.5", "43097.4", "768.27"),
           (182, "1347.4", "0", "776.40564", "575.2528458059969", "0.768"),
           "fmz-round28-1985-evidence.json"),
    2326: ("435488", "6314600bfe7988c227", "2023-12-13 23:00:00", 60,
           ("41459.6", "41979", "41454", "41960", "34223.62"),
           (175, "8584.824", "-326.802", "680.7770182", "7517.944108817996", "3.309"),
           "fmz-round35-2326-evidence.json"),
    3281: ("442089", "1c8a90d884d702376f7", "2024-02-17 08:04:00", 1440,
           ("52148.7", "52192.8", "50647.5", "51013.4", "152074.50"),
           (19, "-489.8", "7582.9", "79.89631", "6917.787655884997", "2.159"),
           "fmz-round34-3281-evidence.json"),
    4111: ("435138", "13379417cb32fc47592", "2023-12-10 20:02:01", 240,
           ("43760.1", "44039.7", "43750", "43945.4", "27497.86"),
           (352, "2445.6899999999996", "0", "1370.4744312", "910.1501135840008", "6.400"),
           "fmz-round44-4111-evidence.json"),
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


def minutes():
    values = {}
    inputs = {}
    for path in sorted(ROOT.glob("*-BTCUSDT-1m.zip")):
        day = path.name[:10]
        expected = path.with_suffix(".zip.CHECKSUM").read_text().split()
        assert expected[0] == digest(path)
        inputs[day] = {"sha256": expected[0], "url": (
            "https://data.binance.vision/data/futures/um/daily/klines/BTCUSDT/1m/"
            f"BTCUSDT-1m-{day}.zip"
        )}
        with ZipFile(path) as z:
            [file] = z.namelist()
            assert expected[1].endswith(file.removesuffix(".csv") + ".zip")
            with io.TextIOWrapper(z.open(file), newline="") as handle:
                rows = [r for r in csv.reader(handle) if r[0].isdigit()]
        assert len(rows) == 1440
        time = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
        for i, x in enumerate(rows):
            t = int(x[0])
            assert t == time + i * M and t not in values
            values[t] = tuple(D(v) for v in x[1:6])
        inputs[day]["candles"] = len(rows)
    return values, inputs


def extract(file, raw):
    marker = "window.__reactRouterContext.streamController.enqueue("
    blocks = [json.loads(json.JSONDecoder().raw_decode(chunk)[0])
              for chunk in raw.split(marker)[1:]]
    [selected] = [c for c in blocks if isinstance(c, list) and "source" in c]
    fence = chr(96) * 3
    match = re.search(rf"(?ms)^{fence} pinescript[^\n]*\n(.*?)^{fence}", file.read_text(encoding="utf-8"))
    source = selected[selected.index("source") + 1].replace("\r\n", "\n").strip()
    assert match and source == match[1].strip()
    assert "request.security(" in source
    return source, selected


def possible_candles(model, label, period, values):
    shown = datetime.fromisoformat(label).replace(tzinfo=UTC)
    label_min = (int(shown.timestamp()) // 60) * M
    res = period * M
    matches = []
    for minutes_offset in range(-720, 841, 15):
        utc_min = label_min - minutes_offset * M
        anchor = label_min // res * res - minutes_offset * M
        utc_anchor = utc_min // res * res
        windows = {
            (utc_anchor, utc_min, "UTC-anchored partial until labeled minute"),
            (utc_anchor, utc_min + M, "UTC-anchored partial through labeled minute"),
            (anchor, utc_min, "partial until minute before label"),
            (anchor, utc_min + M, "partial through labeled minute"),
            (utc_min, utc_min + res, "complete bar opened at label"),
            (utc_min - res, utc_min, "complete bar closed at label"),
        }
        for start, end, clock in sorted(windows):
            if end <= start:
                continue
            rows = [values.get(t) for t in range(start, end, M)]
            if None in rows:
                continue
            price = (rows[0][0], max(x[1] for x in rows), min(x[2] for x in rows), rows[-1][3])
            if price == model[:4]:
                volume = sum(x[4] for x in rows)
                matches.append({"utc_offset_min": minutes_offset, "window_kind": clock,
                                "start_utc": iso(start), "end_utc_exclusive": iso(end),
                                "official_volume": str(volume),
                                "screenshot_volume_matches_2_decimals": abs(volume - model[4]) < D(".005")})
    return [x for x in matches if not x["window_kind"].startswith("UTC-anchored") or not any(
        y["utc_offset_min"] == x["utc_offset_min"] and y["start_utc"] == x["start_utc"]
        and y["end_utc_exclusive"] == x["end_utc_exclusive"]
        and not y["window_kind"].startswith("UTC-anchored") for y in matches
    )]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("research", type=Path)
    a = p.parse_args()
    backlog = json.loads((a.research / "remaining-backtest-round67-coverage.json").read_bytes())
    original = {r["id"]: r for r in backlog["disposition"]}
    tape, witnesses = minutes()
    rows, cases = [], {}
    for sid, (pub, image, stamp, res, prices, accounting, old) in CASES.items():
        pinned = ROOT / f"{sid}.md"
        page = ROOT / f"publisher-{sid}.html"
        chart = ROOT / f"chart-{sid}.png"
        assert chart.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert digest(pinned) == original[sid]["pinned_document_sha256"]
        html = page.read_text(encoding="utf-8")
        source, data = extract(pinned, html)
        assert image in html and f"period: {res if res == 5 else {60: 1, 240: 4, 1440: 1}[res]}" in source
        fees = D(accounting[3])
        implied = D(accounting[4]) - (D(accounting[1]) + D(accounting[2]) - fees)
        match = possible_candles(tuple(map(D, prices)), stamp, res, tape)
        saved = re.search(r"(?ms)/\*backtest\s+(.*?)\*/",source)[1]
        prior = a.research / old
        if not prior.is_file():
            prior = None
        cases[sid] = {
            "strategy_url": f"https://www.fmz.com/strategy/{pub}",
            "pinned_export_sha256": digest(pinned), "current_publisher_sha256": digest(page),
            "matching_body_sha256": sha256(source.encode()).hexdigest(),
            "published_pine_version": re.search(r"//@version\s*=\s*(\d)", source)[1],
            "saved_preset": saved.strip().splitlines(),
            "chart_url": f"https://www.fmz.com/upload/asset/{image}.png", "chart_sha256": digest(chart),
            "screenshot_transcription": {
                "displayed_market": "Futures_Binance_BTC_USDT:swap",
                "initial_net_value": 50000, "displayed_trade_count": accounting[0],
                "closeout_pnl_usdt": accounting[1], "open_position_pnl_usdt": accounting[2],
                "commission_usdt": accounting[3], "estimated_returns_usdt": accounting[4],
                "max_drawdown_percent": accounting[5], "displayed_final_update": stamp,
                "displayed_ohlcv": dict(zip(("open", "high", "low", "close", "volume"), prices)),
            },
            "estimated_return_minus_displayed_closeout_plus_open_less_commission": str(implied),
            "closeout_and_open_parts_are_distinct": True,
            "same_candle_candidates": match,
            "prior_diagnostic": {"path": prior.name, "sha256": digest(prior)} if prior else None,
        }
        rows.append([sid, "Pending · authenticated publisher chart and causal timing gap",
                     "The original published chart and its balance, size scale and aggregate fields are documented separately "
                     "from historical replay. The figure cannot bind the original Pine merge clock, authored fills, closed win rate "
                     "or unitemized return residual. Prior causal-versus-projected diagnostics remain unscored."])
        print(sid,len(match),str(implied),flush=True)
    out = {
        "coverage": rows, "results": [], "cases": cases, "archive_inputs": witnesses,
        "method": "Manual chart transcription and exact Decimal OHLC candidate search over 15-minute timezone offsets from UTC−12 to UTC+14. Tested full and partial bar boundaries for the labeled update. Historical candle matching cannot prove a Pine runtime's higher-timeframe projection or fills.",
        "limitations": "The chart trade-count field is merely transcribed. Equity components omit any separately itemized ledger adjustments. A mismatch can reflect simulator data, time labeling, incomplete minutes, a selected candle, or actual account settings.",
        "references": [
            "https://www.fmz.com/doc/9293",
            "https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine",
            "https://www.tradingview.com/pine-script-docs/v5/concepts/other-timeframes-and-data/",
            "https://data.binance.vision/",
        ],
    }
    name = ROOT / "fmz-pine-round68-publisher-charts.json"
    name.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(digest(name))


if __name__ == "__main__":
    main()
