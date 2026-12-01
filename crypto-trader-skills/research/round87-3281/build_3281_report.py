from csv import reader
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import json
import re

from PIL import Image

from model_3281 import (
    CAPITAL, DAY, END, FEE, FIRST_DAY, HOUR, LAST_DAY, MINUTE, NEXT_TICK, START,
    WIDTHS, bar_data, iso, plan_market, produce, signal_flags, timestamp,
)

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
SOURCE_SHA = "5ec70c00357054108c92693d4f3aa621865fb16212efb337b8af3420faa15670"
PUBLISHER_SHA = "f45ee4ff0e33689462c58ff3fa18e0fd25bfcc39ed236367e49faef6e1615ee4"
UPSTREAM_SHA = "6c3b9e71829581e3d5355f2448d440ec7e12259c25b3a41ec5d5c8e0a8ebd08f"
NATIVE_CLOSED = D("-489.8")
NATIVE_OPEN = D("7582.9")
NATIVE_FEE = D("79.89631")
NATIVE_RET = D("6917.787655884997")
NATIVE_MARGIN = D("4432.63")
OUTPUT = "fmz-native-round87-3281-developing-clock-signed-replay.json"
TICK_METHOD = "https://www.fmz.com/bbs-topic/9127"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(name):
    return json.loads((ROOT / name).read_bytes())


def source_provenance():
    source = (PUBLIC / "source3281.md").read_bytes()
    assert sha256(source).hexdigest() == SOURCE_SHA
    text = (PUBLIC / "tradingview-richg.html").read_text(encoding="utf-8")
    script_meta = re.search(r'"script":\{"id":(\d+),"content":', text)
    assert script_meta and script_meta[1] == "3162"
    upstream = json.JSONDecoder().raw_decode(text[script_meta.end():])[0].replace("\r\n", "\n")
    assert sha256(upstream.encode()).hexdigest() == UPSTREAM_SHA
    assert "RichGTastyTrader" in text and '"qNWtyF7T"' in text
    body, = re.findall(r"(?ms)^//@version=2\n(.*?)^\x60{3}", source.decode())
    normalized = "//@version=2\n" + body.replace("request.security(syminfo.tickerid,", "security(tickerid,")
    assert body.count("request.security(syminfo.tickerid,") == 8
    normalized = normalized.replace('transaction_size = input(1,', 'transaction_size = input(100,')
    clean = lambda script: [line.strip() for line in script.splitlines() if line.strip()]
    assert clean(upstream) == clean(normalized)
    assert "lengthKC=input(20," in body and "multKC = input(1.5," in body
    assert all(fragment in body for fragment in (
        'strategy.entry("MTF_Long", strategy.long, qty=transaction_size)',
        'strategy.entry("MTF_Short", strategy.short, qty=transaction_size)',
        'strategy.close("MTF_Long", when=close < kc_upper)',
        'strategy.close("MTF_Short", when=close > kc_lower)',
        'ma = sma(close, lengthKC)', 'rangema = sma(range, lengthKC)', 'range = tr',
    ))
    return {"original_author": "RichGTastyTrader", "tradingview_script_id": "qNWtyF7T",
        "upstream_script_decoded_sha256": UPSTREAM_SHA, "pinned_fmz_source_sha256": SOURCE_SHA,
        "source_differences": "Eight fetch-call namespace replacements and transaction_size default 100→1, with whitespace and FMZ metadata omitted from comparison.",
        "original_publication": "https://www.tradingview.com/script/qNWtyF7T-RichG-Easy-MTF-Strategy-v1-1/",
        "original_predecessor": "https://www.tradingview.com/script/zeMUHHOD-RichG-Easy-MTF-Strategy/",
        "legacy_merge_reference": "https://www.tradingview.com/pine-script-docs/v3/appendix/pine-version-3-migration-guide/"}


def png_strip():
    png = (PUBLIC / "chart-3281.png").read_bytes()
    assert sha256(png).hexdigest() == PUBLISHER_SHA
    with Image.open(BytesIO(png)) as im:
        image = im.convert("RGB")
    assert image.size == (1750, 1891)
    return image


def color_counts(daily):
    image = png_strip()
    first_plot = timestamp("2023-06-03") // DAY
    rgb = {(76, 175, 80): 1, (255, 82, 82): 0}
    lines = dict(zip(WIDTHS, (847, 833, 817, 802), strict=True))

    def sample(index, width):
        x = 52 + 6 * (index - first_plot)
        return rgb.get(image.getpixel((x, lines[width])))

    daily_seen = [sample(i, 1) for i in range(first_plot, LAST_DAY + 1)]
    assert len(daily_seen) == 259
    assert all(val == (daily[i][0] < daily[i][3]) for i, val in enumerate(daily_seen, first_plot))
    matching_alignments = []
    for i in range(min(daily), max(daily) - len(daily_seen) + 2):
        if all(val == (daily[i + j][0] < daily[i + j][3]) for j, val in enumerate(daily_seen)):
            matching_alignments.append(i)
    assert matching_alignments == [first_plot]

    scores = {}
    for width_index, width in enumerate(WIDTHS):
        warm, live = range(first_plot, FIRST_DAY), range(FIRST_DAY, LAST_DAY + 1)

        def measure(days, mode, phase):
            checks = [sample(i, width) == signal_flags(daily, i, mode, phase)[width_index]
                      for i in days if sample(i, width) is not None]
            return sum(checks), len(checks)

        match, total = measure(live, "developing", 0)
        assert (match, total) == (30, 30)
        assert all(sample(i, width) is None or sample(i, width) == signal_flags(daily, i, "projected")[width_index] for i in warm)
        alternatives = {}
        for mode in ("projected", "confirmed", "prior_confirmed", "developing"):
            attempts = [measure(live, mode, p) for p in range(width)]
            best = max(a[0] for a in attempts)
            alternatives[mode] = {
                "matches_at_phase_zero": attempts[0][0], "active_days": attempts[0][1],
                "best_matches_any_phase": best, "phases_at_best": [p for p, a in enumerate(attempts) if a[0] == best],
            }
        scores[str(width)] = {"panel_row_y": lines[width], "warmup_projection_match": measure(warm, "projected", 0),
            "active_scan_phase_comparison": alternatives}
    return {
        "source_overlay": "Native screenshot lower green/red timeframe plots",
        "active_decision_days": 30, "raster_matched_daily_colors": len(daily_seen),
        "first_date_utc": iso(first_plot * DAY), "last_date_utc": iso(LAST_DAY * DAY),
        "simulation_first_daily_date_utc": iso(FIRST_DAY * DAY),
        "first_sample_pixel_x": 52, "pixel_step_per_day": 6, "coverage": scores,
        "mechanism": "Visible active D/10D/15D/30D signs use the period's first observed open and current daily close with epoch-aligned buckets. Pre-start pixels follow legacy projected grouping. FMZ's warmup and active segments are visibly distinct.",
    }


def market_cutoff():
    start = END // DAY * DAY
    ref = tuple(map(D, ("52148.7", "52192.8", "50647.5", "51013.4", "152074.594")))

    def tested_chunk(period, step):
        data = bar_data(f"BTCUSDT-{period}-*.zip", step)
        selected = [data[i] for i in range(start // step, END // step)]
        aggregate = (selected[0][0], max(x[1] for x in selected), min(x[2] for x in selected),
                     selected[-1][3], sum(x[4] for x in selected))
        assert aggregate == ref
        return len(selected)

    assert tested_chunk("15m", HOUR // 4) == 64 and tested_chunk("1h", HOUR) == 16
    daily = bar_data("BTCUSDT-1d-*.zip", DAY)
    assert daily[start // DAY][3] == D("51679.4")
    return {"saved_end_utc_exclusive": iso(END), "partial_day_open_utc": iso(start),
        "archive_open_high_low_close_volume": ref, "screenshot_volume": D("152074.50"),
        "archive_minus_screenshot_base_btc_volume": D("0.094"), "independent_1h_15m_matches": [16, 64],
        "complete_daily_bar": daily[start // DAY]}


def funding_schedule(market):
    rates = {}
    marks = bar_data(f"mark-{market}-1h-*.zip", HOUR)
    for path in sorted(PUBLIC.glob(f"{market}-fundingRate-*.zip")):
        with ZipFile(path) as z:
            for row in reader(z.read(z.namelist()[0]).decode().splitlines()):
                if not row[0].isdigit():
                    continue
                time = int(row[0])
                hour = time // HOUR
                assert int(row[1]) == 8 and hour not in rates
                rates[hour] = (time, D(row[2]), marks[hour][0])
    return [row for _, row in sorted(rates.items()) if START <= row[0] < END]


def native_fit(btc, hourly, rates):
    base_orders, deferred = btc["orders"], btc["deferred_orders"]

    def closed_results(orders):
        active, completed = None, []
        for x in orders:
            if x["kind"] == "entry":
                assert active is None
                active = x
            else:
                assert active and active["side"] == -x["side"]
                completed.append(active["side"] * (D(x["reference_price"]) - D(active["reference_price"])))
                active = None
        assert active
        return completed, active

    lots, long_entry = closed_results(base_orders)
    deferred_lots, deferred_open = closed_results(deferred)
    assert len(base_orders) == 19 and len(lots) == 9 and len(deferred) == 13
    assert sum(lots) == D("-488.00") and sum(deferred_lots) == D("-2217.20")
    assert long_entry["time"] == timestamp("2024-02-08") and D(long_entry["reference_price"]) == D("44326.3")
    assert D(long_entry["reference_price"]) == NATIVE_MARGIN * 10
    valuation = timestamp("2024-02-16T16:00")
    assert hourly[valuation // HOUR][0] - NATIVE_MARGIN * 10 == NATIVE_OPEN
    current_balance_clock = timestamp("2024-02-17")
    short_from, short_to = timestamp("2024-01-23"), timestamp("2024-01-25")
    events = []
    for recorded_time, rate, mark in rates:
        scheduled = recorded_time // HOUR * HOUR
        if short_from < scheduled <= short_to:
            events.append(rate * mark)
        if long_entry["time"] < scheduled <= valuation:
            events.append(-rate * mark)
    implied = NATIVE_RET - NATIVE_CLOSED - NATIVE_OPEN + NATIVE_FEE
    assert implied == D("-95.416034115003")
    assert len(events) == 32 and sum(events) == D("-95.4195559981304737")
    next_debit, = [-rate * mark for time, rate, mark in rates if time // HOUR * HOUR == current_balance_clock]
    free = CAPITAL + NATIVE_CLOSED - NATIVE_FEE - NATIVE_MARGIN + implied + next_debit
    assert free.quantize(D("1"), rounding=ROUND_HALF_UP) == 44897
    gross_spread_sensitivity = sum(lots) - D("0.1") * 18
    assert gross_spread_sensitivity == NATIVE_CLOSED
    model_fee = FEE * sum(D(o["reference_price"]) for o in base_orders)
    assert model_fee == D("79.896410")
    return {
        "native_table": {"displayed_trade_count": 19, "initial_usdt": CAPITAL, "market": "BTCUSDT perpetual",
            "free_usdt": 44897, "status_update_display": "2024-02-17 08:04:00", "closeout": NATIVE_CLOSED,
            "open_pnl": NATIVE_OPEN, "margin": NATIVE_MARGIN, "fee": NATIVE_FEE,
            "marked_estimated_returns": NATIVE_RET, "marked_return_pct": D("13.836"), "marked_drawdown_pct": D("2.159")},
        "primary_one_btc_broker_fit": {"orders": base_orders, "closed_reference_pnl_gross": sum(lots),
            "native_minus_reference_closeout": NATIVE_CLOSED - sum(lots), "model_fee": model_fee,
            "native_minus_model_fee": NATIVE_FEE - model_fee,
            "ending_entry": long_entry, "inferred_leverage": 10, "position_valuation_utc": iso(valuation),
            "exposed_mark_price_usdt": hourly[valuation // HOUR][0], "position_pnl_exact_match": NATIVE_OPEN,
            "one_tick_adverse_per_closed_side_sensitivity": gross_spread_sensitivity,
            "sensitivity_note": "An adverse 0.1 USDT tick on each of 18 closed fees-independent sides would equal the native gross output. This is a sensitivity and does not establish the historic bid/ask policy or repair the commission residual."},
        "conventional_deferred_flat_controls": {"order_count": len(deferred), "completed": len(deferred_lots),
            "gross": sum(deferred_lots), "end_position_entry": deferred_open},
        "funding": {"implied_native_return_adjustment": implied, "archived_funding_proxy": sum(events),
            "wallet_adjustment_delta": sum(events) - implied, "settlements": len(events), "next_debit": next_debit,
            "inferred_cash_after_next_funding": free,
            "native_boundary_convention": "From the native margin and P&L, one short is held Jan 23–25 and one long from Feb 8. For the model, settlements at an opening are assigned before entry and settlements at the short's exit before exit. Hourly Binance mark-open values are proxies."},
        "limits": "The native original run is stronger evidence for settings, causal chart states and broker clock. Exact native individual prices, lot-level win rate, settlement logs and account order list are unpublished. Its native drawdown cannot be directly recomputed from the screenshot alone.",
    }


def select_fill(tape, order, window):
    side = order["side"]
    time = order["time"]
    matching = [r for r in tape if r[4] == (side < 0)]
    first20 = sum(D(r[3]) for r in matching if time <= r[1] < time + 20_000)
    left, aggregate = D(1), D(0)
    allocations = []
    for trade_id, stamp, price, amount, _ in matching:
        assert time <= stamp < time + window
        amount, price = D(amount), D(price)
        q = min(left, amount)
        allocations.append({"trade_id": trade_id, "time": stamp, "price": price, "observed_qty": amount, "allocated_qty": q})
        aggregate += q * price
        left -= q
        if left == 0:
            break
    assert left == 0 and sum(a["allocated_qty"] for a in allocations) == 1
    return {**order, "price": aggregate, "first_20s_same_side_qty": first20,
        "complete_ms_after_clock": allocations[-1]["time"] - time, "allocated_prints": allocations}


def position_funding(fills, rates, end):
    position, events = D(0), []
    executions = sorted((a["time"], f["side"] * a["allocated_qty"]) for f in fills for a in f["allocated_prints"])
    j = 0
    for time, rate, mark in rates:
        if time >= end:
            break
        while j < len(executions) and executions[j][0] < time:
            position += executions[j][1]
            j += 1
        if position:
            events.append({"time": time, "carried_base_qty": position, "rate": rate, "settlement_hour_mark_proxy": mark,
                "amount": -position * rate * mark})
    return events


def account_replay(market, candidate, hourly, slice_map, window, rate=FEE):
    rates = funding_schedule(market)
    events, lots, opened = [], [], None
    fills = [select_fill(slice_map[market, r["time"]], r, window) for r in candidate["orders"]]
    flat_limit = D(1)
    for f in fills:
        fill_side = f["side"]
        marks = f["allocated_prints"]
        position_cash = -D(fill_side) * f["price"]
        calculated = sum((D(-fill_side) * a["allocated_qty"] * a["price"] for a in marks), D(0))
        assert calculated == position_cash and max(a["time"] for a in marks) < f["time"] + window
        if f["kind"] == "entry":
            assert opened is None
            opened = f
        else:
            assert opened and opened["side"] == -fill_side
            gross = D(opened["side"]) * (f["price"] - opened["price"])
            assert gross == position_cash - D(opened["side"]) * opened["price"]
            fees = rate * (opened["price"] + f["price"])
            funding = position_funding([opened, f], rates, END)
            attributed = sum((entry["amount"] for entry in funding), D(0))
            lots.append({"entry": opened, "exit": f, "gross": gross, "fees": fees, "after_fees": gross - fees,
                "funding": attributed, "net": gross - fees + attributed, "settlements": funding})
            opened = None
        events.extend((p["time"], 1, fill_side * p["allocated_qty"],
            p["allocated_qty"] * p["price"] * (-fill_side - rate)) for p in marks)
    assert opened and opened["side"] == 1
    open_funding = position_funding([opened], rates, END)
    ledger_funding = position_funding(fills, rates, END)
    assert sum(x["amount"] for x in ledger_funding) == sum(l["funding"] for l in lots) + sum(x["amount"] for x in open_funding)
    events.extend((f["time"], 0, D(0), f["amount"]) for f in ledger_funding)
    events.sort()
    position, balance = D(0), CAPITAL
    path = [(START, CAPITAL)]
    i = 0
    for ival in range(START // HOUR, END // HOUR):
        end_bar = (ival + 1) * HOUR
        while i < len(events) and events[i][0] < end_bar:
            _, _, q, cash = events[i]
            position += q
            balance += cash
            assert abs(position) <= flat_limit
            i += 1
        mark = hourly[ival][3]
        equity = balance + position * mark
        assert abs(position) * mark / 10 < equity
        path.append((end_bar - 1, equity))
    assert position == 1 and i == len(events)
    expected = CAPITAL + sum(lot["net"] for lot in lots) + hourly[END // HOUR - 1][3]
    expected -= opened["price"] * (1 + rate)
    expected += sum(e["amount"] for e in open_funding)
    assert expected == path[-1][1]
    return {"closed": lots, "fills": fills, "ending_position": opened, "open_funding": open_funding,
        "ending_equity_usdt": expected, "hourly_marked_drawdown": drawdown(path), "fee_rate": rate,
        "max_ms_to_complete": max(x["complete_ms_after_clock"] for x in fills)}


def drawdown(values):
    highest, maximum, peak_time = CAPITAL, D(0), START
    report = {"usdt": D(0), "ratio": D(0)}
    for time, amount in values:
        if amount > highest:
            highest, peak_time = amount, time
        loss = highest - amount
        if loss > maximum:
            maximum = loss
            report = {"usdt": loss, "ratio": loss / highest, "peak_equity": highest,
                "trough_equity": amount, "peak_utc": iso(peak_time), "trough_utc": iso(time)}
    return report


def score(market, replay, url):
    t = replay["closed"]
    gross, after_fees, fees, funding, net = (sum(r[x] for r in t) for x in ("gross", "after_fees", "fees", "funding", "net"))
    assert gross - fees == after_fees and after_fees + funding == net
    dds = {}
    for tag in ("gross", "after_fees", "net"):
        level, points = CAPITAL, []
        for item in t:
            level += item[tag]
            points.append((item["exit"]["allocated_prints"][-1]["time"], level))
        dds[tag] = drawdown(points)
    return {"id": 3281, "source": url, "source_sha256": SOURCE_SHA,
        "group": "FMZ Pine · Native-evidenced developing MTF timing",
        "period": "FMZ saved window · Jan 19–Feb 18 2024 UTC+08",
        "market": market, "interval": "1d", "archive_interval": "1h, 15m, dated signed prints",
        "currency": "USDT", "quote_currency": "USDT", "market_data": "Official Binance USD-M trade and funding archives",
        "exit": "FMZ source KC close with day-open and first synthetic tick timing, repriced on signed trade prints",
        "trades": len(t), "unsettled": 1, "gross": float(gross), "after_fees": float(after_fees), "fees": float(fees),
        "funding": float(funding), "net": float(net), "execution": 0.0,
        "gross_wins": sum(x["gross"] > 0 for x in t), "fee_wins": sum(x["after_fees"] > 0 for x in t),
        "net_wins": sum(x["net"] > 0 for x in t), "gross_dd": float(dds["gross"]["usdt"]),
        "fee_dd": float(dds["after_fees"]["usdt"]), "net_dd": float(dds["net"]["usdt"]),
        "net_dd_pct": float(dds["net"]["ratio"]), "closed_drawdown": dds}


def build():
    manifest, plan, tape = map(load, ("downloads3281.json", "plan-3281.json", "tape3281.json"))
    assert json.loads(json.dumps(produce(), default=str)) == plan
    assert tape["max_window_ms"] == 240_000
    assert len(tape["files"]) == 19
    archive_receipts = {k: p for k, p in manifest.items() if k.endswith(".zip")}
    assert len(archive_receipts) == 44
    for name, proof in archive_receipts.items():
        assert digest(PUBLIC / name) == proof["sha256"] == (PUBLIC / (name + ".CHECKSUM")).read_text().split()[0]
    slices = {}
    for archive in tape["files"]:
        assert digest(ROOT / "tape" / archive["url"].split("/")[-1]) == archive["zip_sha256"]
        slices.update({(archive["market"], int(k)): d for k, d in archive["slices"].items()})
    assert len(slices) == 32

    details, rows = {}, []
    source_url = manifest["source3281.md"]["url"].replace("raw.githubusercontent.com/fmzquant/strategies/", "github.com/fmzquant/strategies/blob/")
    for market, candidate in plan.items():
        hourly = bar_data(f"{market}-1h-*.zip", HOUR)
        replay = account_replay(market, candidate, hourly, slices, tape["max_window_ms"])
        sensitivity = account_replay(market, candidate, hourly, slices, tape["max_window_ms"], D("0.0005"))
        details[market] = {"primary": replay, "5bp_fee_sensitivity": score(market, sensitivity, source_url)}
        rows.append(score(market, replay, source_url))
    assert [r["trades"] for r in rows] == [9, 6]
    slow = [f for result in details.values() for f in result["primary"]["fills"] if f["complete_ms_after_clock"] >= 20_000]
    assert len(slow) == 1 and slow[0]["first_20s_same_side_qty"] == D("0.683")

    native = native_fit(plan["BTCUSDT"], bar_data("BTCUSDT-1h-*.zip", HOUR), funding_schedule("BTCUSDT"))
    market = bar_data("BTCUSDT-1d-*.zip", DAY)
    return {
        "coverage": [[3281, "Tested · FMZ native-evidenced developing HTF study",
            "Active publisher screenshot shows all 120 D/10D/15D/30D colors matching as-of-daily-close grouping. Authored KC/entry rules and documentary synthetic schedule support a reproducible BTC/ETH historical study with signed prints for 32 modeled orders. The original native ledger, exact matching and complete venue fills remain unexported."]],
        "results": rows,
        "metrics": [],
        "source": source_provenance(),
        "chart_evidence": color_counts(market),
        "terminal_chart": market_cutoff(),
        "publisher_native_discrepancies": native,
        "assumptions": {
            "window_utc": [iso(START), iso(END)], "only_complete_daily_decisions": 30,
            "source_port_qty_on_linear_usdt_futures": 1, "initial_assets_usdt": CAPITAL, "native_leverage_inferred": 10,
            "native_fee_rate_inferred_from_rounded_turnover": FEE,
            "secondary_taker_fee_market_comparison_url": "https://www.binance.com/en-PH/support/faq/detail/360033544231",
            "tick_algorithm_ref": TICK_METHOD,
            "order_timing": "Daily indicators see through prior bar close only. Broker model fills eligible orders from the next UTC daily open. When a new entry and same-direction close are both acted upon in one calculation, the close becomes eligible at the next normal documented synthetic tick 4 minutes later. The fixed schedule is shared across both assets and yields 19 orders on the author BTC screen. Legacy Pine projected timing is confined to the publisher's visible warmup.",
            "signed_capacity_model": "Allocate chronological same-side aggressive trades after each eligible order clock, 1 base unit in total, with each allocation capped at the archived print size. Four-minute TTL uses the next documented normal tick interval and supplies no extra time after that boundary. The Feb 7 BTC close cannot complete in 20 seconds and uses archived capacity after that point. Calibrating the clock to the native image does not show that an extra order could actually access that capacity.",
            "commissions_and_funding": "Primary commission is the inferred 1 bp native scale. A 5 bp sensitivity uses the same fills and positions. Published funding timestamps are compared to signed allocation timestamps and applied to held inventory with the historical hourly mark-open as proxy. Funding events at an exact fill timestamp are processed first.",
            "drawdown": "Workbook scores closed cash equity only, even when the last lot is still held. Detailed report separately marks equity at each archived one-hour close including current position, fees and accrued funding.",
            "scope": "This is a historical model of the FMZ developing-chart port, preserving the documented active conditions. No source or venue claims are made for the original TradingView legacy history or simulated same-tick fill prices.",
        },
        "public_archive_receipts": archive_receipts,
        "signed_print_archive_receipts": [{k: v for k, v in x.items() if k != "slices"} for x in tape["files"]],
        "publisher_figure": {"url": manifest["chart-3281.png"]["url"], "sha256": PUBLISHER_SHA},
        "publisher_page": manifest["publisher442089.html"]["url"],
        "plan_sha256": digest(ROOT / "plan-3281.json"), "signed_tape_sha256": digest(ROOT / "tape3281.json"),
        "sample_detail": details,
    }


if __name__ == "__main__":
    result = build()
    blob = (json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n").encode("utf-8")
    (ROOT / OUTPUT).write_bytes(blob)
    print(OUTPUT, sha256(blob).hexdigest())
    for row in result["results"]:
        print(row["market"], {k: row[k] for k in ("trades", "gross", "after_fees", "funding", "net", "net_wins", "net_dd", "net_dd_pct")})
