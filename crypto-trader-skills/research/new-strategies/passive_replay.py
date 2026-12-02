"""Round 3 passive-order historical diagnostic. All cash flows are simulated."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import gzip
import hashlib
import json
from math import isclose
from pathlib import Path

from collect import collect, utc
from replay import day, summarize, valid, FEE, DRAG
from round2 import PAIRS, UNITS

BLOCKS = (("feb", "2026-02-01", "2026-02-16"), ("mar", "2026-03-01", "2026-03-16"),
          ("apr", "2026-04-01", "2026-04-16"))
TICKS = dict(BTCUSD=.1, ETHUSD=.05, SOLUSD=.0001, XRPUSD=.0001)


def rounded(price, tick, up):
    unit = Decimal(str(tick))
    return float((Decimal(str(price)) / unit).to_integral_value(
        rounding=ROUND_CEILING if up else ROUND_FLOOR) * unit)


def level(limit, percent, tick, up):
    return rounded(Decimal(str(limit)) * (100 + percent) / 100, tick, up)


def penetrates(row, side, limit, tick):
    if not row or row["volume"] < 3 or side * (row["open"] - limit) <= 0:
        return False
    extreme = row["low"] if side > 0 else row["high"]
    gap = side * (limit-extreme)
    return gap > tick or isclose(gap, tick, rel_tol=1e-8, abs_tol=tick*1e-7)


def outcome(tape, fill_time, side, limit, tick):
    stop = level(limit, -side, tick, side < 0)
    target = level(limit, 2*side, tick, side > 0)
    for t in range(fill_time, fill_time+600, 60):
        row = tape.get(t)
        if row is None:
            return None
        if row["volume"] <= 0:
            continue
        adverse, favorable = (row["low"], row["high"]) if side > 0 else (row["high"], row["low"])
        if t > fill_time and side * (row["open"]-stop) <= 0:
            return row["open"], t, "gap_stop"
        if t > fill_time and side * (row["open"]-target) >= 0:
            return target, t, "gap_target"
        if side * (adverse-stop) <= 0:
            return stop, t + 60, "stop"
        if t > fill_time and side * (favorable-target) >= 0:
            return target, t + 60, "target"
    end = fill_time + 600
    row = tape.get(end)
    return (row["open"], end, "deadline") if row and row["volume"] > 0 else None


def five_minute(tape):
    out = {}
    for t in tape:
        if t % 300:
            continue
        group = [tape.get(u) for u in range(t, t+300, 60)]
        if any(r is None for r in group):
            continue
        out[t] = dict(time=t, open=group[0]["open"], close=group[-1]["close"],
                      high=max(r["high"] for r in group), low=min(r["low"] for r in group),
                      volume=sum(r["volume"] for r in group))
    return out


def screen(tapes, first, end):
    from passive_quotes import quotes
    history = {s:five_minute(tape) for s,tape in tapes.items()}
    # Derive the frozen strategy keys from the module, including all-flat runs.
    names = ("peer_dip_bid", "wick_supply_offer", "volume_node_recoil")
    states = {n:dict(fills=[], counts=Counter(), active={}, pnl=defaultdict(float)) for n in names}
    for t in range(first, end-660, 300):
        if t % 3600 == 0 or t//3600 != (t+660)//3600:
            continue
        suggestions = {n:{} for n in names}
        for symbol, peer in PAIRS.items():
            tails = [[history[s].get(u) for u in range(t-24*300, t, 300)] for s in (symbol,peer)]
            if any(None in tail for tail in tails):
                continue
            for n, q in quotes(*tails).items():
                if q is not None:
                    suggestions[n][symbol] = q
        for n, state in states.items():
            fills, counts, active, pnl = (state[k] for k in ("fills","counts","active","pnl"))
            for symbol, (exit_time, net, _) in list(active.items()):
                if exit_time <= t:
                    pnl[day(exit_time+19800)] += net
                    del active[symbol]
            counts["four_signals"] += int(len(suggestions[n]) == 4)
            current_day = day(t+19800)
            reserved = sum(v[2] for v in active.values())
            approved = []
            for sym, (side, raw) in suggestions[n].items():
                assert side in (-1,1)
                counts["signals"] += 1
                if sym in active:
                    counts["already_exposed"] += 1
                    continue
                tick, qty = TICKS[sym], UNITS[sym]
                limit = rounded(raw, tick, side < 0)
                if limit <= 0 or side*(history[sym][t-300]["close"]-limit) <= 0:
                    counts["nonpassive"] += 1
                    continue
                risk = qty*(abs(limit-level(limit, -side, tick, side<0))
                            + limit*(2.02*.001 + 1.02*DRAG))+.50
                if risk > 10 or reserved + risk > 30+min(0,pnl[current_day]):
                    counts["risk_veto"] += 1
                    continue
                approved.append((sym,side,limit,risk))
                reserved += risk
            counts["four_risk_eligible_quotes"] += int(len(approved) == 4)
            for sym, side, limit, risk in approved:
                counts["eligible_quotes"] += 1
                slot = t + 60
                row = tapes[sym].get(slot)
                if not row:
                    counts["missing_entry_minute"] += 1
                    continue
                if row["volume"] > 0 and side*(row["open"]-limit) <= 0:
                    counts["opening_crossed"] += 1
                    continue
                if not penetrates(row,side,limit,TICKS[sym]):
                    counts["unfilled_proxy"] += 1
                    continue
                exit_info = outcome(tapes[sym],slot,side,limit,TICKS[sym])
                if exit_info is None:
                    counts["unresolved_exit"] += 1
                    active[sym] = (end,0,risk)
                    continue
                ex, when, why = exit_info
                qty = UNITS[sym]
                gross, fee, drag = qty*side*(ex-limit), qty*(ex+limit)*FEE, qty*ex*DRAG
                active[sym] = (when,gross-fee-drag,risk)
                fills.append(dict(symbol=sym,side=side,decision=t,entry=slot,entry_price=limit,
                                  exit=when,exit_price=ex,reason=why,gross=gross,fee=fee,drag=drag))
    results = {}
    for name, state in states.items():
        fills, counts = state["fills"], state["counts"]
        summary = summarize(fills,first,end,attempts=9)
        results[name] = dict(summary=summary,counters=dict(counts),fills=fills,
                             coins={s:summarize([r for r in fills if r["symbol"]==s],first,end,9)
                                    for s in PAIRS},
                             passes=(summary["trades"]>=30 and summary["trading_days"]>=10
                                     and summary["net_usd"]>0 and summary["stress_net_usd"]>0
                                     and summary["lower_day_bootstrap_mean_usd"]>0
                                     and not counts["missing_entry_minute"] and not counts["unresolved_exit"]))
    return results


def run(path):
    import passive_quotes
    raw = json.loads(gzip.decompress(path.read_bytes()))
    out = dict(input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
               rule_sha256=hashlib.sha256(Path(passive_quotes.__file__).read_bytes()).hexdigest(), blocks={})
    for label, start, end in BLOCKS:
        tapes = {}
        for s in PAIRS:
            rows = raw[label][s]
            tapes[s] = {r["time"]:r for r in rows}
            if len(tapes[s]) != len(rows) or any(r["time"]%60 or not valid(r) for r in rows):
                raise ValueError(f"Invalid {s} {label} one-minute archive")
        out["blocks"][label] = screen(tapes,utc(start),utc(end))
    return out


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("collect","score"))
    p.add_argument("capture",type=Path)
    p.add_argument("--output",type=Path,default=Path("round3.json"))
    a=p.parse_args()
    if a.action=="collect":
        collect(a.capture,BLOCKS,tuple(PAIRS),"1m")
    else:
        res=run(a.capture)
        a.output.write_text(json.dumps(res,indent=2,allow_nan=False)+"\n",encoding="utf8")
        for period, strategies in res["blocks"].items():
            for name,v in strategies.items():
                s=v["summary"]
                print(period,name,s["trades"],s["wins"],round(s["net_usd"],4),
                      round(s["stress_net_usd"],4),v["passes"],v["counters"])
