"""Replay preregistered BLS impulses and same-side fixed-capital placebos."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from statistics import median

from basket_replay import CASH, PRODUCTS, SYMBOLS, close_basket, plan
from replay import valid
from round9_collect import CAPTURE, ROOT, STREAMS, calendar


def prepare(raw, t):
    if set(raw) != set(STREAMS):
        raise ValueError("Unexpected streams")
    tapes = {}
    for key, rows in raw.items():
        index = {}
        for row in rows:
            clock = row["time"]
            bar = dict(row, volume=0) if key.startswith("MARK:") else row
            if clock in index or clock not in range(t, t + 1200, 300) or not valid(bar):
                raise ValueError((key, clock))
            index[clock] = bar
        tapes[key] = index
    return tapes


def move(row):
    return (Decimal(str(row["close"])) / Decimal(str(row["open"])) - 1) * 10000


def observe(tapes, t):
    marks = [tapes["MARK:" + s].get(t) for s in SYMBOLS]
    trades = [tapes[s].get(t) for s in SYMBOLS]
    direction, magnitude = None, None
    if all(marks):
        mark_return = [move(bar) for bar in marks]
        magnitude = median(abs(v) for v in mark_return)
    if magnitude is None or not all(trades):
        status = "missing_candle"
    elif any(bar["volume"] <= 0 for bar in trades):
        status = "inactive_trade"
    else:
        status = "no_consensus"
        trade_return = [move(bar) for bar in trades]
        for side in (1, -1):
            if sum(side*m > 0 and side*v > 0 for m, v in zip(mark_return, trade_return)) >= 3:
                if magnitude >= Decimal("26.7"):
                    status, direction = "signal", side
                else:
                    status = "below_cost_hurdle"
                break
    return dict(signal_status=status, direction=direction,
                median_mark_abs_bp=float(magnitude) if magnitude is not None else None)


def execute(tapes, t, direction, products):
    history = {s: [tapes[s].get(t)] for s in SYMBOLS}
    if any(b[0] is None or b[0]["volume"] <= 0 for b in history.values()):
        return dict(status="missing_or_inactive_planning_trade")
    sides = {s: direction for s in SYMBOLS}
    decision = t + 300
    planned = plan(history, sides, decision, products, CASH, Decimal(0))
    if planned is None:
        return dict(status="planning_veto")
    orders, reserve = planned
    status, record = close_basket(tapes, decision, orders, sides, products, CASH, Decimal(0))
    if status == "settled":
        costs = record["fee"] + record["drag"]
        record.update(net=record["gross"] - costs, stress=record["gross"] - 1.5 * costs)
    return dict(status=status, plan=reserve, record=record)


def economics(baskets):
    out = {k: sum(item[k] for item in baskets) for k in ("gross", "fee", "drag", "net", "stress")}
    out.update(count=len(baskets), wins=sum(r["net"] > 0 for r in baskets),
               mean_net=out["net"]/len(baskets) if baskets else None)
    return out


def summarize(group):
    def settled(row, key):
        return row.get(key, {}).get("status") == "settled"
    motion = [(r["event"]["median_mark_abs_bp"], r["control"]["median_mark_abs_bp"]) for r in group]
    motion = [(a, b) for a, b in motion if a is not None and b is not None]
    pairs = [r for r in group if settled(r, "event_execution") and settled(r, "control_execution")]
    paired = [r["event_execution"]["record"]["net"] - r["control_execution"]["record"]["net"] for r in pairs]
    return dict(events=len(group), funnel=Counter(r["event"]["signal_status"] for r in group),
                execution=Counter(r["event_execution"]["status"] for r in group if "event_execution" in r),
                control_execution=Counter(r["control_execution"]["status"] for r in group if "control_execution" in r),
                paired_mark_count=len(motion),
                paired_event_median_bp=median(a for a, _ in motion) if motion else None,
                paired_control_median_bp=median(b for _, b in motion) if motion else None,
                motion_event_larger=sum(a > b for a, b in motion),
                economics=economics([r["event_execution"]["record"] for r in group if settled(r, "event_execution")]),
                paired_event=economics([r["event_execution"]["record"] for r in pairs]),
                paired_control=economics([r["control_execution"]["record"] for r in pairs]),
                paired_mean_net_difference=sum(paired)/len(pairs) if pairs else None)


def run():
    raw = json.loads(gzip.decompress(CAPTURE.read_bytes()))
    products = json.loads(PRODUCTS.read_bytes())["products"]
    events = []
    for series, event, control in calendar():
        t = datetime.fromtimestamp(event, timezone.utc)
        tapes, reference = [prepare(raw[str(stamp)], stamp) for stamp in (event, control)]
        info, comp = observe(tapes, event), observe(reference, control)
        row = dict(series=series, start=t.isoformat(), control_start=datetime.fromtimestamp(control, timezone.utc).isoformat(),
                   split="first" if t.month <= 6 else "second", event=info, control=comp)
        if info["direction"] is not None:
            row["event_execution"] = execute(tapes, event, info["direction"], products)
            row["control_execution"] = execute(reference, control, info["direction"], products)
        events.append(row)
    source_files = [CAPTURE, PRODUCTS, *(ROOT / p for p in ("round9-protocol.md", "round9-bls.json",
                    "round9_replay.py", "round9_collect.py", "basket_replay.py", "replay.py", "collect.py")),
                    ROOT.parents[1] / "crypto_skills" / "delta_plan.py"]
    return dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in source_files}, events=events,
                periods={name:summarize([r for r in events if r["split"] == name]) for name in ("first", "second")})


if __name__ == "__main__":
    result = run()
    (ROOT / "round9-results.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(result["periods"], indent=2))
