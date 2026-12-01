from csv import DictReader
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import json
import struct

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
D = Decimal
UTC = timezone.utc
HOUR = timedelta(hours=1)
QUARTER = timedelta(minutes=15)
MONTHS = ("2023-10", "2023-11")
IMAGE_ID = "13ab3fc99751525f15f"
SOURCE_SHA = "1630b9461ddad2eea00d68ea1b95307d6deace8950bb21764773903f6122d9c4"
IMAGE_SHA = "8488f119cfa166ca75b6901f7f9d067fb3464d1ab976fcdf1214d006631e6165"
DISPLAY_CLOCK = timezone(timedelta(hours=8))
DISPLAYED_START = datetime(2023, 10, 23, 0, tzinfo=DISPLAY_CLOCK)
DISPLAYED_FINAL_BAR = datetime(2023, 11, 21, 23, tzinfo=DISPLAY_CLOCK)
WINDOW_START = DISPLAYED_START.astimezone(UTC)
WINDOW_END = DISPLAYED_FINAL_BAR.astimezone(UTC) + HOUR
OHLC_LABEL = tuple(map(D, ("36646.6", "37204.3", "36212.2", "36975.9")))
SCREENSHOT_VOL = D("90390.23")
CAPITAL = D("50000")

@dataclass(frozen=True)
class Candle:
    time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

def read_json(filename):
    return json.loads((ROOT / filename).read_bytes())

def stamp(ms):
    return datetime.fromtimestamp(int(ms) / 1000, UTC)

def archive_rows(symbol, variant):
    merged = []
    for month in MONTHS:
        file = A / f"{symbol}-{variant}-{month}.zip"
        digest = (A / (file.name + ".CHECKSUM")).read_text().split()[0]
        assert digest == sha256(file.read_bytes()).hexdigest()
        with ZipFile(file) as zip_file:
            with TextIOWrapper(zip_file.open(zip_file.namelist()[0])) as reader:
                merged.extend(dict(row) for row in DictReader(reader))
    return merged

def parse_bars(symbol, interval):
    rows = archive_rows(symbol, interval)
    fields = ("open", "high", "low", "close", "volume")
    bars = [Candle(stamp(r["open_time"]), *(D(r[k]) for k in fields)) for r in rows]
    spacing = QUARTER if interval == "15m" else HOUR
    assert all(b.time - a.time == spacing for a, b in zip(bars, bars[1:]))
    return [b for b in bars if WINDOW_START <= b.time < WINDOW_END]

def hourly_ohlc_from_quarters(bar_set):
    assert len(bar_set) == 4
    return (bar_set[0].open, max(b.high for b in bar_set), min(b.low for b in bar_set), bar_set[-1].close)

def ohlc(candle):
    return candle.open, candle.high, candle.low, candle.close

def base_ma(window, tick):
    assert len(window) == 3
    return tick * ((sum(sum(ohlc(b)) for b in window) / 12 / tick).to_integral_value(rounding=ROUND_HALF_UP))

def tick_round(value, tick):
    return tick * (value / tick).to_integral_value(rounding=ROUND_HALF_UP)

def limit_prices(base, tick):
    prices = {}
    for side, sign in (("L", -1), ("S", 1)):
        for index, shift in enumerate((4, 7, 10), 1):
            prices[side + str(index)] = tick_round(base * (1 + sign * D(shift) / 100), tick)
    return prices

def calc_causal(symbol, tick):
    hourly, quarter = parse_bars(symbol, "1h"), parse_bars(symbol, "15m")
    assert len(hourly) == 720 and len(quarter) == 2880
    qindex = {b.time: b for b in quarter}
    mismatches = []
    for b in hourly:
        group = [qindex[b.time + i * QUARTER] for i in range(4)]
        if ohlc(b) != hourly_ohlc_from_quarters(group):
            mismatches.append(b.time.isoformat())
    initial = hourly[:3]
    sma = base_ma(initial, tick)
    prices = limit_prices(sma, tick)
    quantity = {str(cap): {"long": str((cap / (sma * D(".93"))).quantize(D(".000000000001"))),
                           "short": str((cap / (sma * D("1.07"))).quantize(D(".000000000001")))}
                for cap in (D("10"), CAPITAL)}
    hits = {key: {"hours_with_strict_trade_through": 0, "first_market_witness": None} for key in prices}
    total = 0
    cross_sides = []
    for i in range(3, len(hourly)):
        begin = hourly[i].time
        assert hourly[i - 1].time + HOUR == begin
        level = limit_prices(base_ma(hourly[i - 3:i], tick), tick)
        group = [qindex[begin + j * QUARTER] for j in range(4)]
        passing_sides = set()
        for label, price in level.items():
            witness = next((b for b in group if (b.low < price if label.startswith("L") else b.high > price)), None)
            if witness is None:
                continue
            passing_sides.add(label[0])
            hits[label]["hours_with_strict_trade_through"] += 1
            if hits[label]["first_market_witness"] is None:
                hits[label]["first_market_witness"] = {
                    "first_close_confirmed_order_clock": begin.isoformat(),
                    "limit": str(price),
                    "observed_interval_open": witness.time.isoformat(),
                    "observed_interval_end_exclusive": (witness.time + QUARTER).isoformat(),
                    "quarterhour_ohlcv": [str(v) for v in (*ohlc(witness), witness.volume)],
                }
        total += bool(passing_sides)
        if len(passing_sides) > 1:
            cross_sides.append(begin.isoformat())
    funding = [row for row in archive_rows(symbol, "fundingRate") if WINDOW_START <= stamp(row["calc_time"]) < WINDOW_END]
    rates = [D(x["last_funding_rate"]) for x in funding]
    return {
        "market": symbol, "full_hour_rows": len(hourly), "quarterhour_rows": len(quarter),
        "ohlc_aggregation_mismatches": mismatches,
        "initial_three_bar_open_times_utc": [x.time.isoformat() for x in initial],
        "initial_three_ohlc": [[str(v) for v in ohlc(b)] for b in initial],
        "first_calculation_known_utc": (initial[-1].time + HOUR).isoformat(),
        "minimum_price_tick_assumed_for_diagnostic": str(tick),
        "initial_rounded_sma": str(sma), "initial_limit_prices": {k: str(v) for k, v in prices.items()},
        "initial_base_proposals": quantity,
        "hours_after_first_three_closed_inputs": len(hourly) - 3,
        "hours_with_any_strict_trade_through": total,
        "same_hour_both_sides_trade_through": cross_sides,
        "price_reachability_by_label": hits,
        "published_funding_rate_events": {
            "count": len(funding), "minimum": str(min(rates)), "maximum": str(max(rates)),
            "first": funding[0], "last": funding[-1], "count_inactive_or_below_zero": sum(r <= 0 for r in rates),
            "boundary": "Historical rates only. Actual position at the funding clock, associated marks and FMZ cash postings are unobserved.",
        },
    }, hourly, quarter

def publisher_numbers():
    principal = D("50000")
    same_report_estimated_return = D("4974.058842336002")
    closeout = D("5011.3833779999995")
    fee = D("61.527256335")
    period_days = D((WINDOW_END - WINDOW_START).days)
    exact_claimed_pnl_ratio = same_report_estimated_return / principal
    fee_subtraction = closeout - fee
    residual = same_report_estimated_return - fee_subtraction
    assert residual == D("24.2027206710025")
    displayed_digits = D(".001")
    assert (exact_claimed_pnl_ratio * 100).quantize(displayed_digits) == D("9.948")
    assert (exact_claimed_pnl_ratio * 365 / period_days * 100).quantize(displayed_digits) == D("121.035")
    assert (principal + same_report_estimated_return).quantize(D("1")) == D("54974")
    return {
        "initial_free_usdt": "50000",
        "opening_frozen_usdt": "0",
        "ending_free_usdt_displayed": "54974",
        "ending_frozen_usdt_displayed": "0",
        "trade_count_displayed": 12,
        "log_count_displayed": 33,
        "position_pnl_usdt_displayed": "0",
        "current_margin_usdt_displayed": "0",
        "closeout_pnl_usdt_displayed": str(closeout),
        "commission_usdt_displayed": str(fee),
        "estimated_returns_usdt_displayed": str(same_report_estimated_return),
        "net_return_quotient_exact_from_ui_fields": str(exact_claimed_pnl_ratio),
        "closeout_minus_commission_usdt_calculation": str(fee_subtraction),
        "unexplained_cash_residual_usdt_calculation": str(residual),
        "total_profit_percent_displayed": "9.948",
        "annual_return_365_day_linear_percent_displayed": "121.035",
        "max_drawdown_percent_displayed": "0.000",
        "red_top_right_value_unlabeled": "0.0000",
        "boundary": "Published native screenshot values. Display Trade Count cannot establish independent closed lifecycles, and the unevidenced cash residual cannot be relabelled as funding. Max drawdown is an observed rounded publisher profit-series statistic. Closed-trade win rate and marked-equity maximum drawdown cannot be derived from the image.",
    }

def make_report():
    source = (A / "source5004.md").read_bytes()
    publisher = (A / "publisher433004.html").read_bytes()
    native_image = (A / "publisher-cover.png").read_bytes()
    assert sha256(source).hexdigest() == SOURCE_SHA and sha256(native_image).hexdigest() == IMAGE_SHA
    assert IMAGE_ID.encode() in source and IMAGE_ID.encode() in publisher
    assert b"/m/copy-strategy/433004" in publisher
    assert struct.unpack(">II", native_image[16:24]) == (1749, 1898)
    assert b"initial_capital=10, calc_on_order_fills=false" in source
    assert b"strategy.initial_capital = 50000" in source
    assert b'{"eid":"Futures_Binance","currency":"BTC_USDT"}' in source
    for doc, needle in (
        ("pine-doc-en.html", "Other arguments can be set"),
        ("pine-doc-zh.html", "其它参数可以通过"),
        ("pine-local-engine.html", "cannot be backtested locally"),
        ("configuration.html", "Initial quote-currency and base-currency balances"),
        ("results-doc.html", "it counts profit records"),
    ):
        assert needle in (A / doc).read_text(encoding="utf-8"), doc
    btc, bh, bq = calc_causal("BTCUSDT", D(".10"))
    eth, _, _ = calc_causal("ETHUSDT", D(".01"))
    output = publisher_numbers()
    c, cq = bh[-1], bq[-4:]
    assert [bar.time for bar in bh if ohlc(bar) == OHLC_LABEL] == [datetime(2023, 11, 21, 15, tzinfo=UTC)]
    assert c.time == DISPLAYED_FINAL_BAR.astimezone(UTC)
    assert ohlc(c) == hourly_ohlc_from_quarters(cq)
    compressed_volume = sum(q.volume.quantize(D(".01"), rounding=ROUND_DOWN) for q in cq)
    assert compressed_volume == SCREENSHOT_VOL
    total_vol = sum(q.volume for q in cq)
    assert total_vol == c.volume == D("90390.254")
    low_bars = [q for q in bh if q.low == D("34446.30")]
    assert len(low_bars) == 1
    q_low = low_bars[0]
    assert q_low.time == datetime(2023, 11, 14, 18, tzinfo=UTC)
    book = read_json("downloads5004.json")
    for name, row in book.items():
        assert sha256((A / name).read_bytes()).hexdigest() == row["sha256"]
    report = {
        "id": 5004,
        "title": "Moving Average Envelop Channel Trend Following Strategy",
        "coverage": [[5004, "Pending · publisher native 50,000-USDT BTC backtest recovered",
            "The pinned publisher screenshot verifies a completed BTC backtest with 50,000 USDT initial assets and 4,974.058842336002 USDT estimated returns. Exact Binance 1h OHLC and the displayed 15m volume-aggregation check tie the chart to UTC+8. The raw native trade/equity records and a 24.2027206710025 USDT cash residual remain unresolved. Individual trade win rate and exact marked drawdown are unmeasured. No independent full backtest is scored."]],
        "results": [],
        "metrics": [],
        "publisher": {
            "strategy": "https://www.fmz.com/strategy/433004",
            "pinned_source_sha256": SOURCE_SHA,
            "exact_image": "https://www.fmz.com/upload/asset/" + IMAGE_ID + ".png",
            "exact_image_sha256": IMAGE_SHA,
            "image_dimensions": [1749, 1898],
            "binding": "The independent public publisher page and pinned GitHub markdown both embed this native backtest image. It shares the source's saved date labels, native venue/pair and chart legend. No association to a particular serialized fill ledger is present.",
            "publisher_screenshot_metrics": output,
        },
        "clock_proof": {
            "published_visible_ui_start": DISPLAYED_START.isoformat(sep=" "),
            "published_visible_ui_last_update": DISPLAYED_FINAL_BAR.isoformat(sep=" "),
            "hourly_candle_unique_in_sample": c.time.isoformat(),
            "hourly_candle_exact_prices": [str(v) for v in ohlc(c)],
            "market_hourly_volume": str(c.volume),
            "published_chart_volume": str(SCREENSHOT_VOL),
            "exchange_quarterhour_volumes": [str(q.volume) for q in cq],
            "tested_quarterhour_2dp_truncation_sum": str(compressed_volume),
            "price_marker_anchor_utc": q_low.time.isoformat(),
            "price_marker_anchor_low": str(q_low.low),
            "clock_inference": "The unlabelled host timezone is inferred as UTC+8 from the uniquely matching exact OHLC vector at the screenshot's last displayed hour. Applying that offset gives the likely 30-day run bounds. The final candle's four base volumes reproduce the displayed figure after truncating each to two decimals. A single candle supports the observation without proving a global host volume-rounding rule. The separate 34,446.30 low ties the chart and the archive without identifying a fill price.",
            "start_inferred_utc": WINDOW_START.isoformat(),
            "end_exclusive_inferred_utc": WINDOW_END.isoformat(),
        },
        "capital": {
            "original_author": "https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/",
            "declaration_value": "10",
            "fmz_sizing_assignment_literal": "50000",
            "native_broker_cash_observed": "50000",
            "observed_progress": "This settles the native screenshot's starting cash. It does not identify the compiler's runtime field binding or prove that removing the assignment from a compatibility engine preserves all FMZ order semantics.",
        },
        "data_diagnostic": {
            "study_scope": "Single next-hour reachability with closed prior three complete hourly OHLC4 bars from the recovered sample start and exact source default level percentages. No pre-roll or undocumented host warm-up was assigned, and actual first orders can depend on template settings. Recompute each hour from flat reference using the provisional minticks; never emulate pending/order/position state or count these as fills. Strict inequality rules remove mere touches. Sources and venue fees cannot be inferred from this count.",
            "assets": [btc, eth],
        },
        "host_rules": {
            "official_pine_en": "https://www.fmz.com/doc/9293",
            "official_pine_zh": "https://www.fmz.com/doc/9315",
            "strategy_header": "FMZ reference's supported argument list omits Pine header initial_capital and documents UI configuration for other strategy traits.",
            "backtest_configuration": "https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving",
            "balance_provenance": "Backtest configuration's balance/stocks set account initialization independently. This strategy's frontmatter omits these optional fields. Its screenshot directly records the observed native FreeUSDT.",
            "public_implementation_boundary": "The rendered Copy and Backtest control requires FMZ sign-in, and the public local engine does not execute Pine strategies. Raw HTTP entrypoint boot page is not a native receipt.",
            "local_engine": "https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine",
            "results_interpretation": "https://www.fmz.com/user-guide/backtesting-system/reading-backtest-results",
            "metrics_definition_boundary": "Current official result definition uses profit series for drawdown, and winningRate counts upward profit observations instead of individual closed trades. A rounded 0.000% therefore supplies display evidence only.",
        },
        "archive_manifest": book,
        "remaining_dependency": "Need a specific native FMZ execution log/version with assignment acceptance and actual sizing balance, same-entry exits, dated constituent fill quantity/fees/funding and profit-series records. The published screenshot independently resolves the 50,000 USDT capital used by that run and its labelled aggregate. No scored mutable account or fabricated holdout variants.",
    }
    output = ROOT / "fmz-native-round83-5004-publisher-capital-clock.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print("Publisher account capital and performance:", output)
    print("Canonical sha256", sha256(output.read_bytes()).hexdigest())
    for r in (btc, eth):
        print(r["market"], "source-sizing first SMA", r["initial_rounded_sma"], "archive hits", r["hours_with_any_strict_trade_through"], "funding events", r["published_funding_rate_events"]["count"])

if __name__ == "__main__":
    make_report()
