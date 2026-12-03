"""Replay peer consensus against the largest three-contract allocation."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from statistics import median
import gzip
import json
import sys

from positioning_vol import ROOT, SYMS, matching, public, source
from trend_room import standalone

SPEC = "4fd26dfed7a93b50c28262fd4d110b615396c0745a4278143a39cc52683a8e99"
PUBLISHED = ROOT / "breadth_gap_results.json.gz"
COST = Decimal(".00089")


def scaled(value):
    return Decimal(str(value))


def classify(t, tape, units):
    returns = {}
    notionals = {}
    for symbol in SYMS:
        rows = [tape[symbol].get(t - delta) for delta in (1200, 900, 600)]
        if any(row is None for row in rows):
            return {"state": "missing"}
        if min(row["volume"] for row in rows) < 3:
            return {"state": "insufficient_volume"}
        start, last = scaled(rows[0]["close"]), scaled(rows[-1]["close"])
        returns[symbol] = last / start - 1
        notionals[symbol] = last * units[symbol]
    ranked = sorted(notionals, key=notionals.get, reverse=True)
    leader, *peers = ranked
    if notionals[leader] == notionals[peers[0]]:
        return {"state": "tied_largest"}
    peer_returns = [returns[s] for s in peers]
    side = 1 if min(peer_returns) > 0 else -1 if max(peer_returns) < 0 else 0
    if not side or side * returns[leader] >= 0:
        return {"state": "no_disagreement", "largest": leader}
    projected = abs(median(peer_returns) - returns[leader]) * notionals[leader]
    cost = 2 * COST * sum(notionals.values())
    return {"state": "signal" if projected > cost else "below_cost",
            "largest": leader, "direction": side, "room": str(projected), "cost": str(cost)}


def endpoint(t, tape, units, leader, side):
    gross = cost = Decimal(0)
    for symbol in SYMS:
        first = tape[symbol].get(t)
        last = tape[symbol].get(t + 600)
        if first is None or last is None or min(first["volume"], last["volume"]) < 3:
            return None
        a, b = scaled(first["open"]), scaled(last["open"])
        move = side * units[symbol] * (b - a)
        if symbol == leader:
            leader_move = move
        gross += move
        cost += units[symbol] * (a + b) * COST
    return dict(gross=float(gross), costs=float(cost), net=float(gross-cost),
                leader_in_predicted_direction=leader_move > 0, leader_flat=leader_move == 0)


def study():
    assert public.digest(ROOT / "breadth_gap_protocol.md") == SPEC
    reg, products, units, _, venues = source()
    terms, _ = public.inputs(reg)
    meta = dict(demo=products, production={s:dict(products[s], tick_size=terms[s]["tick_size"]) for s in SYMS})
    result = dict(protocol=SPEC, demo_input=reg["original_delta"],
                  production_input=sha256(public.PACK.read_bytes()).hexdigest(), blocks={}, orders=0)
    for label, window in reg["blocks"].items():
        decisions = {}
        signals = []
        for t in range(window["first"],window["end"],300):
            if t % 3600 not in (300,1200,2100):
                continue
            decision = classify(t, venues["production"][label], units)
            decisions[t] = decision
            if decision["state"] == "signal":
                signals.append(dict(t=t, sides=dict.fromkeys(SYMS, decision["direction"])))
        block = dict(window, events=signals)
        report = dict(decisions=decisions, counts=Counter(d["state"] for d in decisions.values()), venues={})
        for venue, by_block in venues.items():
            tape = by_block[label]
            endpoints = {s["t"]:endpoint(s["t"],tape,units,decisions[s["t"]]["largest"],
                                         decisions[s["t"]]["direction"]) for s in signals}
            scores = dict(endpoints=endpoints)
            for name, simulate in (("standalone", standalone), ("account", public.simulate)):
                models = {m:simulate(block,tape,meta[venue],m) for m in ("candidate","all_long","reversed")}
                scores[name] = dict(models=models, paired={k:matching(models["candidate"],models[k])
                                                          for k in ("all_long","reversed")})
            report["venues"][venue] = scores
        result["blocks"][label] = report
    return result


if __name__ == "__main__":
    result = study()
    raw = json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if "--write" in sys.argv and not PUBLISHED.exists():
        PUBLISHED.write_bytes(gzip.compress(raw,mtime=0))
    assert gzip.decompress(PUBLISHED.read_bytes()) == raw
    for label, block in result["blocks"].items():
        print(label, block["counts"])
        for venue, scores in block["venues"].items():
            for kind in ("standalone", "account"):
                arm = scores[kind]["models"]["candidate"]
                metrics = arm["metrics"]
                print(venue, kind, arm["statuses"], {k:metrics[k] for k in
                      ("trades","wins","gross_usd","fees_usd","drag_usd","net_usd","stress_net_usd")})
