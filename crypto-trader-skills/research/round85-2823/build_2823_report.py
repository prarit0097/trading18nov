from csv import DictReader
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
REPORT = "fmz-native-round85-2823-publisher-capital-clock.json"
MONTHS = ("2022-12", *(f"2023-{m:02d}" for m in range(1, 12)))
BTC, ETH = "BTCUSDT", "ETHUSDT"
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
UTC = timezone.utc
UTC8 = timezone(timedelta(hours=8))
START = datetime(2023, 1, 1, tzinfo=UTC8).astimezone(UTC)
END = datetime(2023, 11, 2, tzinfo=UTC8).astimezone(UTC)
UTC_DAY = datetime(2023, 11, 1, tzinfo=UTC)
CAPITAL = D("50000")
CLOSEOUT = D("-3600.033486")
OPEN_PNL = D("1999.329136")
MARGIN = D("1391.1370064")
FEE = D("13.22532464")
ESTIMATED = D("-1913.5301886550005")
SOURCE_SHA = "61940c7b13cc82627c6f5da3063ad9c4233e6280ef0e688265b49d805ef2fee0"
IMAGE_SHA = "e8604221a1763c7c169c2f0fbb1e2573fbe7e8cefd1d74e14870b4a60fa6b77e"


@dataclass(frozen=True)
class Bar:
    timestamp: datetime
    open: D
    high: D
    low: D
    close: D
    volume: D

    def values(self):
        return [self.open, self.high, self.low, self.close, self.volume]


def archives():
    receipt = json.loads((ROOT / "downloads2823.json").read_bytes())
    summary = {}
    for symbol in (BTC, ETH):
        for interval, spacing in (("1d", DAY), ("1h", HOUR)):
            name = f"{symbol}-{interval}"
            barset = []
            for month in MONTHS:
                filename = f"{name}-{month}.zip"
                archive = PUBLIC / filename
                checksum = (PUBLIC / (filename + ".CHECKSUM")).read_text().split()[0]
                assert sha256(archive.read_bytes()).hexdigest() == checksum == receipt[filename]["sha256"]
                with ZipFile(archive) as zipped, TextIOWrapper(zipped.open(zipped.namelist()[0])) as handle:
                    for row in DictReader(handle):
                        stamp = datetime.fromtimestamp(int(row["open_time"]) // 1000, UTC)
                        values = [D(row[key]) for key in ("open", "high", "low", "close", "volume")]
                        barset.append(Bar(stamp, *values))
            assert all(b.timestamp - a.timestamp == spacing for a, b in zip(barset, barset[1:]))
            summary[name] = barset
    return receipt, summary


def aggregate(bars):
    return Bar(
        bars[0].timestamp,
        bars[0].open,
        max(bar.high for bar in bars),
        min(bar.low for bar in bars),
        bars[-1].close,
        sum(bar.volume for bar in bars),
    )


def timing_witness(daily):
    eligible = [b for b in daily if START <= b.timestamp and b.timestamp + DAY <= END]
    records = []
    for phase in range(4):
        chunks = [eligible[i:i + 4] for i in range(phase, len(eligible) - 3, 4)]
        witness = next(chunk for chunk in chunks if chunk[1].close != chunk[3].close)
        records.append({
            "phase": phase,
            "full_4d_groups": len(chunks),
            "second_or_third_decisions_earlier_than_source_value_publication": 2 * len(chunks),
            "witness": {
                "group_open_utc": witness[0].timestamp.isoformat(),
                "day2_decision_utc": (witness[1].timestamp + DAY).isoformat(),
                "latest_causal_1d_close_on_day2": witness[1].close,
                "projected_4d_close": witness[3].close,
                "projected_4d_close_observable_utc": (witness[3].timestamp + DAY).isoformat(),
                "lead_hours_at_day2_and_day3_close": [48, 24],
            },
        })
    assert all(record["full_4d_groups"] >= 75 for record in records)
    return records


def volume_and_clock(hourly, daily):
    exact = [b for b in hourly if UTC_DAY <= b.timestamp < END]
    assert len(exact) == 16 and exact[-1].timestamp + HOUR == END
    partial = aggregate(exact)
    assert partial.values() == list(map(D, ("34651.4", "35249", "34076", "34296.9", "262065.077")))
    assert partial.volume.quantize(D("1"), rounding=ROUND_DOWN) == D("262065.00")
    complete = next(b for b in daily if b.timestamp == UTC_DAY)
    assert complete.values() == list(map(D, ("34651.4", "35734", "34076", "35437.4", "469214.787")))
    assert aggregate([b for b in hourly if UTC_DAY <= b.timestamp < UTC_DAY + DAY]).values() == complete.values()
    published = list(map(D, ("34651.4", "35249", "34076", "34296.9")))
    candidates = []
    for shift in range(-24, 25):
        start = UTC_DAY + shift * HOUR
        options = [b for b in hourly if start <= b.timestamp < start + DAY]
        for length in range(1, 25):
            if aggregate(options[:length]).values()[:4] == published:
                candidates.append((start.isoformat(), length))
    assert candidates == [(UTC_DAY.isoformat(), 16)]
    return {
        "cutoff_utc": END.isoformat(),
        "cutoff_local": END.astimezone(UTC8).isoformat(),
        "native_last_asset_update_local": "2023-11-01T08:00:00",
        "matched_partial_open_utc": UTC_DAY.isoformat(),
        "one_hour_bars": len(exact),
        "matching_prefix_candidates_across_49_hourly_opens_and_24_lengths": candidates,
        "fields": ["open", "high", "low", "close", "volume_base_btc"],
        "archive_partial": partial.values(),
        "native_chart_display": [*published, D("262065.00")],
        "archive_full_day": complete.values(),
        "notes": "OHLC match exactly. Native displayed volume equals whole-BTC truncation of the archived partial-day base volume. This determines the terminal market prefix independently of the native position's valuation clock.",
    }


def build():
    receipt, bars = archives()
    image = (PUBLIC / "publisher-cover.png").read_bytes()
    source = (PUBLIC / "source2823.md").read_bytes()
    publisher = (PUBLIC / "publisher430974.html").read_text(encoding="utf-8")
    docs = (PUBLIC / "pine-doc-en.html").read_text(encoding="utf-8")
    assert sha256(image).hexdigest() == IMAGE_SHA
    assert struct.unpack(">II", image[16:24]) == (1748, 1898)
    assert sha256(source).hexdigest() == SOURCE_SHA
    assert all(token in source for token in (
        b"18285e488624cd6f8d5", b"initial_capital   = 10000", b"strategy.initial_capital = 50000",
        b"period: 1d", b"basePeriod: 1h", b"setHTF1a = input.int( 4", b"setHTF2a = input.int( 4",
        b"_src[_repaint ? 0 : barstate.isrealtime ? 1 : 0]",
        b"barmerge.lookahead_on)[_repaint ? 0 : barstate.isrealtime ? 0 : 1]",
        b"strategy.initial_capital + (useNetProfit ? strategy.netprofit : 0)",
    ))
    assert all(token in publisher for token in (
        "18285e488624cd6f8d5", "CITI Trends A with RSI Candles", "strategy.initial_capital = 50000",
        "2023-11-02 00:00:00", "Futures_Binance",
    ))
    assert all(token in docs for token in (
        "getting data from", "barmerge.lookahead_on", "from 1D to 365D for days",
    ))
    assert "-3600.033486" not in publisher and "1913.530188655" not in publisher

    gross_visible = CLOSEOUT + OPEN_PNL
    fee_deducted = gross_visible - FEE
    residual = ESTIMATED - fee_deducted
    assert residual == D("-299.6005140150005")
    assert (ESTIMATED / CAPITAL * 100).quantize(D("0.001"), rounding=ROUND_HALF_UP) == D("-3.827")

    conditional_qty = D("0.464")
    conditional_entry = MARGIN * 10 / conditional_qty
    conditional_mark = conditional_entry + OPEN_PNL / conditional_qty
    assert conditional_entry == D("29981.401") and conditional_mark == D("34290.300")
    october_entry = next(b for b in bars[f"{BTC}-1h"] if b.timestamp == datetime(2023, 10, 23, tzinfo=UTC))
    october_mark = next(b for b in bars[f"{BTC}-1h"] if b.timestamp == datetime(2023, 10, 31, 16, tzinfo=UTC))
    assert [october_entry.open, october_mark.open] == [D("29981.40"), D("34290.30")]

    return {
        "coverage": [[2823, "Pending · native capital and terminal chart verified",
            "Exact FMZ publisher run shows BTC 50,000 USDT initial assets and a cropped terminal candle independently matched to 16 Binance futures hours. The native display still carries an open position and has no order-level ledger or attributable residual. Default historical 4D wrapper has future-data exposure under documented merge semantics. Causal BTC/ETH win rate, net P&L and drawdown remain unscored."]],
        "results": [],
        "metrics": [],
        "provenance": {
            "pinned_source": {"url": receipt["source2823.md"]["url"], "sha256": SOURCE_SHA},
            "publisher_page": receipt["publisher430974.html"]["url"],
            "publisher_figure": {"url": receipt["publisher-cover.png"]["url"], "sha256": IMAGE_SHA, "size_px": [1748, 1898]},
            "docs": {n: receipt[n]["url"] for n in (
                "pine-doc-en.html", "pine-local-engine.html", "configuration.html", "results-doc.html",
            )},
            "packaged_native_trade_log": False,
            "provider_archives": {n: {"url": r["url"], "sha256": r["sha256"]} for n, r in receipt.items() if n.endswith(".zip")},
        },
        "native_snapshot": {
            "venue_market": "Futures_Binance BTC_USDT swap",
            "saved_start_local": "2023-01-01 00:00:00",
            "saved_end_local": "2023-11-02 00:00:00",
            "saved_signal_period": "1d",
            "saved_base_period": "1h",
            "initial_assets_usdt": CAPITAL,
            "display_current_free_usdt": D("44694.3"),
            "display_free_difference_usdt": D("-5305.6"),
            "display_closed_position_pnl_usdt": CLOSEOUT,
            "display_open_position_pnl_usdt": OPEN_PNL,
            "display_current_margin_usdt": MARGIN,
            "display_commission_usdt": FEE,
            "display_estimated_returns_usdt": ESTIMATED,
            "display_log_count": 39,
            "display_trade_count": 12,
            "display_earnings_total_return_pct": D("-3.827"),
            "display_earnings_max_drawdown_pct": D("10.304"),
            "display_earnings_annualized_return_pct": D("-4.580"),
            "display_earnings_sharpe": D("-0.051"),
            "display_earnings_volatility_pct": D("1.484"),
            "visible_components_before_commission_usdt": gross_visible,
            "visible_components_after_commission_usdt": fee_deducted,
            "unattributed_estimate_minus_visible_components_after_commission_usdt": residual,
            "limitations": "Screenshot amounts are publisher-native simulator readings. The trade counter has no per-trade win ledger, capital usage ends with exposure, and the displayed drawdown is its earnings-chart figure. No position liquidation or undocumented funding attribution is added.",
        },
        "terminal_clock": volume_and_clock(bars[f"{BTC}-1h"], bars[f"{BTC}-1d"]),
        "conditional_position_plausibility_only": {
            "visual_entry_marker_reading_btc": conditional_qty,
            "illustrative_margin_leverage": 10,
            "implied_entry_usdt": conditional_entry,
            "implied_valuation_price_usdt": conditional_mark,
            "nearby_hourly_trade_price_witnesses": [
                {"timestamp_utc": b.timestamp.isoformat(), "hour_open": b.open} for b in (october_entry, october_mark)
            ],
            "limits": "10x, ending quantity, fill timing and valuation clock are unconfirmed. Nearby printed prices illustrate the accounting hypothesis only. They do not identify native executions or funding.",
        },
        "authored_defaults": {
            "source_line_262_header_initial_capital": 10000,
            "source_line_593_assignment_initial_capital": 50000,
            "publisher_native_initial_assets_usdt": 50000,
            "header_only_commission_numeric": D("0.025"),
            "header_only_slippage_ticks": 1,
            "explicit_equity_quantity_pct": 30,
            "equity_base_includes_realized_net_profit_by_default": True,
            "direction_default": "Both",
            "partial_target_qty_pct": 5,
            "partial_target_price_move_pct": 1,
            "hard_stop_default_active": False,
            "source_note": "Snapshot proves simulator starting assets, leaving exact native script state, authored property overrides and order/fee policy unexported.",
        },
        "default_timing_diagnostic": {
            "mechanism": "Default non-repainting input with a daily chart and 4x multiplier gives 4D requests. On historical bars the inner expression offset is zero and lookahead_on projects by open; the outer one-day index still allows final 4D observations at the second and third daily close. The realtime branch offsets the HTF expression itself. Chart-level barstate.isconfirmed does not establish the 4D observation existed; the guard checks the chart bar.",
            "scope": "Observed price witnesses grouped under every UTC-date phase for the complete daily bars in the saved cutoff. These are bounds on availability under the documented merge semantics, not reconstructed historical FMZ signal or order output. The native HTF time anchor, warm-up and runtime barstate sequence are unavailable.",
            BTC: timing_witness(bars[f"{BTC}-1d"]),
            ETH: timing_witness(bars[f"{ETH}-1d"]),
        },
        "remaining_requirements": [
            "Author's native host settings or exact strategy hash, historical FMZ barstate and 4D merge trace, and executable complete order/close/partial-fill ledger.",
            "Actual funding, fees, applied leverage and terminal marked valuation trace for the displayed snapshot, together with a separately closed scored sample.",
            "A source-compatible causal implementation would need an authored confirmed-HTF version or exact proof that native historical requests avoid the documented future-data exposure. BTC screenshot supplies no ETH configuration or completed ETH run.",
        ],
    }


if __name__ == "__main__":
    report = build()
    output = json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n"
    (ROOT / REPORT).write_bytes(output.encode("utf-8"))
    print(REPORT, sha256(output.encode("utf-8")).hexdigest())
    print("Verified native source and screenshot, 48 Binance archive hashes, exact cutoff and all eight timing witnesses.")
