from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
from itertools import groupby
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image


OUT = "fmz-native-round83-4699-publisher-clock-evidence.json"
SOURCE_SHA = "377ddfdbd0aeeeb0a18550d2f357a50f034ab40810ceadb85c38aa1c4450ec6c"
IMAGE_SHA = "ed01cba670e59e0fb64f4c7488d5abba84ea772e3651205014b35b5a4c301373"
MARKET_SHA = "bbf0ef273c80f696ed9eb129a257812162487486692f124b9631ec38a924f6ae"
PRIOR_SHA = "fee7f008f8ee0062bef3ffb16709e3d010f153fa580ef2648d156263e7eac600"
MARKET_URL = "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2023-10.zip"
HOUR = 3_600_000


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def utc(ms):
    return datetime.fromtimestamp(ms / 1_000, UTC).isoformat()


def original(folder):
    source_path = folder / "source-4699.md"
    assert digest(source_path) == SOURCE_SHA
    source = re.search(r"``` pinescript\n(.*?)\n```", source_path.read_text("utf8"), re.S).group(1)
    page = (folder / "fmz430668.html").read_text("utf8")
    instruction = "window.__reactRouterContext.streamController.enqueue("
    records = [json.loads(json.JSONDecoder().raw_decode(p)[0]) for p in page.split(instruction)[1:]]
    [publisher] = [p for p in records if isinstance(p, list) and "source" in p]
    assert publisher[publisher.index("source") + 1].strip() == source.strip()
    assert "124add98502a6f7844f.png" in page
    assert 'ta.sma(request.security("USI:PCC","D",close),ratio_sma_lookback_len)' in source
    assert "ta.crossunder(ratio_sma, upperDeviation)" in source
    assert source.count("strategy.entry(") == 1 and 'strategy.entry("Long", strategy.long)' in source
    assert "isSell = ta.crossover" in source and "bgcolor(isSell?" in source
    assert source.count('strategy.exit(') == 3 and source.count('limit=close') == 3
    assert 'initial_capital=10000' in source and 'default_qty_value=10000' in source
    return {"source_sha256": SOURCE_SHA, "direct_fmz_preview_matches": True, "authored_cash_size": 10_000,
            "authored_starting_capital_field": 10_000, "entries": ["Long market on fast crossunder of upper band"],
            "exits": ["SL and TP thresholds activate limit=close orders", "Close Short branch is normally unreachable"],
            "description_discrepancy": "The prose describes two trade directions and day lookbacks. Executable source only enters Long, and applies both rolling windows to the 1h chart expression after the daily series request."}


def provider(folder):
    eod = (folder / "cboe-eod-2023-10-04.html").read_text("utf8")
    intraday = (folder / "cboe-intraday-2023-10-04.html").read_text("utf8")
    tv = (folder / "tradingview-pcc.html").read_text("utf8")
    table = BeautifulSoup(eod, "html.parser")
    ratio = [t.get_text(" ", strip=True) for t in table.select("tr") if "TOTAL PUT/CALL RATIO" in t.get_text()]
    assert ratio == ["TOTAL PUT/CALL RATIO 1.59"]
    assert r'selectedDate\":\"2023-10-04' in eod
    assert "2023-10-04" not in intraday and "selectedDate" not in intraday
    assert '"exchange_for_display":"USI","timezone":"America/New_York"' in tv
    assert 'data-symbol="USI:PCC"' in tv
    ny = ZoneInfo("America/New_York")
    product_close = datetime(2023, 10, 4, 17, tzinfo=ny).astimezone(UTC).isoformat()
    assert product_close == "2023-10-04T21:00:00+00:00"
    return {
        "cboe_2023_10_04_selected_daily_ratio": "1.59",
        "cboe_dt_intraday_probe_returns_requested_history": False,
        "cboe_selected_daily_page_sha256": sha256(eod.encode()).hexdigest(),
        "provider_symbol": "USI:PCC", "current_provider_metadata_timezone": "America/New_York",
        "date_matched_regular_and_curb_session_docs": "2023 Cboe product brochure gives SPX/SPXW/XSP Curb until 17:00 Eastern.",
        "17_00_new_york_example": product_close,
        "timing_limits": "Venue trading hours and TradingView symbol timezone are not 2023 bar close or vendor publication/ingestion timestamps. Cboe final daily tables do not show which ratio revision was available to the 24/7 crypto host or when. The USI:PCC identity label alone does not verify exact vendor values for those dates.",
    }


def market(folder):
    p = folder / "BTCUSDT-1h-2023-10.zip"
    assert digest(p) == MARKET_SHA
    with ZipFile(p) as z, z.open(z.namelist()[0]) as stream:
        rows = list(csv.DictReader(TextIOWrapper(stream)))
    out = {int(r["open_time"]): [D(r[k]) for k in ("open", "high", "low", "close", "volume")] for r in rows}
    assert len(out) == len(rows) == 744
    assert sorted(out) == list(range(min(out), max(out) + HOUR, HOUR))
    return out


def row_record(time, row):
    return {"utc": utc(time), "open": str(row[0]), "high": str(row[1]), "low": str(row[2]),
            "close": str(row[3]), "volume_base": str(row[4])}


def chart(folder, archive):
    path = folder / "fmz-author.png"
    assert digest(path) == IMAGE_SHA
    pixels = Image.open(path).convert("RGB")
    assert pixels.size == (1749, 1898)
    last_ohlc = list(map(D, ("34496.9", "34579.7", "34414.2", "34462.5")))
    [last] = [t for t, r in archive.items() if r[:4] == last_ohlc]
    [spike] = [t for t, r in archive.items() if r[1] == D("35981.90")]
    assert (last - spike) // HOUR == 137 and (last - spike) % HOUR == 0
    last_x2, spike_x2 = 3219, 1575
    for x in (787, 788, 1609, 1610):
        assert any(pixels.getpixel((x, y)) in {(38, 166, 154), (119, 199, 191), (239, 83, 80)}
                   for y in range(416, 645))
    assert last_x2 - spike_x2 == 2 * 6 * 137
    reported_update = datetime(2023, 10, 29, 23)
    utc_without_offset = datetime.fromtimestamp(last / 1000, UTC).replace(tzinfo=None)
    difference = reported_update - utc_without_offset
    assert difference == timedelta(hours=8)
    arrows = []
    left, right, top, bottom = 50, 1615, 395, 844
    for side, color in (("long", (57, 96, 248)), ("close", (194, 41, 243))):
        strong = [x for x in range(left, right)
                  if sum(pixels.getpixel((x, y)) == color for y in range(top, bottom)) >= 8]
        groups = [list(chunk) for _, chunk in groupby(strong, key=lambda x, it=iter(range(len(strong))): x-next(it))]
        assert len(groups) == 5 and all(len(group) == 2 for group in groups)
        for group in groups:
            twice_x = sum(group)
            assert (last_x2 - twice_x) % 12 == 0
            time = last - (last_x2 - twice_x) // 12 * HOUR
            matched = row_record(time, archive[time])
            arrows.append({"kind": side, "pixel_columns": group, "candle": matched, "utc_ms": time})
    arrows.sort(key=lambda r: r["utc_ms"])
    assert [a["kind"] for a in arrows] == ["close", "long", "close", "long", "close", "long",
                                          "close", "long", "close", "long"]
    pnl, fees, net = map(D, ("1373.01286", "20.11295836", "1348.750452223001"))
    assert (net / D(50_000) * 100).quantize(D(".001")) == D("2.698")
    return {
        "snapshot_sha256": IMAGE_SHA,
        "exact_last_candle": row_record(last, archive[last]),
        "display_last_update": reported_update.isoformat(),
        "display_offset_hours_for_matched_candle": 8,
        "display_last_candle_base_volume": "10807.78",
        "base_volume_difference_binance_minus_chart": str(archive[last][4] - D("10807.78")),
        "exact_spike_candle": row_record(spike, archive[spike]),
        "pixels_per_hour": 6,
        "raster_long_and_close_arrows": arrows,
        "time_limits": "Matched arrow is located on the indicated hourly bar; its exact execution second, fill price and amount remain unknown.",
        "summary": {"scope": "Publisher simulator screenshot, fields transcribed. Separate from independent strategy results.",
            "starting_assets_usdt": "50000", "trade_count_field": 20, "closeout_usdt": str(pnl),
            "open_pnl_usdt": "0", "current_margin_usdt": "0", "commission_usdt": str(fees),
            "estimated_return_usdt": str(net), "published_marked_return_pct": "2.698",
            "published_marked_drawdown_pct": "0.510", "estimated_minus_closeout_plus_commission": str(net-pnl+fees),
            "approximate_free_usdt_display": "50349.4",
            "limitations": "Terminal snapshot appears flat. A Trade Count field is not an authenticated win/loss ledger. The residual cannot be assigned to funding, another simulated charge or display synchronization from this image."},
    }


def compare_prior(folder, observed):
    f = folder / "4699-native.json"
    assert digest(f) == PRIOR_SHA
    control = json.loads(f.read_bytes())["BTCUSDT"]
    exact = {m["kind"]+":"+str(m["utc_ms"]) for m in observed}
    lo, hi = observed[0]["utc_ms"], observed[-1]["utc_ms"]
    outputs = {}
    for name, case in control.items():
        ledger = case["broker"]
        assert all(o["id"] in {"Long", "SL", "TP"} for o in ledger["orders"])
        normalized = [("long" if o["id"] == "Long" else "close", int(o["time"])) for o in ledger["orders"]]
        encoded = {kind+":"+str(t) for kind, t in normalized if lo<=t<=hi}
        inside = [(kind, utc(t)) for kind, t in normalized if lo<=t<=hi]
        outputs[name] = {"exact_matching_raster_hours": len(exact & encoded), "candidate_in_raster_range": inside,
                         "closed_positions_from_prior_simulator": len(ledger["trades"]),
                         "terminal_prior_simulator_size": ledger["position"][-1]["size"]}
        assert len(exact & encoded) < len(exact)
        assert ledger["position"][-1]["size"] > 0
    assert len(outputs) == 7
    return {"source_sha256": PRIOR_SHA, "scopes": outputs,
            "limits": "The earlier UTC-dated comparator used different cutoffs and its own execution host. Timing and final-position mismatch constrain that run; they do not rule out the corresponding release hour under an updated source/host configuration."}


def build(folder):
    y = chart(folder, market(folder))
    return {
        "strategy_id": 4699,
        "coverage": [[4699, "Pending · published BTC run anchored; original USI:PCC clock unverified",
            "Original FMZ screenshot publishes a flat-appearing BTC simulation summary. Two uniquely matched Binance candles align its price panel and identify ten visible order markers; the terminal candle is displayed eight hours ahead of its UTC open. All seven prior model runs disagree with the marker sequence and end long. The 2023 vendor values/release timestamp, native intrabar exit ledger and cash reconciliation remain unrecovered."]],
        "results": [],
        "source_evidence": original(folder),
        "source_publication_observations": provider(folder),
        "publisher_terminal_and_arrows_unscored": y,
        "prior_native_diagnostics": compare_prior(folder, y["raster_long_and_close_arrows"]),
        "references": {
            "FMZ": "https://www.fmz.com/strategy/430668",
            "FMZ_asset": "https://www.fmz.com/upload/asset/124add98502a6f7844f.png",
            "original_tradingview_author": "https://www.tradingview.com/script/EmtrWuhL/",
            "tradingview_series": "https://www.tradingview.com/symbols/USI-PCC/",
            "tradingview_higher_timeframe_semantics": "https://www.tradingview.com/pine-script-docs/v5/concepts/other-timeframes-and-data/",
            "cboe_daily_20231004": "https://www.cboe.com/markets/us/options/market-statistics/daily/?dt=2023-10-04",
            "cboe_intraday_dt_probe": "https://www.cboe.com/markets/us/options/market-statistics/?dt=2023-10-04",
            "cboe_2023_spx_session_hours": "https://cdn.cboe.com/resources/spx/Cboe2023-PropProductSuite-S%26P500Comparison-V4-WEB.pdf",
            "archive": {"url": MARKET_URL, "sha256": MARKET_SHA, "checksum_url": MARKET_URL + ".CHECKSUM"},
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = build(args.folder)
    body = (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    output = args.folder / OUT
    if args.write:
        output.write_bytes(body)
    else:
        assert output.read_bytes() == body
    print("Verified source match, publisher chart price calibration, 10 arrow-hour matches and 7 replay comparisons.")
    print(sha256(body).hexdigest())
