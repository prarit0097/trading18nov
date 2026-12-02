"""Run the frozen two-symbol, three-rule historical screen. No exchange private endpoints."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import heapq
import json
from math import isfinite
from pathlib import Path
import random

import compression
import crosscoin
import reversal
from collect import BLOCKS, SYMBOLS, utc

RULES = ((crosscoin, 27), (reversal, 13), (compression, 34))
BAR = 300
UNITS = {"BTCUSD": .003, "ETHUSD": .03}
FEE = .00059
DRAG = .00030


def valid(row):
    prices = [row[k] for k in ("open", "high", "low", "close")]
    return (all(isfinite(x) for x in [*prices, row["volume"]])
            and 0 < row["low"] <= min(prices[0], prices[3])
            <= max(prices[0], prices[3]) <= row["high"] and row["volume"] >= 0)


def realized(index, t, side):
    entry = index[t]["open"]
    stop, target = entry * (1 - side * .01), entry * (1 + side * .02)
    for slot in (t, t + BAR):
        bar = index.get(slot)
        if bar is None:
            return None
        if bar["volume"] == 0:
            continue
        adverse, favorable = (bar["low"], bar["high"]) if side > 0 else (bar["high"], bar["low"])
        if side * (bar["open"] - stop) <= 0:
            return bar["open"], slot, "gap_stop"
        if side * (bar["open"] - target) >= 0:
            return target, slot, "gap_target"
        if side * (adverse - stop) <= 0:
            return stop, slot + BAR, "stop"
        if side * (favorable - target) >= 0:
            return target, slot + BAR, "target"
    bar = index.get(t + 2*BAR)
    if not bar or bar["volume"] <= 0:
        return None
    price = bar["open"]
    return price, t + 2*BAR, "deadline"


def day(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def summarize(rows, first, end, attempts=len(RULES)):
    gross = sum(r["gross"] for r in rows)
    fee = sum(r["fee"] for r in rows)
    drag = sum(r["drag"] for r in rows)
    peak = equity = drawdown = 0
    events = defaultdict(float)
    per_day = defaultdict(list)
    wins = 0
    for r in rows:
        net = r["gross"] - r["fee"] - r["drag"]
        wins += int(net > 0)
        events[r["exit"]] += net
        per_day[day(r["entry"])].append(net)
    for t in sorted(events):
        equity += events[t]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
    # Resample complete UTC entry dates, including dates with zero trades.
    blocks = [per_day.get(day(t), []) for t in range(first, end, 86400)]
    samples = []
    rng = random.Random(20261203)
    daily = [(len(x), sum(x)) for x in blocks]
    for _ in range(3000):
        batch = rng.choices(daily, k=len(daily))
        count = sum(x[0] for x in batch)
        if count:
            samples.append(sum(x[1] for x in batch) / count)
    lower = sorted(samples)[int(len(samples) * (.05 / attempts))] if samples else None
    return dict(trades=len(rows), wins=wins, win_rate=wins/len(rows) if rows else None,
                trading_days=len(per_day), gross_usd=gross, fees_usd=fee, drag_usd=drag,
                net_usd=gross-fee-drag, stress_net_usd=gross-1.5*(fee+drag),
                mean_net_usd=(gross-fee-drag)/len(rows) if rows else None,
                lower_day_bootstrap_mean_usd=lower, closed_drawdown_usd=drawdown)


def screen(rule, warm, source, first, end, *, pairs=(SYMBOLS, SYMBOLS[::-1]), units=UNITS,
           with_marks=False, attempts=len(RULES)):
    out, counts, pending = [], Counter(), []
    closed = defaultdict(float)
    busy = defaultdict(int)
    unresolved = set()
    for t in range(first, end - 2*BAR, BAR):
        while pending and pending[0][0] <= t:
            when, pnl = heapq.heappop(pending)
            closed[day(when + 19800)] += pnl
        if t % 3600 == 0 or t // 3600 != (t + 2*BAR) // 3600:
            counts["funding_boundary_slots"] += 1
            continue
        if closed[day(t + 19800)] <= -30:
            counts["daily_limit_slots"] += 1
            continue
        for symbol, peer in pairs:
            if symbol in unresolved:
                counts["symbol_slots_after_unresolved_exit"] += 1
                continue
            if busy[symbol] > t:
                continue
            keys = (symbol, "MARK:"+symbol, peer, "MARK:"+peer) if with_marks else (symbol, peer)
            history = [[source[s].get(k) for k in range(t - BAR*warm, t, BAR)]
                       for s in keys]
            if any(None in series for series in history):
                counts["missing_history_symbol_slots"] += 1
                continue
            direction = rule.signal(*history)
            counts["observed_symbol_slots"] += 1
            if direction == 0:
                continue
            assert direction in (-1, 1)
            counts["signals"] += 1
            bar = source[symbol].get(t)
            if not bar or bar["volume"] <= 0:
                counts["entry_unobservable"] += 1
                continue
            entry = bar["open"]
            quantity = units[symbol]
            if entry*quantity*(.01 + 2.02*.001 + 2.02*DRAG) + .50 > 10:
                counts["risk_veto"] += 1
                continue
            exit_info = realized(source[symbol], t, direction)
            # Without a witnessed exit, report uncertainty and prevent cascading fills.
            if exit_info is None:
                counts["exit_unobservable"] += 1
                unresolved.add(symbol)
                continue
            price, when, why = exit_info
            turnover = quantity * (entry + price)
            gross = quantity * direction * (price-entry)
            fee, drag = turnover*FEE, turnover*DRAG
            busy[symbol] = when
            heapq.heappush(pending, (when, gross-fee-drag))
            out.append(dict(symbol=symbol, side=direction, entry=t, entry_price=entry,
                            exit=when, exit_price=price, reason=why, gross=gross, fee=fee, drag=drag))
    summary = summarize(out, first, end, attempts)
    return dict(summary=summary, counters=dict(counts), fills=out,
                passes=(summary["trades"] >= 30 and summary["trading_days"] >= 10
                        and summary["net_usd"] > 0 and summary["stress_net_usd"] > 0
                        and summary["lower_day_bootstrap_mean_usd"] > 0
                        and not counts["exit_unobservable"] and not counts["entry_unobservable"]))


def run(input_file):
    raw = json.loads(gzip.decompress(input_file.read_bytes()))
    result = {"input_sha256": hashlib.sha256(input_file.read_bytes()).hexdigest(),
              "rules_sha256": {r.__name__: hashlib.sha256(Path(r.__file__).read_bytes()).hexdigest()
                               for r, _ in RULES}, "blocks": {}}
    for key, start, end in BLOCKS:
        source = {}
        for s in SYMBOLS:
            items = raw[key][s]
            source[s] = {r["time"]: r for r in items}
            if len(items) != len(source[s]) or any(r["time"] % BAR or not valid(r) for r in items):
                raise ValueError(f"Invalid {s} {key} data")
        result["blocks"][key] = {rule.__name__: screen(rule, n, source, utc(start), utc(end))
                                 for rule, n in RULES}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run(args.source)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False)+"\n", encoding="utf8")
    for block, rules in result["blocks"].items():
        for name, record in rules.items():
            v = record["summary"]
            print(block, name, v["trades"], v["wins"], round(v["gross_usd"], 4), round(v["net_usd"], 4),
                  round(v["stress_net_usd"], 4), record["passes"], record["counters"])
