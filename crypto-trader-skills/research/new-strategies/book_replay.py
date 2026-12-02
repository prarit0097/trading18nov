"""Replay the registered book experiment. No network or account access.

Adapters implementing get(t) and get_book(t) must expose only information
received by t and enforce all age limits on both exchange and receive times.
Time is integer Unix seconds; [start, end) describes the observation interval.
"""
from collections import Counter, defaultdict
from math import isfinite

from executable_book_rules import LOOKBACK, NAMES, signals
from passive_replay import TICKS, level
from replay import DRAG, FEE, day, summarize
from round2 import UNITS

SIZE = 3
ATTEMPTS = 12


def _book(row):
    if not row or not row.get("stream"):
        return False
    values = [row.get(k) for k in ("bid", "ask", "bid_size", "ask_size")]
    return (all(v is not None and isfinite(v) for v in values) and 0 < values[0] < values[1]
            and values[2] >= 0 and values[3] >= 0)


def _scan_exit(adapter, entry_book, entry, end, side, stop, target):
    """Stop at the first missing executable observation, including censored paths."""
    px, size = ("bid", "bid_size") if side > 0 else ("ask", "ask_size")
    for t in range(entry, entry + 601):
        if t >= end:
            return t, None, "right_censored_exit"
        row = entry_book if t == entry else adapter.get_book(t)
        if not _book(row):
            return t, None, "path_book_missing"
        if row["stream"] != entry_book["stream"]:
            return t, None, "path_stream_break"
        if row[size] < SIZE:
            return t, None, "path_exit_depth"
        price = row[px]
        if side * (price - stop) <= 0:
            return t, price, "stop"
        if side * (price - target) >= 0:
            return t, price, "target"
        if t == entry + 600:
            return t, price, "deadline"
    raise AssertionError("Unreachable exit")


def _settle(state, t):
    for symbol, (exit_time, pnl, _) in list(state["active"].items()):
        if exit_time is not None and exit_time <= t:
            state["by_day"][day(exit_time + 19800)] += pnl
            del state["active"][symbol]


def _history(index, t, counts):
    decisions = {n: {} for n in NAMES}
    for sym in UNITS:
        adapter = index.get(sym)
        if adapter is None:
            counts["symbol_unavailable"] += 1
            continue
        samples = [adapter.get(u) for u in range(t - LOOKBACK + 1, t + 1)]
        if any(not _book(row) or row.get("mark") is None or not isfinite(row["mark"])
               or row["mark"] <= 0 for row in samples):
            counts["missing_history_symbol_slots"] += 1
            continue
        if any(row["stream"] != samples[0]["stream"] for row in samples):
            counts["history_stream_break"] += 1
            continue
        counts["complete_history_symbol_slots"] += 1
        for name, side in signals(samples).items():
            if side:
                decisions[name][sym] = (side, samples[-1]["stream"])
    return decisions


def _apply(state, suggestions, index, t, end):
    counts = state["counts"]
    counts["signals"] += len(suggestions)
    counts["four_signals"] += int(len(suggestions) == len(UNITS))
    _settle(state, t)
    entry = t + 1
    reserved = sum(item[2] for item in state["active"].values())
    day_pnl = state["by_day"].get(day(entry + 19800), 0)
    admitted = []
    for sym, (side, stream) in suggestions.items():
        if sym in state["active"]:
            counts["already_exposed"] += 1
            continue
        row = index[sym].get_book(entry) if entry < end else None
        if not _book(row):
            counts["missing_entry_book"] += 1
            continue
        if row["stream"] != stream:
            counts["entry_stream_break"] += 1
            continue
        px, depth = ("ask", "ask_size") if side == 1 else ("bid", "bid_size")
        if row[depth] < SIZE:
            counts["entry_depth"] += 1
            continue
        price, units, tick = row[px], UNITS[sym], TICKS[sym]
        stop = level(price, -side, tick, side < 0)
        target = level(price, 2*side, tick, side > 0)
        risk = .50 + units * (abs(stop - price) + price * 2.02 * (.001 + DRAG))
        if risk > 10:
            counts["trade_risk_veto"] += 1
            continue
        if reserved + risk > 30 + min(0, day_pnl):
            counts["daily_risk_veto"] += 1
            continue
        reserved += risk
        admitted.append((sym, side, row, price, stop, target, risk))

    counts["diagnostic_entries"] += len(admitted)
    counts["four_book_risk_eligible_entries"] += int(len(admitted) == len(UNITS))
    settled_legs = 0
    for sym, side, row, price, stop, target, risk in admitted:
        when, ex, why = _scan_exit(index[sym], row, entry, end, side, stop, target)
        item = dict(symbol=sym, side=side, decision=t, entry=entry, entry_price=price,
                    contracts=SIZE, stop=stop, target=target, planned_risk_usd=risk)
        if ex is None:
            counts[why] += 1
            counts["unresolved_exit"] += 1
            state["unresolved"].append(dict(item, first_unresolved=when, reason=why))
            state["active"][sym] = (None, None, risk)
            continue
        units = UNITS[sym]
        gross = units * side * (ex - price)
        fee, drag = units * (price + ex) * FEE, units * (price + ex) * DRAG
        state["active"][sym] = (when, gross - fee - drag, risk)
        state["fills"].append(dict(item, exit=when, exit_price=ex, gross=gross,
                                   fee=fee, drag=drag, reason=why))
        settled_legs += 1
    counts["four_resolved_entries_same_decision"] += int(settled_legs == len(UNITS))


def score(index, start, end):
    """Score one independent interval, retaining unavailable and unresolved evidence."""
    if not isinstance(start, int) or not isinstance(end, int) or end <= start:
        raise ValueError("Expected an increasing integer-second interval.")
    coverage = Counter()
    states = {n: dict(counts=Counter(), active={}, by_day=defaultdict(float),
                      fills=[], unresolved=[]) for n in NAMES}
    for t in range(((start + 299) // 300) * 300, end, 300):
        coverage["scheduled_slots"] += 1
        if t % 3600 == 0 or t // 3600 != (t + 601) // 3600:
            coverage["funding_boundary_slots"] += 1
            continue
        suggestions = _history(index, t, coverage)
        for name, state in states.items():
            _apply(state, suggestions[name], index, t, end)

    rules = {}
    a, b = (start // 86400) * 86400, ((end + 86399) // 86400) * 86400
    for name, state in states.items():
        fills, counts = state["fills"], state["counts"]
        summary = summarize(fills, a, b, attempts=ATTEMPTS)
        passes = (summary["trades"] >= 30 and summary["trading_days"] >= 10
                  and summary["net_usd"] > 0 and summary["stress_net_usd"] > 0
                  and summary["lower_day_bootstrap_mean_usd"] > 0
                  and not any(counts[k] for k in (
                      "unresolved_exit", "missing_entry_book", "entry_stream_break")))
        assert counts["diagnostic_entries"] == len(fills) + len(state["unresolved"])
        rules[name] = dict(summary=summary, counters=dict(counts), fills=fills,
                           unresolved=state["unresolved"], passes=bool(passes),
                           coins={s: summarize([r for r in fills if r["symbol"] == s],
                                               a, b, attempts=ATTEMPTS) for s in UNITS})
    return dict(start=start, end_exclusive=end, coverage=dict(coverage), rules=rules,
                account_orders_placed_by_replay=0)
