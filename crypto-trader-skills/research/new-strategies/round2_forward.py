"""Observe Delta India testnet trades, marks and top-of-book for round 2.

Use --directory LOCAL_DIR --once or --poll N. Each five-minute close gets at
most one prospective evidence record. No private endpoint or order is used.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from http.client import HTTPException
import json
import math
from pathlib import Path
import sqlite3
import time

import absorption
import basis_rules
import mark_lead
from forward_scan import BAR, BASE, RECENT_SECONDS, public_result
from round2 import PAIRS, SERIES
from replay import valid
from crypto_skills.delta_candidate_capture import init_store, record, MAX_QUOTE_AGE


RULES = (absorption, basis_rules, mark_lead)
WINDOW = max(rule.LOOKBACK for rule in RULES)
EXPECTED_ERRORS = (OSError, HTTPException, ValueError, LookupError, TypeError, ArithmeticError, RuntimeError)


def candles(symbol, slot, fetch):
    since = slot - WINDOW * BAR
    rows = fetch("/history/candles", symbol=symbol, resolution="5m", start=since-2*BAR, end=slot-1)
    result = {}
    for row in rows:
        t = int(row["time"])
        if not since <= t < slot:
            continue
        bar = {k: float(row[k]) for k in ("open", "high", "low", "close")}
        # Delta mark candles report null volume. Their mark prices never represent trade size.
        volume = (row.get("volume") or 0) if symbol.startswith("MARK:") else row["volume"]
        bar.update(time=t, volume=float(volume))
        if t % BAR or t in result or not valid(bar):
            raise ValueError(f"Invalid or duplicate {symbol} candle")
        result[t] = bar
    return result


def quote(symbol, fetch, clock):
    raw = fetch("/l2orderbook/" + symbol, depth=1)
    if raw["symbol"] != symbol:
        raise ValueError("Book symbol differs")
    observed = clock()
    updated = int(raw["last_updated_at"]) / 1_000_000
    bid, ask = raw["buy"][0], raw["sell"][0]
    bp, ap = float(bid["price"]), float(ask["price"])
    bs, az = float(bid["size"]), float(ask["size"])
    if not all(math.isfinite(x) for x in (updated, bp, ap, bs, az)) or not (0 < bp <= ap and min(bs, az) >= 0):
        raise ValueError("Invalid top-of-book prices or contract sizes")
    return dict(bid=bp, ask=ap, bid_contracts=bs, ask_contracts=az, received_at=observed, exchange_at=updated)


def capture(slot, fetch=public_result, clock=time.time):
    started = clock()
    books, series, errors = {}, {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = [(s, series, pool.submit(candles, s, slot, fetch)) for s in SERIES]
        tasks += [(s, books, pool.submit(quote, s, fetch, clock)) for s in PAIRS]
        for symbol, target, task in tasks:
            try:
                target[symbol] = task.result()
            except EXPECTED_ERRORS as exc:
                errors[("book:" if target is books else "candles:") + symbol] = str(exc)
    observed = clock()
    fresh = 0 <= observed - slot <= RECENT_SECONDS
    signals, four, incomplete = {}, [], False
    for rule in RULES:
        decisions = {}
        for symbol, peer in PAIRS.items():
            required = (symbol, "MARK:"+symbol, peer, "MARK:"+peer)
            times = range(slot - BAR*rule.LOOKBACK, slot, BAR)
            if not fresh or any(t not in series.get(s, {}) for s in required for t in times):
                decisions[symbol] = None
                incomplete = True
                continue
            direction = rule.signal(*([series[s][t] for t in times] for s in required))
            assert direction in (-1, 0, 1)
            decisions[symbol] = direction
        signals[rule.__name__] = decisions
        if all(decisions[s] for s in PAIRS):
            four.append(rule.__name__)
    for b in books.values():
        b["fresh_at_decision"] = (fresh and slot <= b["received_at"] <= observed
                                  and b["exchange_at"] >= slot
                                  and -2 <= b["received_at"]-b["exchange_at"] <= MAX_QUOTE_AGE
                                  and -2 <= observed-b["exchange_at"] <= MAX_QUOTE_AGE)
    funding_clear = slot % 3600 != 0 and slot // 3600 == (slot + 2*BAR) // 3600
    quoted_four = []
    for rule_name in four:
        sides = signals[rule_name]
        if funding_clear and all(s in books and books[s]["fresh_at_decision"] and
                                 books[s]["ask_contracts" if sides[s] > 0 else "bid_contracts"] >= 3
                                 for s in PAIRS):
            quoted_four.append(rule_name)
    # A mixed-rule observation is diagnostic. Each rule's registered results stay separate.
    by_symbol = {}
    for symbol in PAIRS:
        fired = {name: sides[symbol] for name, sides in signals.items() if sides[symbol]}
        distinct = set(fired.values())
        by_symbol[symbol] = dict(fired=fired, conflict=len(distinct) > 1,
                                 direction=distinct.pop() if len(distinct) == 1 else None)
    return dict(slot=slot, started_at=started, observed_at=observed,
                status="late" if not fresh else ("partial" if incomplete or errors else "observed"),
                signals=signals, simultaneous_rules=four, simultaneous_rules_with_quotes=quoted_four,
                by_symbol=by_symbol, four_unambiguous_directions=all(v["direction"] for v in by_symbol.values()),
                funding_boundary_clear=funding_clear, books=books, errors=errors,
                type="shadow_signal_only", bars={s:[b[t] for t in sorted(b)] for s,b in series.items()})


def observe(db):
    slot = int(time.time()//BAR)*BAR
    if db.execute("SELECT 1 FROM observations WHERE slot=?", (slot,)).fetchone():
        return dict(slot=slot, status="already_recorded")
    row = capture(slot)
    if row["status"] == "partial" and time.time() < slot + RECENT_SECONDS - 12:
        # Preserve quotes paired with each attempted decision. Never combine attempts' inputs.
        time.sleep(2)
        second = capture(slot)
        if second["status"] == "observed":
            second["first_partial_attempt"] = row
            row = second
        else:
            row["retry_attempt"] = second
    previous = db.execute("SELECT MAX(slot) FROM observations WHERE slot < ?", (slot,)).fetchone()[0]
    if previous is not None and previous + BAR < slot:
        row["missed_slots"] = dict(first=previous+BAR, last=slot-BAR, count=(slot-previous)//BAR-1)
    if not record(db, slot, row):
        return dict(slot=slot, status="already_recorded")
    summary = {k:v for k,v in row.items() if k not in ("bars", "retry_attempt", "first_partial_attempt")}
    summary["captures"] = 1 + int("retry_attempt" in row or "first_partial_attempt" in row)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--poll", type=int, metavar="SLOTS")
    args = parser.parse_args()
    if args.poll is not None and args.poll < 1:
        parser.error("--poll must be positive")
    args.directory.mkdir(parents=True, exist_ok=True)
    identity = dict(version="round2-forward-v1", venue=BASE, peers=PAIRS, hashes={
        r.__name__: sha256(Path(r.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for r in RULES})
    with closing(sqlite3.connect(args.directory/"round2-forward.sqlite", timeout=20)) as db:
        init_store(db, identity)
        for index in range(args.poll or 1):
            result = observe(db)
            print(json.dumps(result, sort_keys=True), flush=True)
            if args.poll and index + 1 < args.poll:
                time.sleep(max(0, result["slot"] + BAR + 4 - time.time()))


if __name__ == "__main__":
    main()
