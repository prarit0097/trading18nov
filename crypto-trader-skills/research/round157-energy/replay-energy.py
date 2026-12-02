"""Score three disclosed causal alternate-feed replays on official BTCUSDT archives."""

import csv
import hashlib
import io
import json
import sys
from bisect import bisect_right
from datetime import UTC, datetime, timedelta
from decimal import Decimal, getcontext
from pathlib import Path
from zipfile import ZipFile

getcontext().prec = 45
D = Decimal
CAPITAL = D("50000")
FEE = D("0.00059")
SLIP = D("0.0003")
MINUTE = 60_000
HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[1])
SOURCE_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE
OUTPUT = Path(sys.argv[3]) if len(sys.argv) > 3 else HERE / "round157-energy-replay.json"
PROVIDER = "https://data.binance.vision/data/futures/um/monthly"


def iso(clock):
    return datetime.fromtimestamp(clock / 1000, UTC).isoformat(timespec="milliseconds")


def ms(stamp):
    return int(datetime.fromisoformat(stamp).timestamp() * 1000)


def load(filename):
    return json.loads((SOURCE_DIR / filename).read_bytes())


def archive(cache, file, url, receipts):
    checksum_file = cache / f"{file}.CHECKSUM"
    raw = (cache / file).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == checksum_file.read_text(encoding="ascii").split()[0], file
    with ZipFile(io.BytesIO(raw)) as pack:
        members = pack.namelist()
        assert len(members) == 1 and pack.testzip() is None
        with pack.open(members[0]) as handle:
            rows = list(csv.reader(io.TextIOWrapper(handle, encoding="ascii")))
    if not rows[0][0].isdigit():
        rows = rows[1:]
    receipts[file] = {"url": url, "checksum_url": url + ".CHECKSUM", "sha256": digest,
                      "rows": len(rows), "bytes": len(raw), "csv_member": members[0]}
    return rows


def load_market(cache, months, trade_interval, start, end):
    receipts, trades, marks, funding = {}, {}, {}, {}
    bar_intervals = [(trade_interval, "", "klines", trades), ("1m", "mark-", "markPriceKlines", marks)]
    for month in months:
        for interval, prefix, kind, destination in bar_intervals:
            stem = f"BTCUSDT-{interval}-{month}.zip"
            route = f"{PROVIDER}/{kind}/BTCUSDT/{interval}/{stem}"
            step = int(interval[:-1]) * MINUTE
            for row in archive(cache, prefix + stem, route, receipts):
                opened, closed = int(row[0]), int(row[6])
                op, hi, lo, cl = map(D, row[1:5])
                assert opened not in destination and closed == opened + step - 1
                assert 0 < lo <= min(op, cl) <= max(op, cl) <= hi
                destination[opened] = (op, cl)
        name = f"BTCUSDT-fundingRate-{month}.zip"
        route = f"{PROVIDER}/fundingRate/BTCUSDT/{name}"
        for clock_text, hours, rate in archive(cache, name, route, receipts):
            clock = int(clock_text)
            if start <= clock < end:
                assert hours == "8" and clock not in funding
                funding[clock] = D(rate)
    assert list(trades) == list(range(start, end, int(trade_interval[:-1]) * MINUTE))
    assert list(marks) == list(range(start, end, MINUTE))
    rates_by_day = {}
    for when in funding:
        day = when // (24 * 60 * MINUTE)
        rates_by_day[day] = rates_by_day.get(day, 0) + 1
    assert list(rates_by_day) == list(range(start // (24 * 60 * MINUTE), end // (24 * 60 * MINUTE)))
    assert set(rates_by_day.values()) == {3}, rates_by_day
    return trades, marks, funding, receipts


def max_drawdown(equity):
    peak = absolute = percent = D(0)
    for value in equity:
        peak = max(peak, value)
        absolute = max(absolute, peak - value)
        percent = max(percent, (peak - value) / peak)
    return {"abs": absolute, "pct": percent}


def score(market, window, intents, fee, slip, lag):
    trades, marks, funding, _ = market
    begin, end = map(ms, window)
    orders = {}
    for signal in intents:
        at = ms(signal["signal_at"])
        assert begin < at < end and max(map(ms, signal["available_at"].values())) <= at
        when = at + lag
        if when < end:
            assert when not in orders and when in trades and when in marks
            orders[when] = signal
    charges = {at: rate for at, rate in funding.items() if begin <= at < end}
    mark_prices = {at + MINUTE - 1: marks[at][1] for at in range(begin, end, MINUTE)}
    balance = {k: CAPITAL for k in ("gross", "fee", "net")}
    curves = {k: [CAPITAL] for k in balance}
    closed, executions, settlements = [], [], []
    position = None

    def record_mark(mark):
        for variant, current in balance.items():
            unrealized = D(0)
            if position:
                basis = position["effective"] if variant == "net" else position["open"]
                unrealized = position["sign"] * (mark - basis)
            curves[variant].append(current + unrealized)

    for at in sorted(orders.keys() | charges.keys() | mark_prices.keys()):
        if at in charges and position:
            observed_close = at // MINUTE * MINUTE - 1
            assert observed_close < at
            valuation = marks[observed_close + 1 - MINUTE][1]
            cash = -position["sign"] * valuation * charges[at]
            position["funding"] += cash
            balance["net"] += cash
            settlements.append({"at": iso(at), "mark_at": iso(observed_close), "mark": valuation,
                                "rate": charges[at], "pnl": cash, "entry": position["at"]})
            record_mark(valuation)
        if at in orders:
            signal = orders[at]
            side = signal["side"]
            direction = D(1) if side == "long" else D(-1)
            raw = trades[at][0]
            effective = raw * (1 + direction * slip)
            fee_per_btc = effective * fee
            record_mark(marks[at][0])
            if position:
                assert direction == -position["sign"]
                gross = position["sign"] * (raw - position["open"])
                slipped = position["sign"] * (effective - position["effective"])
                combined_fees = position["fee"] + fee_per_btc
                after_fees = gross - combined_fees
                funding_pnl = position["funding"]
                net = slipped - combined_fees + funding_pnl
                assert net == after_fees - (gross - slipped) + funding_pnl
                closed.append({
                    "entry": position["at"], "exit": iso(at), "side": position["side"],
                    "entry_raw": position["open"], "exit_raw": raw,
                    "entry_effective": position["effective"], "exit_effective": effective,
                    "entry_fee": position["fee"], "exit_fee": fee_per_btc,
                    "gross": gross, "fees": combined_fees, "after_fees": after_fees,
                    "execution": gross - slipped, "funding": funding_pnl, "net": net,
                })
                balance["gross"] += gross
                balance["fee"] += gross - fee_per_btc
                balance["net"] += slipped - fee_per_btc
            position = {"at": iso(at), "side": side, "sign": direction, "open": raw,
                        "effective": effective, "fee": fee_per_btc, "funding": D(0)}
            balance["fee"] -= fee_per_btc
            balance["net"] -= fee_per_btc
            executions.append({"available_at": signal["available_at"], "known_at": signal["signal_at"],
                               "at": iso(at), "side": side, "raw": raw, "effective": effective,
                               "transacted_btc": 1 if len(executions) == 0 else 2})
            record_mark(marks[at][0])
        if at in mark_prices:
            record_mark(mark_prices[at])

    totals = {k: sum((trade[k] for trade in closed), D(0))
              for k in ("gross", "fees", "after_fees", "execution", "funding", "net")}
    terminal = None
    if position:
        mark = marks[end - MINUTE][1]
        open_net = (position["sign"] * (mark - position["effective"])
                    - position["fee"] + position["funding"])
        assert CAPITAL + totals["net"] + open_net == curves["net"][-1]
        terminal = {"at": position["at"], "side": position["side"], "raw": position["open"],
                    "effective": position["effective"], "fee": position["fee"],
                    "funding": position["funding"], "mark": mark, "net_mark_pnl": open_net}
    return {"window": window, "fee_per_side": fee, "slippage_per_side": slip, "delay_ms": lag,
            "orders": executions, "closed": closed, "funding_events": settlements,
            "totals": totals, "terminal_open": terminal,
            "funding_fill_exact_collisions": len(charges.keys() & orders.keys()),
            "drawdown": {k: max_drawdown(v) for k, v in curves.items()},
            "equity_observations": len(curves["net"]),
            "min_sampled_net_equity": min(curves["net"])}


def oil_signals(info, label):
    case = info["cases"][label]
    intents = [{"signal_at": r["known_utc"], "side": r["intent"],
                "available_at": {k: r[k]["complete_utc"] for k in ("daily", "4h")}}
               for r in case["causal_intents"]]
    return info["windows"][label], intents


def gas_signals(case):
    window = [case["chart_start_utc"], case["chart_end_exclusive_utc"]]
    intents = [{"signal_at": r["submitted_at_chart_close_utc"], "side": r["side"].lower(),
                "available_at": r["reference_available_at"]} for r in case["entries_and_reversals"]]
    return window, intents


def gas_opening_difference(ref, window):
    start, end = map(ms, window)
    comparison = 0
    complete = {k: sorted((ms(t), side) for t, side in v.items()) for k, v in ref.items()}
    opens = {k: [t - (24 if k == "D1" else 4) * 60 * MINUTE for t, _ in v]
             for k, v in complete.items()}
    closes = {k: [t for t, _ in v] for k, v in complete.items()}
    for at in range(start + 60 * MINUTE, end, 60 * MINUTE):
        ready = tuple(complete[k][bisect_right(closes[k], at) - 1][1] for k in complete)
        premature = tuple(complete[k][bisect_right(opens[k], at - 60 * MINUTE) - 1][1] for k in complete)
        comparison += (sum(ready) != sum(premature))
    return comparison


oil = load("round157-oil-market-scopes.json")
gas_proof = load("exness-4021-signal-proof.json")
gas_ref = load("exness-4021-reference-bars.json")
assert hashlib.sha256((SOURCE_DIR / "exness-4021-reference-bars.json").read_bytes()).hexdigest() == gas_proof["reference_bars_sha256"]
sources_by_period = {}
for key, cache, months, interval, start, end in [
    ("aug_sept", "round93/oil1013", ["2023-08", "2023-09"], "15m", "2023-08-01", "2023-10-01"),
    ("nov", "round92/dual2248", ["2023-11"], "1m", "2023-11-01", "2023-12-01"),
]:
    sources_by_period[key] = load_market(DATA / cache, months, interval,
                                        ms(start + "T00:00:00Z"), ms(end + "T00:00:00Z"))

cases = {}
for strategy, series in oil["strategies"].items():
    cases[strategy] = {
        "primary": oil_signals(series, "primary_complete_months"),
        "publisher_windows": {k: oil_signals(series, k) for k in series["cases"] if k.startswith("publisher")},
        "legacy_opening_state_differences_unscored": series["cases"]["primary_complete_months"]["legacy_opening_state_differences_unscored"],
    }
cases["4021"] = {
    "primary": gas_signals(gas_proof["cases"]["full_august_september"]),
    "publisher_windows": {k: gas_signals(c) for k, c in gas_proof["cases"].items() if k.startswith("authored")},
    "legacy_opening_state_differences_unscored": gas_opening_difference(
        gas_proof["reference_triggers"], gas_signals(gas_proof["cases"]["full_august_september"])[0]),
}

coverage, rows, evidence = [], [], {}
for strategy, model in sorted(cases.items(), key=lambda kv: int(kv[0])):
    window, intents = model["primary"]
    period_key = "nov" if strategy == "2248" else "aug_sept"
    step = (3 if strategy == "2248" else 60) * MINUTE
    market = sources_by_period[period_key]
    base = score(market, window, intents, FEE, SLIP, 0)
    low_fee = score(market, window, intents, D("0.0001"), D(0), 0)
    lagged = score(market, window, intents, FEE, SLIP, step)
    closed, totals, dd = base["closed"], base["totals"], base["drawdown"]
    assert len(closed) == len(low_fee["closed"]) == len(lagged["closed"]) == len(intents) - 1
    assert closed and base["terminal_open"]
    expected_count = {"1013": 4, "2248": 3, "4021": 7}[strategy]
    assert len(closed) == expected_count
    alt = "XNGUSDm" if strategy == "4021" else "USOILm"
    period = f"{window[0][:10]} to {window[1][:10]} UTC (end exclusive)"
    publisher = {k: score(market, *v, FEE, SLIP, 0) for k, v in model["publisher_windows"].items()}
    evidence[strategy] = {
        "base": base, "one_bp_fee_no_slippage": low_fee, "one_chart_bar_delay": lagged,
        "publisher_windows_diagnostic": publisher,
        "actual_dated_data": period_key,
        "legacy_opening_state_differences_unscored": model["legacy_opening_state_differences_unscored"],
    }
    coverage.append([int(strategy), "Tested · alternate Exness causal Pine v2 replay",
                     f"Published gate calculations and directions replayed on Exness {alt} UTC bid + Binance BTCUSDT. "
                     f"Confirmed D1/H4, {expected_count} closed reversals and one terminal open. "
                     "Original FMZ feed and unshifted historical merge remain unresolved. "
                     "Reported result uses modeled execution and costs."])
    rows.append({
        "id": int(strategy), "group": "FMZ Pine v2 / Exness causal simulation",
        "market": f"Binance BTCUSDT perpetual + Exness {alt}",
        "period": period, "exit": "Opposite signal reversal; terminal open marked",
        "interval": f"{'3m' if strategy == '2248' else '1h'} BTC / confirmed D1 and H4",
        "archive_interval": f"Binance {'1m' if period_key == 'nov' else '15m'} trade + 1m mark, Exness tick",
        "order_family": "Market reversal", "pine_source_version": 2, "currency": "USDT",
        "trades": len(closed), "unsettled": 1,
        "gross_wins": sum(r["gross"] > 0 for r in closed),
        "fee_wins": sum(r["after_fees"] > 0 for r in closed),
        "net_wins": sum(r["net"] > 0 for r in closed),
        **{k: float(v) for k, v in totals.items()},
        **{f"{k}_dd": float(v["abs"]) for k, v in dd.items()},
        "net_dd_pct": float(dd["net"]["pct"]),
        "realized_gross": float(totals["gross"]), "realized_after_fees": float(totals["after_fees"]),
        "realized_net": float(totals["net"]),
        "repairs": "Exness UTC bid + confirmed merge; 1 BTC; 5.9bps fee + 3bps slip/side; funding proxy",
    })
    print(strategy, len(closed), "wins", rows[-1]["net_wins"], "net", totals["net"],
          "drawdown", dd["net"]["pct"], "terminal", base["terminal_open"]["side"])

report = {
    "round": 157, "coverage": coverage, "results": rows,
    "scope": {
        "execution": "Flat start in each fixed full-calendar window. At BTC chart close, take the latest completed nominal UTC Exness D1 and H4 bid bars. Mixed directions keep the position. Zero-latency market fills use the next chart open. One chart-bar-late sensitivity included. Opposite signals close and open one BTC, same-direction orders do not stack. Terminal open trade stays outside closed trade returns.",
        "reference_buckets": "Exness Standard archive ticks are sampled in occupied UTC buckets. Sunday stubs can form separate UTC D1 candles. Empty reference buckets carry the previous completed state. This construction can diverge from another provider's sessions, warmup and native candle settings.",
        "capital_and_costs": "50,000 USDT and 1 BTC are common model inputs. #1013 source does not set qty. #2248 and #4021 pass qty=1 with both directions enabled by default. Fee is 5.9 bps on effective trade price and 3 bps adverse price slippage per side. Fee sensitivity is 1 bp per side with no slippage.",
        "funding": "Apply original Binance rate timestamp using the prior fully closed 1m mark as settlement price proxy. If funding and reversal share a clock, accrue it to the old position first.",
        "valuation": "Drawdown uses simulated equity sampled at each mark minute close, before and after modeled fills using the corresponding mark open, and at funding using the prior complete mark. Capital is 50,000 USDT in all curves. Gross, fee-only and net drawdowns use their own curves. Post-fee P&L deducts the modeled dollar fee from raw gross. Net adds execution drag and funding.",
        "limitations": "Published formulas and default directions are preserved. The original FMZ provider, runtime behavior, warmup and fills are unresolved. Pine v2 opening-time merge is compared for state changes only because it can use unclosed bar data. Results are hypothetical market executions on published candles, not live outcomes or strategy qualification.",
    },
    "sources": {
        "FMZ Pine merge": "https://www.fmz.com/doc/9293",
        "TradingView history merge": "https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/",
        "TradingView next bar": "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
        "Binance archive": "https://github.com/binance/binance-public-data",
        "Exness tick archive": "https://www.exness.com/tick-history/",
        "FMZ original strategies": {k: item["source_url"] for k, item in oil["strategies"].items()} | {"4021": "https://www.fmz.com/strategy/426558"},
        "FMZ pinned strategy digests": {k: item["source_sha256"] for k, item in oil["strategies"].items()} | {"4021": gas_proof["pine_file_sha256"]},
    },
    "market_receipts": {k: v[3] for k, v in sources_by_period.items()},
    "signal_input_digests": {k: hashlib.sha256((SOURCE_DIR / k).read_bytes()).hexdigest()
                             for k in ("round157-oil-market-scopes.json", "exness-4021-reference-bars.json",
                                       "exness-4021-signal-proof.json")},
    "evidence": evidence,
}
OUTPUT.write_text(json.dumps(report, default=str, indent=2) + "\n", encoding="utf8")
