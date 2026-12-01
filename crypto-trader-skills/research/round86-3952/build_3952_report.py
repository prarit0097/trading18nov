from bisect import bisect_left
from csv import reader
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
from zipfile import ZipFile
import json

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
REPORT = "fmz-native-round86-3952-source-accepted-timing.json"
HOUR = 3_600_000
H4, DAY = HOUR * 4, HOUR * 24
START, END = 1691971200000, 1694563200000
CAPITAL = D("1000000")
FEE_RATE = D("0.0005")
SOURCE_SHA = "4d54a899e3638fd582f3fcec3126da7aa72ad1314d0b4915906e99c10dc20624"
AUTHOR_CASE = "fmz_author_accepted_timing"
UPSTREAM_CASE = "upstream_accepted_reverse"


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def dec(x):
    return D(str(x))


def plotted(output, name):
    result, = [p["values"] for p in output["plots"] if p.get("title") == "Observed " + name]
    return result


def wma(values, n):
    if len(values) < n or any(v is None for v in values[-n:]):
        return None
    return sum(i * x for i, x in enumerate(values[-n:], 1)) / (n * (n + 1) / 2)


def ema(prior, values, length):
    if prior is None:
        if len(values) < length:
            return None
        return sum(values[-length:]) / length
    alpha = 2 / (length + 1)
    return values[-1] * alpha + prior * (1 - alpha)


def donchian(chart, n):
    if len(chart) < n:
        return None
    return (max(b[2] for b in chart[-n:]) + min(b[3] for b in chart[-n:])) / 2


def indicator_rows(chart):
    prices, diffs, signals, macd_history = [], [], [], []
    faster = slower = m_signal = last_hull = None
    for i, row in enumerate(chart):
        _, _, _, _, close, _ = row
        prices.append(close)
        diff = None if len(prices) < 14 else 2 * wma(prices, 7) - wma(prices, 14)
        diffs.append(diff)
        hull = wma(diffs, 4)
        faster, slower = ema(faster, prices, 12), ema(slower, prices, 26)
        macd = None
        if slower is not None:
            macd = faster - slower
            macd_history.append(macd)
            m_signal = ema(m_signal, macd_history, 9)
        lead2 = donchian(chart[:i + 1], 52)
        lead1 = None if i < 25 else (donchian(chart[:i + 1], 9) + donchian(chart[:i + 1], 26)) / 2
        signals.append((hull, last_hull, lead1, lead2, macd, m_signal))
        last_hull = hull
    return signals


def confidence(daily, chart, i, policy):
    day = chart[i][0] // DAY * DAY
    index = next(j for j, item in enumerate(daily) if item[0] == day)
    if policy == "legacy":
        selected = index
    elif policy == "current_boundary" and chart[i][0] + H4 == day + DAY:
        selected = index
    else:
        selected = index - 1
    if selected < (3 if policy in ("legacy", "current_boundary") else 1):
        return None
    current, previous = daily[selected][4], daily[selected - 1][4]
    return (current - previous) / previous


def candidate_flags(indicators, bar, conf, side, entry_price):
    n1, n2, lead1, lead2, macd, signal = indicators
    open_, close = bar[1], bar[4]
    trend_long = n1 is not None and n2 is not None and n1 > n2 and close > n2 and conf is not None and conf > 0.001
    trend_short = n1 is not None and n2 is not None and n1 < n2 and close < n2 and conf is not None and conf < 0.001
    cloud = lead2 is not None and signal is not None
    long = side == 0 and trend_long and cloud and lead1 > lead2 and open_ < close and macd > signal
    short = side == 0 and trend_short and cloud and lead1 < lead2 and open_ > close and macd < signal
    pnl = D(side) * (dec(close) - entry_price)
    risk = pnl < -500 or pnl > 25000
    return bool(long), bool(short), bool(trend_short or risk), bool(trend_long or risk)


def close_enough(actual, expected):
    return actual is None if expected is None else actual is not None and isclose(actual, expected, rel_tol=0, abs_tol=1e-9)


def audit_timing(data):
    chart, daily, modes = (data[k] for k in ("chart", "daily", "outputs"))
    assert len(chart) == 180 and len(daily) == 32
    assert modes["fmz_raw"]["exceptions"][0].startswith("E_LEX_CHAR")
    assert len(modes["fmz_raw"]["exceptions"]) == 4
    a, v5 = modes[AUTHOR_CASE], modes["fmz_timing_v5_control"]
    assert a["strategy"] == v5["strategy"]
    assert [{k: v for k, v in p.items() if k != "id"} for p in a["plots"]] == [
        {k: v for k, v in p.items() if k != "id"} for p in v5["plots"]
    ]
    assert not v5["diagnostics"] and not a["strategy"]["diagnostics"]
    policies = {
        "fmz_legacy": "legacy",
        "fmz_closed_at_current_boundary": "current_boundary",
        AUTHOR_CASE: "prior_two_closes",
        "fmz_timing_v5_control": "prior_two_closes",
        UPSTREAM_CASE: "prior_two_closes",
    }
    for mode, policy in policies.items():
        expected = [confidence(daily, chart, i, policy) for i in range(len(chart))]
        assert all(close_enough(actual, target) for actual, target in zip(plotted(modes[mode], "confidence"), expected, strict=True)), mode
    indicators = indicator_rows(chart)
    for i, ((n1, n2, *_), lhs, rhs) in enumerate(zip(
        indicators, a["plots"][0]["values"], a["plots"][1]["values"], strict=True
    )):
        assert close_enough(lhs, n1) and close_enough(rhs, n2), i
    assert all(close_enough(value, ind[4]) for value, ind in zip(plotted(a, "MACD"), indicators, strict=True))
    assert all(close_enough(value, ind[5]) for value, ind in zip(plotted(a, "MACD signal"), indicators, strict=True))
    authored_conf = plotted(a, "confidence")
    decisions = [i for i, (x, y) in enumerate(zip(authored_conf, plotted(modes["fmz_closed_at_current_boundary"], "confidence"), strict=True)) if x != y]
    return chart, indicators, authored_conf, decisions


def settled_funding(market):
    rates = {}
    prices = {}
    for month in ("2023-08", "2023-09"):
        for prefix, accumulator in ((f"{market}-fundingRate", rates), (f"mark-{market}-1h", prices)):
            with ZipFile(PUBLIC / f"{prefix}-{month}.zip") as z:
                for row in reader(z.read(z.namelist()[0]).decode().splitlines()):
                    if not row[0].isdigit():
                        continue
                    timestamp = int(row[0])
                    if prefix.startswith("mark-"):
                        prices[timestamp] = D(row[1])
                    else:
                        schedule = timestamp // HOUR * HOUR
                        assert timestamp - schedule <= 1000 and schedule not in rates and row[1] == "8"
                        rates[schedule] = timestamp, D(row[2])
    out = [(stamp, rate, prices[schedule]) for schedule, (stamp, rate) in sorted(rates.items()) if START <= stamp < END]
    assert len(out) == 90
    return out


def tape_fill(events, order, side):
    left = dec(order["qty"])
    value = D(0)
    pieces = []
    for agg_id, timestamp, price_text, qty_text, maker in events:
        if maker != (side < 0):
            continue
        price, displayed = D(price_text), D(qty_text)
        taken = min(displayed, left)
        value += price * taken
        pieces.append({
            "aggregate_trade_id": agg_id, "time": timestamp, "price": price,
            "recorded_qty": displayed, "modeled_qty": taken,
        })
        left -= taken
        if left == 0:
            break
    assert left == 0 and pieces
    return {
        "chart_boundary_time": order["time"],
        "direction": "buy" if side > 0 else "sell",
        "native_open_price": dec(order["price"]),
        "qty": dec(order["qty"]),
        "modeled_vwap": value / dec(order["qty"]),
        "completion_latency_ms": pieces[-1]["time"] - order["time"],
        "first_actual_trade_price_in_slice": D(events[0][2]),
        "signed_qty_observed_in_20s": sum(D(x[3]) for x in events if x[4] == (side < 0)),
        "pieces": pieces,
    }


def signed_funding(order, exit_order, side, rates, horizon):
    entry = order["pieces"]
    close = [] if exit_order is None else exit_order["pieces"]
    debits = []
    for timestamp, rate, mark in rates:
        if timestamp > horizon or timestamp < entry[0]["time"]:
            continue
        position = sum(p["modeled_qty"] for p in entry if p["time"] < timestamp)
        position -= sum(p["modeled_qty"] for p in close if p["time"] < timestamp)
        if position:
            assert all(p["time"] != timestamp for p in [*entry, *close])
            debits.append({"timestamp": timestamp, "rate": rate, "proxy_mark_open": mark, "held_qty": position,
                "funding": -D(side) * position * rate * mark})
    return debits


def drawdown(values):
    highest, max_loss = CAPITAL, D(0)
    highest_at = 0
    out = {"usdt": D(0), "ratio": D(0)}
    for timestamp, amount in values:
        if amount > highest:
            highest, highest_at = amount, timestamp
        loss = highest - amount
        if loss > max_loss:
            max_loss = loss
            out = {"usdt": loss, "ratio": loss / highest, "peak": highest, "trough": amount,
                "peak_time": highest_at, "trough_time": timestamp}
    return out


def finite_close_dd(trades, metric):
    cumulative = CAPITAL
    points = []
    for row in trades:
        cumulative += row[metric]
        points.append((row["exit"]["pieces"][-1]["time"], cumulative))
    return drawdown(points)


def check_market(market, data, slices):
    chart, indicators, confidences, timing_changed = audit_timing(data)
    candidate = data["outputs"][AUTHOR_CASE]
    strategy = candidate["strategy"]
    assert dec(strategy["equity"][0]["equity"]) == CAPITAL
    orders = {r["barIndex"]: r for r in strategy["orders"]}
    assert len(orders) == len(strategy["orders"])
    rates = settled_funding(market)
    active, side, pending = None, 0, 0
    native_entry = D(0)
    executions, trades, marked = [], [], []
    fees_paid = D(0)
    for i, row in enumerate(chart):
        timestamp = row[0]
        if pending:
            order = orders[i]
            assert order["time"] == timestamp and order["price"] == row[1] and order["qty"] == 1
            target = 0 if side else pending
            code = "strategy.close" if side else ("strategy.long" if pending > 0 else "strategy.short")
            assert order["direction"] == code
            fill = tape_fill(slices[market, timestamp], order, pending)
            executions.append(fill)
            fees_paid += fill["modeled_vwap"] * FEE_RATE
            if target:
                active, side, native_entry = fill, target, dec(order["price"])
            else:
                gross = D(side) * (fill["modeled_vwap"] - active["modeled_vwap"])
                fees = (fill["modeled_vwap"] + active["modeled_vwap"]) * FEE_RATE
                funding = signed_funding(active, fill, side, rates, END - 1)
                sum_funding = sum((p["funding"] for p in funding), D(0))
                trades.append({"entry": active, "exit": fill, "side": side, "gross": gross,
                    "fee_paid": fees, "after_fees": gross - fees, "funding": sum_funding,
                    "net": gross - fees + sum_funding, "funding_events": funding})
                active, side, native_entry = None, 0, D(0)
        else:
            assert i not in orders

        mark = row[4]
        ref = candidate_flags(indicators[i], row, confidences[i], side, native_entry)
        observed = tuple(bool(plotted(candidate, name)[i]) for name in ("long", "short", "exit long", "exit short"))
        assert ref == observed, (market, i, ref, observed)
        live_entry = active["modeled_vwap"] if active else D(0)
        long, short, exit_long, exit_short = candidate_flags(indicators[i], row, confidences[i], side, live_entry)
        assert (long, short, exit_long, exit_short) == observed, (market, i, "signed price risk mismatch")
        pending = -side if (side > 0 and exit_long) or (side < 0 and exit_short) else 1 if long else -1 if short else 0
        assert D(side) == dec(plotted(candidate, "quantity")[i])
        horizon = timestamp + H4 - 1
        realized_excluding_fees = sum((r["gross"] + r["funding"] for r in trades), D(0))
        open_mark = D(side) * (dec(mark) - live_entry)
        held_funding = signed_funding(active, None, side, rates, horizon) if active else []
        held_fee_free_funding = sum((r["funding"] for r in held_funding), D(0))
        marked.append((horizon, CAPITAL + realized_excluding_fees + open_mark + held_fee_free_funding - fees_paid))

    assert len(executions) == len(orders)
    native_closed = strategy["trades"]
    assert len(trades) == len(native_closed)
    for modeled, native in zip(trades, native_closed, strict=True):
        assert modeled["entry"]["chart_boundary_time"] == native["entryTime"]
        assert modeled["exit"]["chart_boundary_time"] == native["exitTime"]
        assert modeled["side"] == native["qty"]
        raw_gross = modeled["side"] * (dec(native["exitPrice"]) - dec(native["entryPrice"]))
        assert isclose(float(raw_gross), native["profit"], abs_tol=1e-8)
    assert side == -1 and active and pending == 0
    benchmark = {}
    for modename in ("fmz_legacy", "fmz_closed_at_current_boundary", AUTHOR_CASE, UPSTREAM_CASE):
        model = data["outputs"][modename]["strategy"]
        closed = model["trades"]
        for order in model["orders"]:
            assert order["time"] == chart[order["barIndex"]][0] and order["price"] == chart[order["barIndex"]][1]
        gross = sum((dec(t["qty"]) * (dec(t["exitPrice"]) - dec(t["entryPrice"])) for t in closed), D(0))
        benchmark[modename] = {"closed": len(closed), "gross_open_price_baseline": gross,
            "orders": len(model["orders"]), "ending_position": model["position"][-1]["size"]}
    return {
        "trades": trades, "executions": executions, "end_position": active, "end_side": side,
        "end_funding": signed_funding(active, None, side, rates, END - 1),
        "end_marked_equity_usdt": marked[-1][1], "marked_dd": drawdown(marked),
        "candidate_vs_current_boundary_different_confidence_bins": timing_changed,
        "native_open_price_comparators": benchmark,
    }


def result_row(source, market, checked):
    trades = checked["trades"]
    def summ(key):
        return float(sum(t[key] for t in trades))
    def wins(key):
        return sum(t[key] > 0 for t in trades)
    dd = {k: finite_close_dd(trades, k) for k in ("gross", "after_fees", "net")}
    return {
        "id": 3952, "source": source, "source_sha256": SOURCE_SHA,
        "group": "FMZ Pine · Upstream-accepted daily timing compatibility",
        "period": "FMZ saved dates in UTC · 2023-08-14 to 2023-09-13",
        "market": market, "interval": "4h", "archive_interval": "15m and signed aggregate trades",
        "currency": "USDT", "quote_currency": "USDT",
        "market_data": "Official Binance USD-M 15m/1h/1d and dated signed print archive",
        "exit": "FMZ flat-exit conditions, next observed same-side aggressive prints after 4h boundary",
        "trades": len(trades), "unsettled": 1, "gross": summ("gross"), "after_fees": summ("after_fees"), "net": summ("net"),
        "fees": summ("fee_paid"), "funding": summ("funding"), "execution": 0.0,
        "gross_wins": wins("gross"), "fee_wins": wins("after_fees"), "net_wins": wins("net"),
        "gross_dd": float(dd["gross"]["usdt"]), "fee_dd": float(dd["after_fees"]["usdt"]),
        "net_dd": float(dd["net"]["usdt"]), "net_dd_pct": float(dd["net"]["ratio"]),
        "closed_trade_drawdown": dd,
    }


def build():
    native, tape, public = map(read_json, ("native3952.json", "tape3952.json", "download3952.json"))
    proof = {}
    for entry in tape["files"]:
        path = ROOT / "tape" / entry["url"].split("/")[-1]
        assert digest(path) == entry["zip_sha256"]
        proof.update({(entry["market"], int(t)): r for t, r in entry["slices"].items()})
    assert len(proof) == 8
    samples, results = {}, []
    source = public["source3952.md"]["url"].replace("raw.githubusercontent.com/fmzquant/strategies/", "github.com/fmzquant/strategies/blob/")
    for market, data in native["markets"].items():
        detail = check_market(market, data, proof)
        samples[market] = detail
        results.append(result_row(source, market, detail))
    assert [r["trades"] for r in results] == [2, 1]
    return {
        "coverage": [[3952, "Tested · upstream-accepted daily timing compatibility",
            "The identifiable upstream script poster accepted the prior-two-confirmed-day input fix in public. The scored scope applies only this timing policy and parser compatibility to the FMZ version, preserving its flat exits. Its two BTC and one ETH modeled closed positions have causal signed-print fill evidence and include stated commission/funding assumptions. The literal FMZ v2 host run and upstream reversal strategy remain distinct."]],
        "results": results,
        "metrics": [],
        "source_and_author_acceptance": {
            **native["source_provenance"],
            "fmz_page": public["publisher426842.html"]["url"],
            "fmz_pinned_sha256": SOURCE_SHA,
            "upstream_thread": "https://stackoverflow.com/questions/68884014/how-do-i-ensure-no-signal-repaint-in-this-pinescript-code",
            "accepted_answer": "https://stackoverflow.com/a/68884338",
            "confirmation_timing_docs": "https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/#lookahead",
            "provenance_detail": "The questioner's original v2 and accepted v4 share reversal handlers. The FMZ catalogue port instead exits flat. The accepted timing policy compares yesterday's confirmed close and the preceding confirmed close for all six 4h bars of the UTC date. The scored study retains FMZ flat exits.",
        },
        "replay_settings": {
            "window_start_utc": "2023-08-14T00:00:00Z", "window_end_exclusive_utc": "2023-09-13T00:00:00Z",
            "chart_bars_per_market": 180, "daily_warmup_bars": 2,
            "daily_warmup_explanation": "The two archived daily closes supply the published confirmed ratio at the first chart candle. The four-hour indicators warm up only on the declared chart window.",
            "broker_start_capital_usdt": CAPITAL, "fixed_base_asset_qty": 1, "contract_multiplier": 1,
            "broker_inputs": "Pine Compat runtime's default capital and fixed quantity verified by the isolated v4 entry/close fixture, with linear USDT contract mapping. This is a modeled preserved-source comparison on published dates.",
            "fee_per_side_fraction": FEE_RATE,
            "fee_source": "https://www.binance.com/en-PH/support/faq/detail/360033544231",
            "fee_scope": "Published regular-user 0.05% example applied uniformly to both directions. No historic FMZ or account commission export is supplied.",
            "execution": "At the eligible chart boundary, allocate the first 1 base unit of same-side aggressive recorded trade prints within 20 seconds. Split modeled quantities never exceed public print sizes. Commissions use filled notional. Price movement between boundary and tape is already embedded in gross execution P&L.",
            "funding": "Timestamped Binance 8h rates on held executed quantity using official archive mark-open at the settlement hour as a proxy. Carry on the ending open lot is reflected in marked equity and kept out of closed-trade metrics.",
            "drawdown": "Workbook fields use peak-to-trough settled cash after each closed trade, with separate gross, after fee and signed-funding-net bases. Detailed report also marks each 4h candle close after all accrued position fees and funding.",
            "venue_limitations": "Counterfactual allocation of historical traded liquidity. Archived aggressor trades do not establish queue access for an additional live order, and neither positions nor open-order fills were sent to an exchange. ETH is an explicitly same-venue cross-asset study.",
        },
        "public_evidence": {
            "engine_binary_sha256": native["engine_sha256"], "engine_wheel": public["pine_compat_runtime-0.3.3-cp310-abi3-win_amd64.whl"],
            "offline_run": "Windows AppContainer, separate smoke verified private project file and outbound network denial.",
            "market_and_source_receipts": {n: p for n, p in public.items() if n.endswith(".zip") or n == "source3952.md"},
            "native_receipt_sha256": digest(ROOT / "native3952.json"),
            "signed_slice_receipt_sha256": digest(ROOT / "tape3952.json"),
            "signed_archive_receipts": [{k: v for k, v in f.items() if k != "slices"} for f in tape["files"]],
            "runtime_source_variants": {m: d["source_case_sha256"] for m, d in native["markets"].items()},
        },
        "sample_evidence": samples,
    }


if __name__ == "__main__":
    result = build()
    payload = (json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n").encode("utf-8")
    (ROOT / REPORT).write_bytes(payload)
    print(REPORT, sha256(payload).hexdigest())
    for row in result["results"]:
        print(row["market"], {k: row[k] for k in (
            "trades", "gross", "after_fees", "funding", "net", "gross_wins", "fee_wins", "net_wins", "net_dd", "net_dd_pct",
        )})
