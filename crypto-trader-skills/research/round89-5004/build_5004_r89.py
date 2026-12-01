from collections import Counter, defaultdict
from datetime import timedelta, datetime, timezone
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import json

from PIL import Image

from model_5004_r89 import D, H, CAPITAL, LEVELS, START, END, feed, iso, ts

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
EXPECTED = {
    "source5004.md": "1630b9461ddad2eea00d68ea1b95307d6deace8950bb21764773903f6122d9c4",
    "publisher-cover.png": "8488f119cfa166ca75b6901f7f9d067fb3464d1ab976fcdf1214d006631e6165",
}
NATIVE_GROSS = D("5011.3833779999995")
NATIVE_FEES = D("61.527256335")
NATIVE_NET = D("4974.058842336002")
CASH_RESIDUAL = NATIVE_NET - (NATIVE_GROSS - NATIVE_FEES)
OUTPUT = ROOT / "fmz-native-round89-5004-lineage-broker.json"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def percent(x, n):
    return round(100 * x / n, 6)


def source_lineage():
    fmz = (A / "source5004.md").read_text(encoding="utf-8").splitlines()
    begin = fmz.index("//@version=4")
    end = fmz.index('\x60\x60\x60', begin)
    fmz = [s.rstrip() for s in fmz[begin:end] if s.strip()]
    change = "strategy.initial_capital = 50000"
    assert fmz.count(change) == 1
    reduced = [line for line in fmz if line != change]
    revisions = []
    for revision in range(1, 7):
        j = json.loads((A / f"author-v1-rev-{revision}.json").read_bytes())
        decoded = j["source"].replace("\r\n", "\n")
        raw = [s.rstrip() for s in decoded.splitlines() if s.strip()]
        lines = raw[raw.index("//@version=4"):] if "//@version=4" in raw else raw
        revisions.append({
            "version": j["version"],
            "published_at": j["created"],
            "access": j["scriptAccess"],
            "source_sha256_lf": sha256(decoded.encode()).hexdigest(),
            "pinned_pine_body_equal_after_excluding_fmz_assignment": lines == reduced,
        })
    assert [r["pinned_pine_body_equal_after_excluding_fmz_assignment"] for r in revisions] == [True] + [False] * 5
    assert revisions[0]["source_sha256_lf"] == "32e83501f608ca778e111123af225c8a7de2f4a855e8e773191751f66526946d"
    return {
        "author": "CraZy_HuT",
        "title": "HatiKO Envelopes",
        "author_public_page": "https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/",
        "author_version_download_base": "https://pine-facade.tradingview.com/pine-facade/get/PUB%3BAeasNCettsee6r8mU3I7cLul8jpdbUxc/",
        "revisions": revisions,
        "added_fmz_executable_line": change,
        "capital_declaration": "The common original strategy() declaration uses 10. The pinned FMZ strategy additionally assigns the 50,000 field and its native public account status independently shows 50,000 free USDT initially.",
        "  comparison".strip(): "Ignore CRLF, blank lines and line-end whitespace. Start at the Pine version directive.",
    }


def chart_raster():
    im = Image.open(A / "publisher-cover.png").convert("RGB")
    assert im.size == (1749, 1898)
    raster = im.load()
    c = Counter(x for x in range(50, 1670) for y in range(1625, 1740) if raster[x, y] == (247, 163, 92))
    activity = []
    for _, g in groupby(enumerate(x for x in sorted(c) if c[x] >= 3), key=lambda d: d[1] - d[0]):
        cols = [x for _, x in g]
        pixels = [(x, y) for x in cols for y in range(1625, 1740) if raster[x, y] == (247, 163, 92)]
        activity.append([min(cols), max(cols), min(y for _, y in pixels), max(y for _, y in pixels), len(pixels)])
    assert activity == [[147,172,1669,1705,962],[987,1012,1703,1705,78],[1039,1064,1690,1705,416],[1302,1327,1694,1705,312]]

    sample_x = [60, 400, 965, 1200, 1500]
    blue = {x: [y for y in range(1400, 1620) if raster[x, y] == (124, 181, 236)] for x in sample_x}
    assert blue == {60:[1567],400:[1560],965:[1560],1200:[1477],1500:[1425,1426]}
    orange_dates = ["2023-10-24", "2023-11-09", "2023-11-10", "2023-11-15"]
    upper_context = feed("BTCUSDT")[2]
    candidate = []
    for delta in range(-3, 4):
        errors = []
        for x in range(250, 1550):
            hour = ts("2023-11-10T19:00") + (round((x - 52) / 6) + delta) * H
            mean = float(sum(sum(upper_context[hour - j * H][:4]) for j in (1, 2, 3)) / 12)
            for factor in (1.04, 1.07, 1.10, .96, .93, .90):
                y = round(648.5 + (36000 - mean * factor) * .0403)

                def looks_like_envelope(rgb):
                    r, g, b = rgb
                    return r - g >= 45 and r - b >= 45 if factor > 1 else g - r >= 20 and g - b >= 10

                errors.append(min((abs(y - a) for a in range(y - 24, y + 25) if looks_like_envelope(raster[x, a])), default=25))
        candidate.append({"phase_hours": delta, "sample_predictions": len(errors),
                          "mean_nearest_color_pixel_error": round(sum(errors) / len(errors), 6),
                          "within_3px_pct": percent(sum(v <= 3 for v in errors), len(errors))})
    assert min(candidate, key=lambda v: v["mean_nearest_color_pixel_error"])["phase_hours"] == 0
    assert candidate[3]["within_3px_pct"] > 94
    return {
        "publisher_image": "https://www.fmz.com/upload/asset/13ab3fc99751525f15f.png",
        "image_extent": list(im.size),
        "trade_volume_bar_rectangles": [dict(zip(("x1", "x2", "y1", "y2", "exact_rgb_pixels"), pixel, strict=True)) for pixel in activity],
        "trade_volume_cohort_dates_utc_plus_8": orange_dates,
        "daily_axis_basis": "Bottom labels and their evenly spaced ticks. Positions of the four orange bars align with 24 Oct, 9 Nov, 10 Nov and 15 Nov. These are aggregate activity days.",
        "estimated_return_line_samples_y": blue,
        "estimated_return_first_plateau_usdt_indicative": [200, 300],
        "estimated_return_second_plateau_usdt_indicative": [3050, 3250],
        "range_method": "Screenshot PnL line readings use 0 at y1567 and grid scaling near 500 USDT per 14.3 pixels. Deliberately widened bounds are descriptive plotted levels without attached ledger rows.",
        "upper_envelope_clock_tests": candidate,
        "envelope_boundary": "Visual association of line level and one-hour shift at raster resolution. Adjacent +1h phase also has low error; this check cannot in isolation distinguish the exact market execution order or equivalent rendering.",
    }


def brokerage():
    lanes = json.loads((ROOT / "r89-broker5004.json").read_bytes(), parse_float=D)
    alternatives = ("primary", "both_price_improvements", "same_id_priority_with_improvements")
    diagnostics = {}
    for m, variants in lanes.items():
        _, _, _, by_hour = feed(m)
        rest = json.loads((A / f"{m}-funding-rest.json").read_bytes(), parse_float=D)
        actual = {r["fundingTime"] // H * H: r for r in rest}
        assert len(by_hour) == len(actual) == 90
        assert all(p[0] == D(actual[t]["fundingRate"]) for t, p in by_hour.items())
        rows = {}
        for name, lane in variants.items():
            if name not in alternatives:
                continue
            lots = lane["closed_lots"]
            price = sum(LEVELS[x["name"]][0] * (D(x["exit_price"]) - D(x["entry_price"])) * D(x["qty"]) for x in lots)
            fees = sum(D(x["price"]) * D(x["qty"]) / 10000 for x in lane["fills"])
            carry = sum(D(x["amount"]) for x in lane["funding_rows"])
            flat = not lane["ending_positions"]
            assert price == D(lane["gross"]) and fees == D(lane["all_fees"])
            assert flat and price - fees + carry == D(lane["net"]) and len(lots) * 2 == lane["orders_count"]
            day_quantity = defaultdict(D)
            for fill in lane["fills"]:
                at = datetime.fromtimestamp(fill["time"] / 1000, timezone.utc) + timedelta(hours=8)
                day_quantity[at.date().isoformat()] += D(fill["qty"])
            first_plateau = D(next(value for t, value in lane["equity_path"] if t == ts("2023-10-28T00:00")-1)) - CAPITAL
            gross_delta, fee_delta = price - NATIVE_GROSS, fees - NATIVE_FEES
            native_comparison = None
            if m == "BTCUSDT":
                native_comparison = {
                    "gross_difference_usdt": gross_delta,
                    "fees_difference_usdt": fee_delta,
                    "funding_minus_unassigned_native_cash_movement": carry - CASH_RESIDUAL,
                    "net_difference_usdt": D(lane["net"]) - NATIVE_NET,
                }
            rows[name] = {
                "closed_lots": len(lots),
                "execution_events": lane["orders_count"],
                "first_plateau_on_2023_10_28_utc_usdt": first_plateau,
                "gross_price_only": price,
                "model_fee_rate": "0.0001",
                "trade_fees": fees,
                "funding": carry,
                "net_after_fees_and_funding": lane["net"],
                "ending_position_flat": flat,
                "filled_base_units_by_utc_plus_8_days": dict(day_quantity),
                "native_btc_comparison": native_comparison,
                "fills": [dict(row, time_utc=iso(row["time"])) for row in lane["fills"]],
                "funding_rows": [dict(row, time_utc=iso(row["time"])) for row in lane["funding_rows"]],
            }
        diagnostics[m] = {
            "public_monthly_and_rest_funding_rate_records_agree": len(actual),
            "rest_rows_with_direct_mark_price": sum(bool(r.get("markPrice")) for r in actual.values()),
            "2023_11_09_16_utc_funding_reference": actual[ts("2023-11-09T16:00")],
            "candidates": rows,
        }
    btc = diagnostics["BTCUSDT"]["candidates"]
    assert list(btc["same_id_priority_with_improvements"]["filled_base_units_by_utc_plus_8_days"]) == [
        "2023-10-24", "2023-11-09", "2023-11-10", "2023-11-15"]
    assert len(btc["both_price_improvements"]["filled_base_units_by_utc_plus_8_days"]) == 4
    common = {n: str(btc[n]["filled_base_units_by_utc_plus_8_days"]["2023-11-09"]) for n in btc}
    assert common["same_id_priority_with_improvements"] == "1.282"
    assert common["both_price_improvements"] == "2.564"
    assert btc["same_id_priority_with_improvements"]["first_plateau_on_2023_10_28_utc_usdt"] > 600
    return diagnostics


def main():
    manifest = json.loads((ROOT / "downloads5004.json").read_bytes())
    for name, expected in EXPECTED.items():
        assert manifest[name]["sha256"] == digest(A / name) == expected
    evidence = {
        "id": 5004,
        "title": "Moving Average Envelop Channel Trend Following Strategy",
        "coverage": [[
            5004,
            "Pending · original author revision and publisher 50k BTC cash corroborated",
            "TradingView author v1 matches the pinned FMZ Pine body except its added 50,000-capital assignment. The public native BTC chart's UTC+8, 1h envelopes and four fill-volume cohorts are verified. BTC/ETH causal FMZ tick diagnostics remain sensitive to native price improvement and shared exit IDs. The best timing/funding candidate misses the native gross by 425.054 USDT and the first settled equity plateau by more than 300 USDT. Exact native fills, fee schedule and portfolio path are missing. No independent scored lifecycle in this companion.",
        ]],
        "results": [],
        "metrics": [],
        "author_lineage": source_lineage(),
        "public_native_evidence": {
            "publisher": manifest["publisher433004.html"]["url"],
            "pinned_source": manifest["source5004.md"]["url"],
            "sha256": EXPECTED,
            "chart_timeframes": {"strategy_chart": "1h", "synthetic_underlying": "15m"},
            "window_utc": [iso(START), iso(END)],
            "trade_count_field": 12,
            "initial_free_cash_usdt": str(CAPITAL),
            "ending_open_position_and_margin_observed": "0",
            "gross_closeout_usdt": NATIVE_GROSS,
            "displayed_commission_usdt": NATIVE_FEES,
            "displayed_estimated_return_usdt": NATIVE_NET,
            "unassigned_cash_adjustment_usdt": CASH_RESIDUAL,
            "publisher_sampled_drawdown_percent_display": "0.000",
            "cash_adjustment_boundary": "Funding is plausible by date and size. The chart shows no actual cost or income ledger and does not identify that residual as funding.",
        },
        "raster_verification": chart_raster(),
        "public_broker_diagnostics": brokerage(),
        "simulation_input_boundary": {
            "strategy": "All selected lengths, channels and order/position thresholds use verified author-v1 source defaults. Warm-up reads previous completed venue hours before the fixed native start. The independently matched native screenshot determines the fixed dates and 50k cash.",
            "clock": "Process 1h decisions from three already confirmed hour blocks. The FMZ published 15m interpolation creates synthetic events. Archived monthly Binance futures OHLC, funding rates and 1h mark prices are checksummed. REST funding history independently confirms all rates.",
            "execution": "Primary uses a modeled 1bp fee, 0.001 base quantity floor, illustrative leverage 10, and individual linked exit prices. Both-price-improvements applies synthetic quote price to resting fills. The shared-ID sensitivity retains only the last active attachment (S3/L3) and keeps market close logic. All three apply modeled funding at hourly settlement pass before new fills; hourly mark prices supply pre-November absent REST marks.",
            "native_validation": "Current FMZ simulated-tick docs describe top-of-book and matching at a limit price once resting. They do not supply a version-pinned 2023 FMZ Pine bridge or its exact exit-ID priority, liquidity, cost or position/account state. Alternative synthetic 15m branches are diagnostic examples, not native results or recorded fills.",
            "next_evidence": "Exact ordered public native trade and profit-series export, or a runnable archived 2023 FMZ Pine engine with matching inputs and the publisher's complete properties.",
        },
        "sources": {name: manifest[name]["url"] for name in (
            "fmz-tick-algorithm.html", "fmz-funding-mechanism.html", "fmz-matching.html",
            "tradingview-pine-v4-strategies.html", "BTCUSDT-funding-rest.json", "ETHUSDT-funding-rest.json"
        )},
        "checksum_manifest": {name: m for name, m in manifest.items() if name.endswith(".zip")},
        "model_sha256": digest(ROOT / "model_5004_r89.py"),
        "diagnostic_sidecar_sha256": digest(ROOT / "r89-broker5004.json"),
    }
    OUTPUT.write_bytes((json.dumps(evidence, indent=2, ensure_ascii=False, default=str) + "\n").encode())
    print(OUTPUT.name, digest(OUTPUT))


if __name__ == "__main__":
    main()
