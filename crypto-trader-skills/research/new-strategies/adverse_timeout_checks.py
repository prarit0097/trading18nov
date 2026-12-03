"""Audit the adverse-timeout policy against registered prices and the original R6 portfolio model."""
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor, isclose
from pathlib import Path
import gzip
import json

from r6_session_transport_checks import simulation

ROOT = Path(__file__).resolve().parent
FEE = Fraction(59, 100000)
ALLOWANCE = Fraction(3, 10000)
START = Decimal("136.8")


def read(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()))


def exact(value):
    return Fraction(str(value))


def verify_value(left, right):
    if left is None or right is None:
        assert left is right
    else:
        assert isclose(float(left), float(right), rel_tol=1e-10, abs_tol=1e-9), (left, right)


def evaluate(clock, sides, tape, terms):
    entries = {s: exact(tape[s][clock][1]) for s in sides}
    qty = {s: 3 * exact(terms[s]["contract_value"]) for s in sides}
    limits = {}
    for s, sign in sides.items():
        unit = exact(terms[s]["tick_size"])
        ticks = entries[s] / unit
        stop = (floor if sign > 0 else ceil)(ticks * (1 - Fraction(sign, 100)))
        target = (ceil if sign > 0 else floor)(ticks * (1 + Fraction(sign, 50)))
        limits[s] = sorted((stop * unit, target * unit))

    def mark_state(minute):
        rows = {s: tape["MARK:" + s].get(minute) for s in sides}
        if any(row is None for row in rows.values()):
            return "mark_missing"
        for s, row in rows.items():
            if exact(row[3]) <= limits[s][0] or exact(row[2]) >= limits[s][1]:
                return "bracket_touched"
        return "open"

    for minute in range(clock, clock + 240, 60):
        state = mark_state(minute)
        if state != "open":
            return state, None, None
    last = {s: exact(tape["MARK:" + s][clock + 180][4]) for s in sides}
    changes = {s: qty[s] * sides[s] * (last[s] - entries[s]) for s in sides}
    cost = sum(qty[s] * (last[s] + entries[s]) for s in sides) * (FEE + ALLOWANCE) * Fraction(3, 2)
    if max(changes["BTCUSD"], changes["ETHUSD"]) >= 0 or sum(changes.values()) >= -cost:
        return "adverse_gate_failed", None, None
    activation = dict(gross=sum(changes.values()), stress_cost=cost, known_at=clock + 240)
    state = mark_state(clock + 240)
    if state == "mark_missing":
        return "delay_mark_missing", activation, None
    if state == "bracket_touched":
        return "bracket_during_delay", activation, None
    prices = {s: tape[s].get(clock + 300) for s in sides}
    if any(not row or row[5] < 3 or row[1] <= 0 for row in prices.values()):
        return "early_execution_missing", activation, None
    legs = {}
    for s, sign in sides.items():
        end = exact(prices[s][1])
        turnover = qty[s] * (entries[s] + end)
        gross = qty[s] * sign * (end - entries[s])
        legs[s] = dict(entry=entries[s], exit=end, exit_evidence_clock=clock + 300,
                       fee=FEE * turnover, drag=ALLOWANCE * turnover, gross=gross,
                       net=gross - (FEE + ALLOWANCE) * turnover)
    return "early_exit", activation, legs


def check(events, tape, terms, result, walk, original):
    cash = peak = START
    drawdown = Decimal(0)
    loss = defaultdict(Decimal)
    suspended = False
    until = 0
    statuses, decisions = Counter(), Counter()
    closed = {}
    for event, record in zip(events, result["rows"], strict=True):
        t, side = event["t"], event["sides"]
        activation = legs = None
        if walk and suspended:
            status, reason = "suspended", "account_suspended"
        elif walk and t < until:
            status, reason = "overlap", "overlap"
        else:
            status, original_legs = simulation(t, side, tape, terms, cash if walk else START,
                                               loss[(t + 19800) // 86400] if walk else Decimal(0))
            reason = "entry_declined"
            if original_legs:
                reason, activation, legs = evaluate(t, side, tape, terms)
                if reason in {"early_execution_missing", "delay_mark_missing"}:
                    status = "unknown_exit"
                elif legs:
                    status = "settled"
                elif status == "settled":
                    legs = {s: {key: exact(value) for key, value in item.items() if key != "reason"}
                            for s, (_, item) in original_legs.items()}
        assert (status, reason) == (record["status"], record["decision"])
        assert bool(activation) == bool(record.get("activation"))
        if activation:
            for key, value in activation.items():
                verify_value(value, record["activation"][key])
        statuses[status] += 1
        decisions[reason] += 1
        if status == "unknown_exit":
            suspended = True
        if legs is None:
            continue
        totals = {k: sum(row[k] for row in legs.values()) for k in ("gross", "fee", "drag", "net")}
        totals["stress"] = totals["gross"] - Fraction(3, 2) * (totals["fee"] + totals["drag"])
        for key, value in totals.items():
            verify_value(value, record["model"][key])
        closed[t] = totals
        for s, row in legs.items():
            for key in ("entry", "exit", "exit_evidence_clock", "net"):
                verify_value(row[key], record["model"]["legs"][s][key])
        if walk:
            cash += Decimal(str(float(totals["net"])))
            peak = max(peak, cash)
            drawdown = max(drawdown, peak - cash)
            until = max(int(leg["exit_evidence_clock"]) for leg in legs.values())
            for leg in legs.values():
                loss[(int(leg["exit_evidence_clock"]) + 19800) // 86400] += max(Decimal(0), -Decimal(str(float(leg["net"]))))
    summary = result["summary"]
    assert summary["statuses"] == statuses and summary["decisions"] == decisions
    assert summary["settled"] == len(closed) and summary["wins"] == sum(row["net"] > 0 for row in closed.values())
    for key in ("net", "stress", "fee", "drag", "gross"):
        verify_value(sum(row[key] for row in closed.values()) if closed else None, summary[key])
    if walk:
        verify_value(None if suspended else cash - START, summary["terminal_net"])
        verify_value(None if suspended else drawdown, summary["terminal_dd"])
        verify_value(drawdown, summary["observed_dd"])
    comparisons = {"paired": events}
    if not walk:
        comparisons.update(first=[e for e in events if e["day"] < "2026-11-26"],
                           later=[e for e in events if e["day"] >= "2026-11-26"])
    baseline = {e["t"]: r["model"] for e, r in zip(events, original, strict=True) if r["status"] == "settled"}
    for key, subset in comparisons.items():
        paired = {e["t"] for e in subset} & closed.keys() & baseline.keys()
        expected = result[key]
        assert len(paired) == expected["matched"]
        for label, table in (("left", closed), ("right", baseline)):
            assert sum(table[t]["net"] > 0 for t in paired) == expected[label + "_wins"]
            for metric in ("net", "stress"):
                verify_value(sum(table[t][metric] for t in paired) if paired else None, expected[label + "_" + metric])


def main():
    artifact = read("adverse_timeout_results.json.gz")
    for field, name in (("baseline", "r6_session_transport_results.json.gz"),
                        ("production", "r6_session_transport_inputs.json.gz"),
                        ("native", "r6_clock_history_inputs.json.gz"), ("protocol", "adverse_timeout_protocol.md")):
        content = (ROOT / name).read_bytes()
        assert sha256(content.replace(b"\r\n", b"\n") if field == "protocol" else content).hexdigest() == artifact[field + "_sha256"]
    base = read("r6_session_transport_results.json.gz")
    prod = read("r6_session_transport_inputs.json.gz")
    demo = read("r6_clock_history_inputs.json.gz")
    tape = {v: defaultdict(dict) for v in ("demo", "production")}
    for item in prod["production"]:
        tape["production"][item["symbol"]].update((r[0], r) for r in item["rows"])
    for day in demo["dates"].values():
        for symbol, rows in day["minute"].items():
            tape["demo"][symbol].update((r[0], r) for r in rows)
    events = base["signals"]
    assert len(events) == 62 and [e["t"] for e in events] == artifact["entry_clocks"]
    for venue, terms in (("demo", demo["products"]), ("production", prod["production_products"])):
        for key in ("standalone", "chronological"):
            result = artifact["venues"][venue][key]
            check(events, tape[venue], terms, result, key == "chronological", base["venues"][venue]["policies"]["candidate"][key])
            print(venue, key, result["summary"]["settled"], "priced;", result["summary"]["wins"], "wins;",
                  result["summary"]["net"], "observed net")
    assert artifact["account_pnl"] is None and artifact["orders"] == 0


if __name__ == "__main__":
    main()
