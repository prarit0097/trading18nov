"""Compare causal next-second decisions on the original, sealed event-clock tape."""
import argparse
from collections import Counter, deque
from decimal import Decimal
import json
from pathlib import Path

import event_clock as original
from liquidation_joint import bybit_observations, index_delta, rows

BREAK = {"connection_attempt", "connection_open", "connection_end", "invalid_ack",
         "invalid_pong", "invalid_frame"}


def bucket(t):
    return (t // 1000 + 1) * 1000


def trace(raw, start, end):
    events, _, _, _ = bybit_observations(raw)
    decoded = {e["row"]["observation_seq"] for e in events}
    history = deque()
    connection = acknowledged = warm = heartbeat = None
    decisions = []
    quality = Counter()
    pos = 0
    for clock in range(bucket(start), end + 1, 1000):
        new_items = 0
        while pos < len(raw) and raw[pos]["received_ms"] < clock:
            r = raw[pos]
            pos += 1
            t = r["received_ms"]
            if r["kind"] == "control":
                event = r["event"]
                if event == "subscribed":
                    connection = r["connection"]
                    acknowledged = heartbeat = t
                    warm = max(start, t)
                    history.clear()
                    new_items = 0
                elif event == "pong" and connection == r["connection"]:
                    if t - heartbeat > 31000:
                        warm = t
                        history.clear()
                        new_items = 0
                    heartbeat = t
                elif event in BREAK:
                    connection = acknowledged = warm = heartbeat = None
                    history.clear()
                    new_items = 0
                continue
            if r["observation_seq"] not in decoded or t <= start:
                continue
            first = r["exchange_us"] / 1000
            published = r["publish_us"] / 1000
            valid = (connection == r["connection"] and acknowledged is not None
                     and acknowledged <= first <= published <= clock
                     and first > start and clock - first <= 3000
                     and not r.get("ambiguous_repeat") and 0 <= t - heartbeat <= 31000)
            history.append((t, r["symbol"], r["source_position_side"], valid))
            quality["timely_and_valid" if valid else "invalid"] += 1
            new_items += 1
        while history and history[0][0] < clock - 60000:
            history.popleft()
        if not new_items or warm is None or clock - warm < 60000 or clock - heartbeat > 31000:
            continue
        if any(not record[3] for record in history):
            continue
        coins = sorted({record[1] for record in history})
        sides = {record[2] for record in history}
        if len(coins) >= 2 and len(sides) == 1:
            decisions.append((clock, 1 if sides == {"Buy"} else -1, coins))
    return decisions, quality


def audit(root):
    inputs = [(root / "bybit-liquidation" / original.BRUN, original.BYBIT),
              (root / "microtape" / original.DRUN, original.DELTA)]
    manifests = []
    for directory, venue in inputs:
        manifest = json.loads((directory / "status.json").read_bytes())
        if not manifest["terminal"] or manifest["source"] != venue:
            raise ValueError("Wrong venue or unfinished tape")
        manifests.append(manifest)
    public = list(rows(inputs[0][0], manifests[0], manifests[0]["chunks"]))
    if any(a["received_ms"] > b["received_ms"] for a,b in zip(public,public[1:])):
        raise ValueError("Input receipt clock moved backwards")
    proposals, quality = trace(public, original.START, original.END)
    select = [c for c in manifests[1]["chunks"]
              if int(c["file"].split(".")[0]) + 300000 > original.START]
    book = index_delta(r for r in rows(inputs[1][0], manifests[1], select)
                       if r["received_ms"] > original.START)
    products = json.loads(original.PRODUCTS.read_bytes())["products"]
    cash, used = original.CASH, Decimal(0)
    free = 0
    suspended = False
    decisions = []
    for clock, side, coins in proposals:
        if suspended or clock < free:
            result = {"status": "suspended" if suspended else "cooldown"}
        else:
            free = clock + 600000
            result = original.basket(book, clock, side, products, cash, used, True)
            if result["status"] == "settled":
                cash += Decimal(str(result["net"]))
                used += sum(max(Decimal(0), -Decimal(str(leg["net"]))) for leg in result["legs"].values())
                free = max(free, max(leg["exit_ms"] for leg in result["legs"].values()))
            elif result["status"] == "unresolved":
                suspended = True
        decisions.append(dict(result, clock_ms=clock, direction=side, coins=coins))
    settled = [r for r in decisions if r["status"] == "settled"]
    return dict(bybit_run=original.BRUN, delta_run=original.DRUN, timing=quality,
                coherent_slots=len(proposals), decisions=decisions,
                counts=Counter(r["status"] for r in decisions), settled=len(settled),
                net_usd=sum(r["net"] for r in settled) if settled else None,
                win_rate=sum(r["net"] > 0 for r in settled)/len(settled) if settled else None,
                orders=0, purpose="Retrospective timing sensitivity on the original registered period")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.root), indent=2, allow_nan=False) + "\n", encoding="utf-8")
