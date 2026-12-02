"""Persist public, on-time four-leg basket observations; never submit an order."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

import basket_rules
import basket_replay
from basket_replay import BAR, D, SYMBOLS, decimal, plan, reserve
from forward_scan import BASE, RECENT_SECONDS, public_result
from replay import valid
from round2_forward import EXPECTED_ERRORS, quote
from crypto_skills.delta_candidate_capture import init_store, record
from crypto_skills.delta_plan import plan_batch

PRODUCT_FIELDS = ("id", "symbol", "contract_type", "notional_type", "is_quanto", "contract_unit_currency",
                  "underlying_asset", "quoting_asset", "settling_asset", "trading_status", "tick_size",
                  "contract_value", "taker_commission_rate", "initial_margin", "state")


def tail(symbol, slot, fetch):
    start = slot - BAR * basket_rules.LOOKBACK
    raw = fetch("/history/candles", symbol=symbol, resolution="5m", start=start-2*BAR, end=slot-1)
    idx = {}
    for r in raw:
        t = int(r["time"])
        if start <= t < slot:
            vol = r.get("volume") or 0 if symbol.startswith("MARK:") else r["volume"]
            bar = {k: float(r[k]) for k in ("open", "high", "low", "close")}
            bar.update(time=t, volume=float(vol))
            if t in idx or t % BAR or not valid(bar):
                raise ValueError("Invalid or duplicate candle")
            idx[t] = bar
    return [idx[t] for t in range(start, slot, BAR)]


def product(symbol, fetch):
    row = fetch("/products/" + symbol)
    if row["symbol"] != symbol or row["state"] != "live" or decimal(row["contract_value"])*3 != decimal(basket_rules.UNITS[symbol]):
        raise ValueError("Product identity, current listing or contract units differ")
    out = {k: row[k] for k in PRODUCT_FIELDS}
    for k in ("underlying_asset", "quoting_asset", "settling_asset"):
        out[k] = {"symbol": out[k]["symbol"]}
    return out


def check_budget(hist, books, products, sides, slot, now, cash, daily):
    earlier = plan(hist, sides, slot, products, cash, daily)
    if not earlier:
        return {"status": "lagged_planning_veto"}
    markets, prices = [], {}
    for s in SYMBOLS:
        b, p = books[s], products[s]
        depth = b["ask_contracts"] if sides[s] == 1 else b["bid_contracts"]
        if depth < 3:
            return {"status": "insufficient_displayed_contracts", "symbol": s}
        value = decimal(p["contract_value"])
        turnover = sum(decimal(r["close"])*decimal(r["volume"])*value for r in hist[s])
        ticker = dict(product_id=p["id"], timestamp=int(b["exchange_at"]*1_000_000),
                      turnover_usd=turnover, quotes=dict(best_bid=b["bid"], best_ask=b["ask"]))
        markets.append((p, ticker, {"side": sides[s]}))
        prices[s] = decimal(b["ask"] if sides[s] == 1 else b["bid"])
    proposed = plan_batch(markets, now, cash, daily, contracts=3)
    if proposed["status"] != "planned" or {e["symbol"] for e in proposed["entries"]} != set(SYMBOLS):
        return {"status": "fresh_batch_plan_veto"}
    orders = proposed["entries"]
    current = reserve(orders, prices, sides, products, cash, daily)
    if current is None:
        return {"status": "combined_margin_or_risk_veto"}
    legs = {}
    for order in orders:
        s = order["symbol"]
        stop, target = basket_replay.levels(prices[s], decimal(products[s]["tick_size"]), sides[s])
        legs[s] = dict(side=sides[s], contracts=3, executable_reference=float(prices[s]),
                       stop=float(stop), target=float(target), leverage=order["leverage"])
    return dict(status="illustrative_budget_pass", lagged_reserve=earlier[1], live_reserve=current, legs=legs)


def capture(slot, cash, daily, fetch=public_result, clock=time.time):
    series, products, books, errors = {}, {}, {}, {}
    started = clock()
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [(series, s, pool.submit(tail, s, slot, fetch), "bars") for s in
                (*SYMBOLS, *("MARK:"+s for s in SYMBOLS))]
        jobs += [(products, s, pool.submit(product, s, fetch), "product") for s in SYMBOLS]
        for dest, sym, job, kind in jobs:
            try:
                dest[sym] = job.result()
            except EXPECTED_ERRORS as error:
                errors[kind+":"+sym] = str(error)
        jobs = [(s, pool.submit(quote, s, fetch, clock)) for s in SYMBOLS]
        for s, job in jobs:
            try:
                books[s] = job.result()
            except EXPECTED_ERRORS as error:
                errors["book:"+s] = str(error)
    now = clock()
    on_time = slot <= started <= now <= slot + RECENT_SECONDS
    funding_clear = slot % 3600 != 0 and slot//3600 == (int(now)+600)//3600
    for b in books.values():
        b["fresh"] = (slot <= b["received_at"] <= now and 0 <= now-b["exchange_at"] <= 3
                      and 0 <= now-b["received_at"] <= 3 and b["bid"] < b["ask"])
    hist = {s: series[s] for s in SYMBOLS if s in series}
    marks = {s: series["MARK:"+s] for s in SYMBOLS if "MARK:"+s in series}
    complete = len(hist) == len(marks) == 4
    fresh = len(books) == 4 and all(b["fresh"] for b in books.values())
    candidates = basket_rules.propose(hist, marks) if on_time and complete else None
    findings = {}
    if candidates is not None:
        for name, sides in candidates.items():
            if sides is None:
                findings[name] = {"status": "no_four_leg_signal"}
            elif not funding_clear or not fresh or len(products) != 4:
                findings[name] = {"status": "funding_book_or_product_veto", "sides": sides}
            else:
                findings[name] = dict(check_budget(hist, books, products, sides, slot, now, cash, daily), sides=sides)
    return dict(slot=slot, slot_utc=datetime.fromtimestamp(slot, timezone.utc).isoformat(),
                started_at=started, observed_at=now, seconds_after_close=round(now-slot, 3),
                status="late" if not on_time else ("partial" if not complete or errors else "observed"),
                funding_clear=funding_clear, complete_trade_and_mark_history=complete,
                fresh_four_books=fresh, fresh_book_symbols=[s for s,b in books.items() if b["fresh"]],
                books=books, product_count=len(products), products=products,
                expected_bars_per_series=24, series_count=len(series), bars=series, errors=errors,
                candidates=candidates, checks=findings, hypothetical_cash_usd=str(cash),
                hypothetical_daily_loss_usd=str(daily), fee_bp_per_side=5.9, allowance_bp_per_side=3.,
                authority="public_testnet_observation", account_margin_verified=False,
                orders_submitted=0, submission_status="diagnostic_only_no_authenticated_order_or_balance")


def observe(db, cash, daily):
    slot = int(time.time()//BAR)*BAR
    with db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT payload FROM observations WHERE slot=?", (slot,)).fetchone()
        if existing:
            row = dict(json.loads(existing[0]), resumed=True)
        else:
            row = capture(slot, cash, daily)
            previous = db.execute("SELECT MAX(slot) FROM observations WHERE slot<?", (slot,)).fetchone()[0]
            if previous is not None:
                row["missed_five_minute_slots"] = (slot-previous)//BAR-1
            record(db, slot, row)
    return {k: v for k, v in row.items() if k != "bars"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--illustrative-cash", type=D, required=True)
    parser.add_argument("--illustrative-daily-loss", type=D, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--poll", type=int, metavar="SLOTS")
    args = parser.parse_args()
    cash, daily = args.illustrative_cash, args.illustrative_daily_loss
    if (not cash.is_finite() or not daily.is_finite() or cash <= 0 or daily < 0
            or args.poll is not None and args.poll < 1):
        parser.error("Cash must be positive, loss nonnegative, and poll count positive.")
    args.directory.mkdir(parents=True, exist_ok=True)
    source_hash = lambda p: sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    identity = dict(version=1, endpoint=BASE, rule=source_hash(basket_rules.__file__),
                    planner=source_hash(basket_replay.__file__), collector=source_hash(__file__),
                    cash=str(cash), daily_loss=str(daily))
    with closing(sqlite3.connect(args.directory / "basket-forward.sqlite", timeout=30)) as db:
        init_store(db, identity)
        for i in range(args.poll or 1):
            now = time.time()
            # Polling starts inside a real observation window; never backfill a missed signal.
            if i or now % BAR > RECENT_SECONDS - 12:
                time.sleep(BAR - now % BAR + 4)
            print(json.dumps(observe(db, cash, daily), allow_nan=False, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
