from csv import reader
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import json
import struct

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
OUTPUT = "fmz-native-round85-3190-publisher-capital-marked-drawdown.json"
SOURCE_SHA = "c9c0110628befd61ee032957402de675e3b75fad981cd2e4424f8bab01012cc1"
IMAGE_SHA = "f5705ad913de5ee8261a07c169a481e9d380f96d370372add04cdf80b8947bfc"
UTC = timezone.utc
UTC8 = timezone(timedelta(hours=8))
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
CAPITAL = D("50000")
FEE = D("4.749416879")
MARGIN = D("4749.4168791")
UNREALIZED = D("35876.239209")
ESTIMATE = D("33828.96995865001")
QTY_STEP = D("0.001")


def dt(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


START = datetime(2022, 12, 5, tzinfo=UTC8).astimezone(UTC)
END = datetime(2023, 12, 11, tzinfo=UTC8).astimezone(UTC)
TERMINAL_DAY = dt("2023-12-10")
ENTRY_CLOCK = dt("2023-06-15")
VALUE_CLOCK = dt("2023-12-09T16:00")


@dataclass(frozen=True)
class Candle:
    time: datetime
    open: D
    high: D
    low: D
    close: D
    volume: D

    def values(self):
        return [self.open, self.high, self.low, self.close, self.volume]


def ms_datetime(milli):
    seconds, rest = divmod(int(milli), 1000)
    return datetime.fromtimestamp(seconds, UTC) + timedelta(milliseconds=rest)


def settlement_hour(timestamp):
    return timestamp.replace(minute=0, second=0, microsecond=0)


def archived_rows(filename):
    with ZipFile(PUBLIC / filename) as source, TextIOWrapper(source.open(source.namelist()[0])) as handle:
        yield from (row for row in reader(handle) if row[0].isdigit())


def candle_data(pattern, spacing):
    candles = [
        Candle(ms_datetime(row[0]), *(D(field) for field in row[1:6]))
        for path in sorted(PUBLIC.glob(pattern)) for row in archived_rows(path.name)
    ]
    assert candles and all(b.time - a.time == spacing for a, b in zip(candles, candles[1:]))
    return candles


def aggregate(candles):
    return Candle(
        candles[0].time,
        candles[0].open,
        max(c.high for c in candles),
        min(c.low for c in candles),
        candles[-1].close,
        sum(c.volume for c in candles),
    )


def cutoff_match(hourly, daily):
    target = list(map(D, ("43734.2", "44075.5", "43624", "43945.4")))
    markers = {c.time: c for c in hourly}
    candidates = []
    for shift in range(-24, 25):
        start = TERMINAL_DAY + HOUR * shift
        candles = [markers[start + HOUR * j] for j in range(24)]
        for length in range(1, 25):
            if aggregate(candles[:length]).values()[:4] == target:
                candidates.append((start, length))
    assert candidates == [(TERMINAL_DAY, 16)]
    exact = [markers[TERMINAL_DAY + HOUR * j] for j in range(16)]
    result = aggregate(exact)
    assert result.volume == D("94382.761") and exact[-1].time + HOUR == END
    full = next(c for c in daily if c.time == TERMINAL_DAY)
    return {
        "partial_day_first_open_utc": TERMINAL_DAY.isoformat(),
        "cutoff_exclusive_utc": END.isoformat(),
        "native_saved_cutoff": END.astimezone(UTC8).isoformat(),
        "one_hour_bars": 16,
        "matches_in_49_candidate_hourly_opens_times_24_prefix_lengths": len(candidates),
        "fields": ["open", "high", "low", "close", "base_btc_volume"],
        "publisher_partial": [*target, D("94382.66")],
        "archive_partial": result.values(),
        "archive_complete_utc_day": full.values(),
        "archive_minus_native_partial_base_btc_volume": result.volume - D("94382.66"),
    }


def rate_diagnostics(daily, with_warmup):
    series = daily if with_warmup else [c for c in daily if c.time >= START]
    roc = [((c.close / series[i - 365].close) - 1) * 100 if i >= 365 else None for i, c in enumerate(series)]
    signals = []
    known = [r for c, r in zip(series, roc) if r is not None and START <= c.time and c.time + DAY <= END]
    for i in range(367, len(series)):
        current = series[i]
        decision = current.time + DAY
        if START <= decision < END:
            before, previous, latest = roc[i - 2:i + 1]
            long = before <= 0 < previous and latest > 0
            short = before >= 0 > previous and latest < 0
            if long or short:
                signals.append({
                    "direction": "long" if long else "short",
                    "three_daily_opens_utc": [c.time.isoformat() for c in series[i - 2:i + 1]],
                    "three_roc_pct": [before, previous, latest],
                    "decision_at_daily_close_utc": decision.isoformat(),
                    "signal_close": current.close,
                    "next_utc_daily_open": series[i + 1].open,
                    "365_day_denominator_close": series[i - 365].close,
                })
    return {
        "complete_roc_observations": len(known), "largest_roc_pct": max(known), "polarity_candidates": signals,
    }


def funding_data():
    archived = {}
    for path in sorted(PUBLIC.glob("BTCUSDT-fundingRate-*.zip")):
        for timestamp, interval, rate in archived_rows(path.name):
            assert interval == "8"
            stamp = settlement_hour(ms_datetime(timestamp))
            assert stamp not in archived
            archived[stamp] = D(rate)
    rest = {}
    for item in json.loads((PUBLIC / "funding-rest3190.json").read_bytes()):
        assert item["symbol"] == "BTCUSDT"
        stamp = settlement_hour(ms_datetime(item["fundingTime"]))
        assert stamp not in rest and D(item["fundingRate"]) == archived[stamp]
        rest[stamp] = D(item["markPrice"]) if item.get("markPrice") else None
    assert len(rest) == 537 and list(rest) == sorted(rest)
    assert list(rest)[0] == ENTRY_CLOCK and list(rest)[-1] == END
    assert all(later - earlier == HOUR * 8 for earlier, later in zip(rest, list(rest)[1:]))
    return archived, rest


def marked_curve(hourly, marks, rates, qty, entry):
    cumulative = D(0)
    path = []
    for c in hourly:
        if ENTRY_CLOCK <= c.time <= VALUE_CLOCK:
            if ENTRY_CLOCK < c.time and c.time in rates:
                cumulative -= qty * rates[c.time] * marks[c.time].open
            value = CAPITAL + (c.open - entry) * qty - FEE + cumulative
            path.append((c.time, value))
    return cumulative, path


def drawdown(path, utc_sample_hour):
    peak, peak_at = CAPITAL, ENTRY_CLOCK
    out = {"max_drawdown_ratio": D(0)}
    for timestamp, equity in path:
        if utc_sample_hour is not None and timestamp.hour != utc_sample_hour:
            continue
        if equity > peak:
            peak, peak_at = equity, timestamp
        ratio = (peak - equity) / peak
        if ratio > out["max_drawdown_ratio"]:
            out = {
                "max_drawdown_ratio": ratio,
                "max_drawdown_pct": ratio * 100,
                "peak_equity_usdt": peak,
                "trough_equity_usdt": equity,
                "peak_utc": peak_at.isoformat(),
                "trough_utc": timestamp.isoformat(),
                "peak_to_trough_usdt": peak - equity,
            }
    return out


def build():
    receipt = json.loads((ROOT / "downloads3190.json").read_bytes())
    archives = {n: {k: info[k] for k in ("url", "sha256")} for n, info in receipt.items() if n.endswith(".zip")}
    assert len(archives) == 78
    for name, proof in archives.items():
        data_sha = sha256((PUBLIC / name).read_bytes()).hexdigest()
        assert data_sha == proof["sha256"] == (PUBLIC / (name + ".CHECKSUM")).read_text().split()[0]

    image = (PUBLIC / "publisher-cover.png").read_bytes()
    source = (PUBLIC / "source3190.md").read_bytes()
    publisher = (PUBLIC / "publisher435134.html").read_text(encoding="utf-8")
    assert sha256(source).hexdigest() == SOURCE_SHA
    assert sha256(image).hexdigest() == IMAGE_SHA
    assert struct.unpack(">II", image[16:24]) == (1751, 1898)
    assert all(token in source for token in (
        b"123ee9b038b01666b0d", b"initial_capital=1000", b"strategy.initial_capital = 50000",
        b"initial_capital * 0.95", b"commission_value=0.18", b"defval=365", b"defval=200", b"defval=10",
        b"stopLoss = close * (1-stopLossInput/100)", b"inRange := true",
        b"ta.crossover(roc, midlineConst)[1] and roc>0", b"2022-12-05 00:00:00", b"2023-12-11 00:00:00",
    ))
    assert all(token in publisher for token in (
        "123ee9b038b01666b0d", "strategy.initial_capital = 50000", "2022-12-05 00:00:00", "2023-12-11 00:00:00",
    ))

    btc = candle_data("BTCUSDT-1d-*.zip", DAY)
    eth = candle_data("ETHUSDT-1d-*.zip", DAY)
    hourly = candle_data("BTCUSDT-1h-*.zip", HOUR)
    marks = {c.time: c for c in candle_data("markPriceKlines-BTCUSDT-1h-*.zip", HOUR)}
    hour_map = {c.time: c for c in hourly}
    warmup = rate_diagnostics(btc, True)
    cold = rate_diagnostics(btc, False)
    eth_diagnostic = rate_diagnostics(eth, True)
    assert not cold["polarity_candidates"]
    assert len(warmup["polarity_candidates"]) == 1 and warmup["largest_roc_pct"] < 200
    signal = warmup["polarity_candidates"][0]
    assert signal["direction"] == "long" and signal["decision_at_daily_close_utc"] == ENTRY_CLOCK.isoformat()
    assert signal["next_utc_daily_open"] == signal["signal_close"] == hour_map[ENTRY_CLOCK].open == D("25115.90")
    assert len(eth_diagnostic["polarity_candidates"]) == 8

    cash_order = CAPITAL * D("0.95")
    qty = (cash_order / signal["signal_close"]).quantize(QTY_STEP, rounding=ROUND_DOWN)
    assert qty == D("1.891")
    model_leverage = 10
    entry = MARGIN * model_leverage / qty
    native_value_price = (MARGIN * model_leverage + UNREALIZED) / qty
    assert entry == D("25115.901") and native_value_price == hour_map[VALUE_CLOCK].open == D("44088")
    assert hour_map[VALUE_CLOCK - HOUR].close == native_value_price
    assert (entry * qty * D("0.0001")).quantize(D("0.000000001"), rounding=ROUND_HALF_UP) == FEE
    hold_low = min((c for c in hourly if ENTRY_CLOCK <= c.time < END), key=lambda c: c.low)
    stop = signal["signal_close"] * D("0.90")
    prose_stop = signal["signal_close"] * D("0.94")
    assert hold_low.low == D("24581") > prose_stop > stop
    annualized = ESTIMATE / CAPITAL * 365 * 100 / D((END - START).days)
    assert annualized.quantize(D("0.001"), rounding=ROUND_HALF_UP) == D("66.564")

    rates, rest_marks = funding_data()
    implied = ESTIMATE - UNREALIZED + FEE
    assert implied == D("-2042.51983347099")
    modeled_funding, path = marked_curve(hourly, marks, rates, qty, entry)
    eligible = [stamp for stamp in rest_marks if ENTRY_CLOCK < stamp <= VALUE_CLOCK]
    assert len(eligible) == 533 and sum(rest_marks[stamp] is not None for stamp in eligible) == 119
    blended = -sum(qty * rates[stamp] * (rest_marks[stamp] or marks[stamp].open) for stamp in eligible)
    assert modeled_funding == D("-2042.2142468754509568969")
    assert blended == D("-2042.2134361108279698931")
    first_later = VALUE_CLOCK + HOUR * 8
    next_debit = -qty * rates[first_later] * rest_marks[first_later]
    inferred_free = CAPITAL - MARGIN - FEE + implied + next_debit
    assert inferred_free.quantize(D("0.1"), rounding=ROUND_DOWN) == D("43186.1")

    daily_at_16 = drawdown(path, 16)
    assert daily_at_16["max_drawdown_pct"].quantize(D("0.001"), rounding=ROUND_HALF_UP) == D("20.088")
    assert daily_at_16["peak_utc"] == "2023-06-23T16:00:00+00:00"
    assert daily_at_16["trough_utc"] == "2023-09-11T16:00:00+00:00"

    return {
        "coverage": [[3190, "Pending · native starting equity and one open BTC entry verified",
            "Publisher native run proves 50,000 USDT equity, one entry, no closed BTC positions, and marked drawdown 20.088%. Independent exchange tape reproduces the ROC-confirmed entry, stop survival, terminal clock and marked drawdown rounding. Native full order/host export is absent, funding reconciliation retains about 0.306 USDT residual, and no faithful closed BTC or ETH path is proven."]],
        "results": [],
        "metrics": [],
        "provenance": {
            "pinned_source": {"url": receipt["source3190.md"]["url"], "sha256": SOURCE_SHA},
            "native_publisher": receipt["publisher435134.html"]["url"],
            "publisher_image": {"url": receipt["publisher-cover.png"]["url"], "sha256": IMAGE_SHA, "size_px": [1751, 1898]},
            "funding_archive_docs": "https://www.fmz.com/bbs-topic/10145",
            "funding_rest": receipt["funding-rest3190.json"]["url"],
            "reported_statistics_basis": receipt["results-doc.html"]["url"],
            "raw_provider_archives": archives,
        },
        "publisher_native_btc": {
            "market": "Futures_Binance BTC_USDT swap", "chart_period": "1d", "base_period": "1h",
            "start_local": START.astimezone(UTC8).isoformat(), "cutoff_local": END.astimezone(UTC8).isoformat(),
            "initial_assets_usdt": CAPITAL, "free_usdt_display": D("43186.1"), "free_difference_display": D("-6813.8"),
            "account_update_local": "2023-12-10 08:00:00", "log_count": 5, "trade_count": 1,
            "completed_positions": 0, "gross_closeout_pnl_usdt": D(0), "open_position_pnl_usdt": UNREALIZED,
            "current_margin_usdt": MARGIN, "commission_usdt": FEE, "estimated_return_usdt": ESTIMATE,
            "marked_return_pct": D("67.658"), "annualized_pct": D("66.564"), "recomputed_annualized_pct": annualized,
            "marked_chart_max_drawdown_pct": D("20.088"), "sharpe": D("0.114"), "volatility_pct": D("5.597"),
            "metric_scope": "The ending native portfolio contains a long. The one-entry panel, closeout counter and open position are independently consistent with zero completed positions. The estimated return and drawdown are marked chart measures.",
        },
        "terminal_clock": cutoff_match(hourly, btc),
        "source_and_entry": {
            "pine_header_initial_capital": 1000, "pine_assignment_initial_capital": 50000,
            "pine_header_commission_pct": D("0.18"), "position_cash_pct": D("95"), "roc_calendar_days": 365,
            "bubble_roc_pct": 200, "fixed_ratio_usd": 400, "increase_usd": 200,
            "executable_default_stop_pct": 10, "article_description_stop_pct": 6,
            "time_gate": "Executable inRange := true; external saved end stops evaluation without author-directed forced close.",
            "saved_chart_without_external_prehistory": cold, "with_public_365_day_history": warmup,
            "cash_order_usdt": cash_order, "reconstructed_quantity_btc": qty,
            "market_boundary_price": hour_map[ENTRY_CLOCK].open,
            "implied_fill_price_at_10x": entry, "effective_fee_pct_consistent_with_display": D("0.01"),
            "inferred_fill_slippage_usdt_from_hour_boundary": entry - hour_map[ENTRY_CLOCK].open,
            "modeled_10_pct_stop_usdt": stop, "contrasting_prose_6_pct_stop_usdt": prose_stop,
            "lowest_holding_hour_low_usdt": hold_low.low, "lowest_holding_hour_open_utc": hold_low.time.isoformat(),
            "modeled_mark_price_at_native_position_pnl": native_value_price,
            "independent_mark_trade_boundary_utc": VALUE_CLOCK.isoformat(),
            "scope_limit": "Exact price/fee/margin correspondence and the matched marked DD corroborate this historic reconstruction. The formal broker configuration, native order trace, precise prehistory delivery and simulator spread implementation remain unavailable.",
        },
        "funding_reconciliation": {
            "archive_rest_rate_timestamp_matches_after_hour_alignment": len(rest_marks),
            "events_after_candidate_entry_through_modeled_native_valuation": len(eligible),
            "events_with_stored_binance_rest_mark": 119,
            "events_requiring_public_archive_hourly_mark_as_proxy": 414,
            "implicit_adjustment_beyond_open_pnl_and_fee": implied,
            "funding_using_archive_marks_usdt": modeled_funding,
            "funding_using_official_rest_marks_plus_missing_mark_proxy_usdt": blended,
            "mixed_proxy_funding_minus_native_implicit_adjustment_usdt": blended - implied,
            "next_funding_settlement_utc": first_later.isoformat(),
            "next_official_rest_mark_funding_debit_usdt": next_debit,
            "free_usdt_following_next_debit_from_native_implied_funding": inferred_free,
            "limits": "FMZ confirms that its futures chart includes funding. Public Binance rate/mark data account for nearly all of the native implied adjustment on this timing basis. The native funding ledger is unavailable and the remaining difference is left unreconciled.",
        },
        "marked_drawdown_reconstruction": {
            "basis": "50,000 capital plus open BTC quantity times hourly trade open less inferred average fill, less disclosed opening commission, plus cumulative realized modeled funding using the recorded rates and hourly mark opens. No hypothetical close is injected.",
            "daily_at_16_utc": daily_at_16,
            "daily_at_00_utc_sensitivity": drawdown(path, 0),
            "daily_at_08_utc_sensitivity": drawdown(path, 8),
            "all_available_hour_open_sensitivity": drawdown(path, None),
            "native_rounded_marked_drawdown_matches_daily_16_utc": True,
            "closed_lot_drawdown": None,
        },
        "eth_diagnostic": {
            "identical_roc_rule_on_public_365_day_history": eth_diagnostic,
            "limits": "The catalogue provides a BTC saved run. ETH indicator candidates and the prior Pine-compatible modeled closes do not establish an authored ETH broker lifecycle, fee and funding schedule, or verified closed result.",
        },
    }


if __name__ == "__main__":
    report = build()
    content = (json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n").encode("utf-8")
    (ROOT / OUTPUT).write_bytes(content)
    print(OUTPUT, sha256(content).hexdigest())
    print("Verified 78 archive hashes, PNG and source, exact terminal clock, native open position and daily marked drawdown.")
