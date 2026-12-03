"""Audit all observed March attempts using independently fetched one-minute Delta bars."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from basket_replay import SYMBOLS, PRODUCTS, levels, FEE, DRAG
from collect import page

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "residual_newdays_results.json"
TAPE = ROOT / "residual_minute_tape.json"


def collect_clocks(clocks):
    tasks = [(s, t, t + 660, "1m") for t in clocks for s in (*SYMBOLS, *("MARK:" + s for s in SYMBOLS))]
    data = {str(t): {} for t in clocks}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for (_, t, end, _), (key, records) in zip(tasks, pool.map(page, tasks)):
            ordered = sorted(records, key=lambda r: r["time"])
            if len({r["time"] for r in ordered}) != len(ordered) or any(
                r["time"] % 60 or not t <= r["time"] < end or
                not 0 < r["low"] <= min(r["open"], r["close"]) <= max(r["open"], r["close"]) <= r["high"]
                for r in ordered
            ):
                raise ValueError("Invalid one-minute candle")
            data[str(t)][key] = ordered
    return data


def capture():
    march = json.loads(SOURCE.read_bytes())["blocks"]["march"]
    clocks = sorted(r["entry"] for r in march["baskets"] + march["unresolved"])
    data = collect_clocks(clocks)
    encoded = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    if TAPE.exists() and json.loads(TAPE.read_bytes()) != data:
        raise ValueError("Source revised, keep original tape")
    if not TAPE.exists():
        TAPE.write_bytes(encoded)


def active(row):
    return row is not None and row["volume"] > 0


def leg(clock, trade, mark, side, product, mark_trigger):
    start = trade.get(clock)
    if not active(start):
        return {"status":"missing_active_entry_minute"}
    entry = D(str(start["open"]))
    stop, target = levels(entry, D(product["tick_size"]), side)
    trigger = mark if mark_trigger else trade
    reason = "deadline"
    ambiguous = False
    for t in range(clock, clock + 600, 60):
        row = trigger.get(t)
        if row is None:
            return {"status":"missing_trigger_minute","clock":t}
        if not mark_trigger and not active(row):
            continue
        first, low, high = [D(str(row[k])) for k in ("open", "low", "high")]
        adverse, favorable = (low,high) if side > 0 else (high,low)
        touches_stop = side * (adverse - stop) <= 0
        touches_target = side * (favorable - target) >= 0
        if not (touches_stop or touches_target):
            continue
        stop_first = side * (first - stop) <= 0 or (side * (first - target) < 0 and touches_stop)
        reason = "stop" if stop_first else "target"
        ambiguous = touches_stop and touches_target and min(stop,target) < first < max(stop,target)
        if mark_trigger:
            # Only after the minute closes is the mark touch known to this model.
            exit_time = t + 60
            executable = trade.get(exit_time)
            if not active(executable):
                return {"status":"missing_next_active_minute","trigger":reason,"clock":exit_time}
            px = D(str(executable["open"]))
            if reason == "target":
                px = min(px,target) if side > 0 else max(px,target)
        else:
            exit_time = t + 60
            px = (min(first,stop) if side > 0 else max(first,stop)) if stop_first else target
        break
    else:
        exit_time = clock + 600
        last = trade.get(exit_time)
        if not active(last):
            return {"status":"missing_active_deadline","clock":exit_time}
        px = D(str(last["open"]))
    units = 3 * D(product["contract_value"])
    gross = units * side * (px-entry)
    turnover = units * (px+entry)
    return dict(status="modeled", reason=reason, entry=float(entry), exit=float(px),
                exit_evidence_clock=exit_time, ambiguous_stop_first=ambiguous,
                gross=float(gross), fee=float(turnover*FEE), drag=float(turnover*DRAG),
                net=float(gross-turnover*(FEE+DRAG)))


def score():
    raw = json.loads(TAPE.read_bytes())
    source = json.loads(SOURCE.read_bytes())["blocks"]["march"]
    products = json.loads(PRODUCTS.read_bytes())["products"]
    signs = {r["t"]:r["sides"] for r in source["observations"]}
    out = []
    for prior in source["baskets"] + source["unresolved"]:
        clock = prior["entry"]
        tapes = {s:{r["time"]:r for r in v} for s,v in raw[str(clock)].items()}
        result = {"clock":clock, "five_minute_status":prior.get("status","settled")}
        for label,mark_trigger in [("trade_trigger",False),("mark_trigger_next_open",True)]:
            legs = {s:leg(clock,tapes[s],tapes["MARK:"+s],signs[clock][s],products[s],mark_trigger)
                    for s in SYMBOLS}
            complete = all(r["status"]=="modeled" for r in legs.values())
            result[label] = dict(legs=legs, net=sum(r["net"] for r in legs.values()) if complete else None)
        out.append(result)
    return dict(input_sha256=sha256(TAPE.read_bytes()).hexdigest(), original_sha256=sha256(SOURCE.read_bytes()).hexdigest(),
                fills=0, orders=0, attempts=out)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture","score"))
    if parser.parse_args().action=="capture":
        capture()
    else:
        (ROOT/"residual_minute_results.json").write_text(json.dumps(score(),indent=2,allow_nan=False)+"\n",encoding="utf8")
