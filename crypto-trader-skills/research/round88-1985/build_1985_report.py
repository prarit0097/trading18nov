from collections import Counter
from csv import reader
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile
import json
import re

from PIL import Image

from probe_1985 import END, FIVE, HIGHER, HOUR, MINUTE, START, VISIBLE, aggregate, bars, date, screenshot_probe, ts

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
SOURCE_SHA = "96e08e35c70481f1f4011e3b34d390df3d4ad4fe24f08608b63da512e5890d5a"
IMAGE_SHA = "120507a71c3d98fa371b4ec2552205508cb1ac993ba1e5dcefef0432d1540ee5"
UPSTREAM_SHA = "cc8dc602e72c2187dce64470fbbc3cd6a6f5580e65d9d922b4c69395e138f251"
REPORT = "fmz-native-round88-1985-publisher-clock-lineage-blocker.json"
CLOSED, COMMISSION, ESTIMATE = (D(x) for x in ("1347.4", "776.40564", "575.2528458059969"))
RESIDUAL = ESTIMATE - CLOSED + COMMISSION


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def lineage(manifest):
    original = load(PUBLIC / "origin-kuldeep-facade.json")
    page = (PUBLIC / "origin-kuldeep.html").read_text(encoding="utf-8")
    assert original["scriptAccess"] == "open_no_auth" and original["version"] == "1.0"
    assert original["created"] == "2018-06-25T14:58:24.279669Z"
    assert original["scriptName"] == "Super Trend 2 MACD" and original["extra"]["isCompiled"]
    assert "kuldeep" in page and "PUB;DIBq8Eecp1NB1i26AwmhSL9NisieDuxi" in page
    upstream = original["source"].replace("\r\n", "\n")
    assert sha256(upstream.encode()).hexdigest() == UPSTREAM_SHA
    pinned = PUBLIC / "source1985.md"
    assert digest(pinned) == SOURCE_SHA
    source, = re.findall(r"(?ms)^//@version=2\n(.*?)^\x60{3}", pinned.read_text(encoding="utf-8"))
    verify = "//@version=2\n" + source
    assert verify.count("request.security(syminfo.tickerid,") == 3
    assert 'strategy.exit("Close Buy","Buy",profit=tp,loss=sl)' in source
    assert 'strategy.exit("Close Sell","Sell",profit=tp,loss=sl)' in source
    rules = (
        ("request.security(syminfo.tickerid,", "security(tickerid,", 3),
        ('strategy("Super Trend 2 MACD", overlay=true)', 'strategy("Super Trend 2 MACD", overlay=true, default_qty_value=100)', 1),
        ('"Main SuperTrend Time Frame",  defval=', '"Main SuperTrend Time Frame", type=resolution, defval=', 1),
    )
    for old, new, count in rules:
        assert verify.count(old) == count
        verify = verify.replace(old, new)
    clean = lambda s: [x.strip() for x in s.splitlines() if x.strip()]
    assert clean(verify) == clean(upstream)
    return {"upstream_published_open_source": manifest["origin-kuldeep.html"]["url"],
            "public_versioned_source_api": manifest["origin-kuldeep-facade.json"]["url"],
            "decoded_source_sha256": UPSTREAM_SHA, "script_author_display": "kuldeep",
            "source_date": original["created"], "script_title": original["scriptName"],
            "upstream_code_credit": "breizh29 strategy, rajandran.r indicator",
            "fmz_document_sha256": SOURCE_SHA, "fmz_document": manifest["source1985.md"]["url"],
            "semantic_or_syntax_port_changes": ["Removed upstream default_qty_value=100",
                "Removed explicit resolution input type while retaining 120 default",
                "Replaced three legacy security and tickerid spellings with request.security and syminfo.tickerid"],
            "execution_defaults": {"chart_period": "5m", "base_period": "1m", "requested_period": "120m",
                "input_price": "close", "macd_sma_lengths": [12, 26, 9], "atr_period": 1, "atr_factor": 1,
                "profit_ticks": 500, "loss_ticks": 400},
            "limits": "The primary upstream script uses unoffset Pine v2 security. No accepted causal rewrite or 2024 FMZ broker input export was identified."}


def cutoff():
    minute, five = bars("BTCUSDT", "1m"), bars("BTCUSDT", "5m")
    stop = END - FIVE
    opened = tuple(map(D, ("43113.8", "43113.8", "43050.5", "43097.4", "768.267")))
    assert five[stop] == opened
    assert aggregate([minute[stop + MINUTE * i] for i in range(5)]) == opened
    assert opened[-1].quantize(D("0.01"), rounding=ROUND_HALF_UP) == D("768.27")
    return {"venue": "Binance BTCUSDT USD-M perpetual", "start_utc": date(START),
            "end_exclusive_utc": date(END), "publisher_embedded_timezone_offset_minutes": 480,
            "native_position_update_label": "2024-02-03 23:55:00", "terminal_candle_open_utc": date(stop),
            "archive_open_high_low_close_base_btc_volume": opened,
            "publisher_volume_rounded": D("768.27"), "one_minute_inputs": 5}


def png_data():
    png = PUBLIC / "chart-1985.png"
    assert digest(png) == IMAGE_SHA
    with Image.open(png) as source:
        image = source.convert("RGB")
    assert image.size == (1751, 1892)
    px = image.load()
    axis = [x for x in range(29, 1710) if px[x, 1799] == (204, 214, 235)]
    assert len(axis) == 22 and axis[0] == 33 and axis[-1] == 1703
    assert max(axis[i+1]-axis[i] for i in range(21)) == 80
    orange = (247, 163, 92)
    heights = {x: [y for y in range(1648, 1700) if px[x, y] == orange] for x in range(28, 1710)}
    active = [x for x, y in heights.items() if y]
    runs = [[x for _, x in group] for _, group in groupby(enumerate(active), key=lambda z:z[1]-z[0])]
    assert len(runs) == 73
    hourly = {}
    for run in runs:
        height = max(1700-min(heights[x]) for x in run)
        counts = {round(height/q) for q in (5.5, 5.75, 6)}
        assert len(counts) == 1
        center = (run[0]+run[-1]) / 2
        instant = (center-axis[0]) * 168 / (axis[-1]-axis[0])
        bucket = round(instant)
        assert abs(instant-bucket) <= 0.3 and bucket not in hourly
        hourly[bucket] = {"left_pixel": run[0], "right_pixel": run[-1], "height": height,
                          "integer_base_volume": counts.pop()}
    assert sum(x["integer_base_volume"] for x in hourly.values()) == 182
    return image, axis, hourly


def funding_rows(market, manifest):
    bucket = {}
    for f in sorted(PUBLIC.glob(f"{market}-fundingRate-*.zip")):
        with ZipFile(f) as z:
            for row in reader(z.read(z.namelist()[0]).decode().splitlines()):
                if not row[0].isdigit():
                    continue
                m = int(row[0]) // HOUR * HOUR
                if START <= m < END:
                    assert m not in bucket and int(row[1]) == 8
                    bucket[m] = D(row[2])
    receipt = load(PUBLIC / f"{market}-funding-rest1985.json")
    archive_marks = bars(f"mark-{market}", "1h")
    rows = []
    for i, r in enumerate(receipt):
        t = r["fundingTime"] // HOUR * HOUR
        assert t == START + i * 8 * HOUR and bucket[t] == D(r["fundingRate"])
        rate, mark = D(r["fundingRate"]), D(r["markPrice"])
        assert mark == archive_marks[t][0]
        rows.append({"utc": date(t), "timestamp_ms": r["fundingTime"], "funding_rate": rate,
                     "mark": mark, "signed_short_one_base_unit_credit": rate * mark})
    assert len(rows) == 21
    return {"url": manifest[f"{market}-funding-rest1985.json"]["url"], "rows": rows}


def funding_proof(image, axis, manifest):
    raw = {m: funding_rows(m, manifest) for m in ("BTCUSDT", "ETHUSDT")}
    px = image.load()
    paints = {(245,133,160), (247,155,177), (247,154,176)}
    nearby = []
    for i, f in enumerate(raw["BTCUSDT"]["rows"]):
        x = axis[i]
        report = {**f,
            "native_earnings_axis_x": x,
            "short_position_color_near_axis": [j for j in range(x - 2, x + 3) if px[j, 1703] in paints],
            "modeled_one_btc_credit_minus_native_unitemized_adjustment": f["signed_short_one_base_unit_credit"] - RESIDUAL,
        }
        if report["short_position_color_near_axis"] or abs(report["modeled_one_btc_credit_minus_native_unitemized_adjustment"]) < D("0.01"):
            nearby.append(report)
    visible, = [r for r in nearby if r["short_position_color_near_axis"]]
    assert visible["utc"] == "2024-02-01T00:00:00+00:00"
    assert visible["native_earnings_axis_x"] == 1067
    assert visible["signed_short_one_base_unit_credit"] == D("4.2563086354610000")
    assert visible["modeled_one_btc_credit_minus_native_unitemized_adjustment"] == D("-0.0021771705359")
    return {"native_unitemized_adjustment_usdt": RESIDUAL, "nearby_credit_controls": nearby,
            "other_exchange_inputs": {m: {"url": data["url"], "cutoff_settlement_rows": len(data["rows"])}
                                      for m, data in raw.items()},
            "interpretation": "A single 1 BTC short funding credit at the only visible short-colored funding boundary is consistent within 0.003 USDT. The position chart is sampled and a native funding ledger was not exported. The aggregate residual is retained as an unattributed amount."}


def diagnostics(hourly):
    paths = load(ROOT / "paths1985.json")
    bracket = load(ROOT / "bracket1985.json")
    assert [len(paths[m]) for m in ("BTCUSDT","ETHUSDT")] == [2016,2016]
    keys = ("closed_lots", "modeled_orders", "gross_usdt", "fee_usdt_closed_lots",
            "after_fee_usdt_without_funding", "closed_gross_wins", "ending_open", "one_minute_marked_drawdown_ratio", "close_rules")
    outcomes = {}
    for m, lanes in bracket.items():
        group = {}
        for lane, policies in lanes.items():
            lanes_by_priority = {}
            for priority, result in policies.items():
                witness = {k: result[k] for k in keys}
                witness["one_minute_ordering_ambiguities"] = result["double_touch"]
                if m == "BTCUSDT":
                    c = Counter((item[k] - START) // HOUR for item in result["trade_open_close_witnesses"]
                                for k in ("entry_time","exit_time"))
                    assert len(result["double_touch"]) == 0 and result["ending_open"] is None
                    assert result["modeled_orders"] == sum(c.values())
                    witness["native_activity_hours"] = len(hourly)
                    witness["model_activity_hours"] = len(c)
                    witness["native_and_model_active_hour_overlap"] = len(hourly.keys() & c.keys())
                    witness["native_and_model_integer_volume_exact_in_active_hours"] = sum(
                        hourly.get(h, {}).get("integer_base_volume", 0) == c.get(h, 0) for h in hourly.keys() | c.keys())
                lanes_by_priority[priority] = witness
            group[lane] = {"entry_signal_count": sum(p[lane]["entry"] != 0 for p in paths[m]),
                           "order_priority_sensitivity": lanes_by_priority}
        outcomes[m] = group
    assert [outcomes["BTCUSDT"][k]["order_priority_sensitivity"]["stop_first"]["modeled_orders"]
            for k in ("developing","confirmed","projected")] == [130,116,136]
    plot = screenshot_probe(paths["BTCUSDT"])
    assert plot["chart"][0][0] == 148 and plot["chart"][0][3] < 2
    assert max(v[0] for lane in ("confirmed", "developing", "projected") for v in plot[lane].values()) == 7
    return {
        "clocked_ohlc_source_volume_and_study_length": "Each BTC and ETH 5m OHLC matches its five independent 1m inputs and each 120m OHLC matches its 24 independently archived 5m inputs over both full warmup and publisher clock. Active window has 2,016 complete 5m bars per coin.",
        "higher_timeframe_policy_axes": {
            "developing": "Use as-of-current-5m OHLC in the ongoing 120m candle",
            "confirmed": "Use last complete 120m candle through current 5m bar close",
            "projected": "Negative control that exposes finalized 120m data at group open",
        },
        "raster_line_comparison": {"visible_first_bar_utc": date(VISIBLE), "visible_sample_size": 258,
            "x_px_for_first_bar_center": 52, "px_per_5m": 6,
            "axis": "43500 USDT at y359, 42600 at y823. Measure distance to nearest exact RGB line at x/x+1. Candidate shifts span ±2 five-minute bars.",
            "values": ["within_2_5_px", "within_5_px", "within_10_px", "median_distance_px"],
            "upper_and_lower_candidate_tests_by_shift": plot,
            "limits": "The local Supertrend control is closely aligned. The main blue/orange line differs greatly under each complete-5m model. Red and green markers and interpolated slopes can contaminate individual pixels, so no exact native data is imputed."},
        "bracket_path_scope": "At the next 5m boundary one bar-open unit is modeled, with existing gap orders handled first. Fixed profit 500 ticks and stop 400 ticks are checked against independent 1m OHLC, including both intraminute order priorities when both are touched. Tick width BTC0.1, ETH0.01 is a declared research input. Net here is after an illustrative native-scale 1 bp each leg and before funding. These are timing diagnostics, without exchange order queues, signed settlement fills, or native run attribution.",
        "model_outcomes": outcomes,
        "paths_sha256": digest(ROOT / "paths1985.json"), "bracket_diagnostic_sha256": digest(ROOT / "bracket1985.json"),
    }


def build():
    manifest = load(ROOT / "downloads1985.json")
    archives = {name: rec for name,rec in manifest.items() if name.endswith(".zip")}
    assert len(archives) == 20
    for name, row in archives.items():
        assert digest(PUBLIC / name) == row["sha256"] == (PUBLIC / (name + ".CHECKSUM")).read_text().split()[0]
    image, axis, hourly = png_data()
    publisher = (PUBLIC / "publisher441065.html").read_text(encoding="utf-8")
    assert all(value in publisher for value in ("df20367480981f1e97", "Super Trend 2 MACD", "2024-02-04 00:00:00"))
    assert "575.2528458059969" not in publisher
    close_positions_implied = CLOSED - COMMISSION
    turnover = COMMISSION / D("0.0001")
    average = turnover / 182
    assert D("40000") < average < D("46000")
    return {
        "coverage": [[1985, "Pending · native Supertrend merge and order clock unresolved",
            "The primary 2018 author publication and exact 2024 FMZ clock are verified. Independent image decoding confirms 182 native activity units across 73 plotted hours and a plausible ~4.26 USDT funding credit. Clock-correct complete-5m alternatives do not match the native main Supertrend line or the hourly broker output. BTC candidates have 116–136 modeled transactions with zero ambiguous both-touch minutes. No source-authorized causal native inputs, fills or strategy score are supported."]],
        "results": [],
        "metrics": [],
        "source": lineage(manifest),
        "terminal_cutoff": cutoff(),
        "native_publisher": {"origin": manifest["publisher441065.html"]["url"],
            "screenshot": {"url": manifest["chart-1985.png"]["url"], "sha256": IMAGE_SHA, "dimensions": [1751,1892]},
            "starting_assets_usdt": 50000, "account_free_usdt_display": D("50575.2"), "trade_counter": 182,
            "reported_closeout_usdt": CLOSED, "reported_open_position_usdt": D(0), "end_margin_usdt": D(0),
            "reported_commission_usdt": COMMISSION, "reported_estimated_net_usdt": ESTIMATE,
            "reported_curve_drawdown_pct": D("0.768"), "closeout_less_commission": close_positions_implied,
            "one_base_unit_1bp_commission_implied_turnover_usdt": turnover,
            "implied_turnover_per_displayed_activity_unit_usdt": average,
            "position_viability": "Final publisher portfolio is flat. Fee turnover supports the one-BTC 1 bp scale as a compatibility diagnostic. Exact native fee settings, all individual closed lots and closed-trade win rate do not follow from the aggregate panel."},
        "independent_volume_axis": {"eight_hour_tick_axis_pixels": axis, "number_of_orange_hour_bins": len(hourly),
            "integer_volume_totals": Counter(x["integer_base_volume"] for x in hourly.values()),
            "integer_volume_sum": sum(x["integer_base_volume"] for x in hourly.values()), "hour_map": hourly,
            "description": "At each plotted hour, use visible orange height / 5.5 through 6 px and require the rounded integer stable at endpoints and midpoint. Integer volume aligns with total trades in the account panel and preserves the original screenshot clock."},
        "funding": funding_proof(image, axis, manifest),
        "independent_policy_checks": diagnostics(hourly),
        "archive_receipts": archives,
        "remaining_requirements": [
            "Exact FMZ 2024 runtime settings and source-authorized 120m as-of sampling and recursive update behavior.",
            "Original order ledger or an independently source-bound fill trajectory, including any simulator tick cadence that produces the publisher's plotted activity.",
            "Attributed fees, funding, and actual individually closed native trade outcomes suitable for realized performance scoring.",
        ],
    }


if __name__ == "__main__":
    payload = (json.dumps(build(), ensure_ascii=False, indent=2, default=str) + "\n").encode("utf-8")
    (ROOT / REPORT).write_bytes(payload)
    print(REPORT, sha256(payload).hexdigest())
    print("Verified lineage, publisher image geometry and funding scale, 20 archives and six bracket policy comparisons.")
