"""Causal five-minute loss exit on the original 62 protected R6 entries."""

from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256

from account_edge_replay import units_of
from basket_lock import dollar
from basket_replay import DRAG, FEE, SYMBOLS, levels
import r6_session_transport as history


def mark_bar(tape, symbol, clock):
    row = tape[f"MARK:{symbol}"].get(clock)
    fields = ("open", "low", "high", "close")
    if row is None or any(row[key] is None for key in fields):
        return None
    opening, low, high, close = (D(str(row[key])) for key in fields)
    if not all(value.is_finite() and value > 0 for value in (opening, low, high, close)):
        return None
    return (low, high, close) if low <= min(opening, close) <= max(opening, close) <= high else None


def mark_state(tape, limits, clock):
    rows = {symbol: mark_bar(tape, symbol, clock) for symbol in SYMBOLS}
    if any(row is None for row in rows.values()):
        return "mark_missing", None
    for symbol, (low, high, _) in rows.items():
        lower, higher = sorted(limits[symbol])
        if low <= lower or high >= higher:
            return "bracket_touched", None
    return "open", {symbol: row[2] for symbol, row in rows.items()}


def assess(t, sides, tape, terms, original):
    if "model" not in original:
        return {**original, "decision": "entry_declined"}
    entry = {s: D(str(tape[s][t]["open"])) for s in SYMBOLS}
    limits = {s: levels(entry[s], D(terms[s]["tick_size"]), sides[s]) for s in SYMBOLS}
    for start in range(t, t + 240, 60):
        state, prices = mark_state(tape, limits, start)
        if state != "open":
            return {**original, "decision": state}

    quantity = units_of(terms)
    gross, fee, drag = dollar(entry, prices, sides, quantity)
    cost = (fee + drag) * D("1.5")
    adverse = {s: sides[s] * (prices[s] - entry[s]) < 0 for s in ("BTCUSD", "ETHUSD")}
    if not all(adverse.values()) or gross >= -cost:
        return {**original, "decision": "adverse_gate_failed"}

    activation = dict(known_at=t + 240, gross=str(gross), stress_cost=str(cost))
    state, _ = mark_state(tape, limits, t + 240)
    if state == "bracket_touched":
        return {**original, "decision": "bracket_during_delay", "activation": activation}
    if state == "mark_missing":
        return dict(status="unknown_exit", decision="delay_mark_missing", activation=activation)

    closing = {s: tape[s].get(t + 300) for s in SYMBOLS}
    if any(row is None or row["open"] is None or row["volume"] is None or row["volume"] < 3
           for row in closing.values()):
        return dict(status="unknown_exit", decision="early_execution_missing", activation=activation)
    exit_prices = {s: D(str(row["open"])) for s, row in closing.items()}
    if any(not px.is_finite() or px <= 0 for px in exit_prices.values()):
        return dict(status="unknown_exit", decision="early_execution_missing", activation=activation)
    gross, fee, drag = dollar(entry, exit_prices, sides, quantity)
    legs = {}
    for s in SYMBOLS:
        initial, final = entry[s], exit_prices[s]
        leg_gross = quantity[s] * sides[s] * (final - initial)
        leg_cost = quantity[s] * (initial + final) * (FEE + DRAG)
        legs[s] = dict(entry=float(initial), exit=float(final), net=float(leg_gross - leg_cost),
                       exit_evidence_clock=t + 300)
    model = dict(legs=legs, gross=float(gross), fee=float(fee), drag=float(drag),
                 net=float(gross - fee - drag), stress=float(gross - (fee + drag) * D("1.5")))
    return dict(status="settled", model=model, reserve=original["reserve"],
                decision="early_exit", activation=activation)


def adjusted_rows(events, tape, terms, walk):
    cash = peak = history.CASH
    losses = defaultdict(D)
    end = 0
    drawdown = D(0)
    suspended = False
    rows = []
    for event in events:
        t, sides = event["t"], event["sides"]
        if walk and suspended:
            row = dict(status="suspended", decision="account_suspended")
        elif walk and t < end:
            row = dict(status="overlap", decision="overlap")
        else:
            original = history.attempt(t, sides, tape, terms, cash, losses[(t + 19800) // 86400])
            row = assess(t, sides, tape, terms, original)
        rows.append(row)
        if walk and row["status"] == "unknown_exit":
            suspended = True
        if walk and row["status"] == "settled":
            model = row["model"]
            cash += D(str(model["net"]))
            peak = max(peak, cash)
            drawdown = max(drawdown, peak - cash)
            end = max(leg["exit_evidence_clock"] for leg in model["legs"].values())
            for leg in model["legs"].values():
                day = (leg["exit_evidence_clock"] + 19800) // 86400
                losses[day] += max(D(0), -D(str(leg["net"])))
    report = history.summarize(rows)
    report["decisions"] = dict(Counter(row["decision"] for row in rows))
    if walk:
        report.update(terminal_net=None if suspended else float(cash - history.CASH),
                      terminal_dd=None if suspended else float(drawdown),
                      observed_dd=float(drawdown) if report["settled"] else None)
    return rows, report


def paired(left, right):
    rows = [(a["model"], b["model"]) for a, b in zip(left, right, strict=True)
            if a["status"] == b["status"] == "settled"]
    return dict(**history.pairing(left, right),
                left_stress=sum(a["stress"] for a, _ in rows) if rows else None,
                right_stress=sum(b["stress"] for _, b in rows) if rows else None)


def study():
    events = history.signals()
    past = history.load(history.OUT)
    p, n = history.load(history.MARKET), history.load(history.NATIVE_PACK)
    assert p["native_pack_sha256"] == history.digest(history.NATIVE_PACK)
    assert p["registry_sha256"] == history.digest(history.NATIVE_OUT)
    raw = {venue: defaultdict(list) for venue in ("demo", "production")}
    for receipt in p["production"]:
        raw["production"][receipt["symbol"]].extend(receipt["rows"])
    for date in n["dates"].values():
        for s, rows in date["minute"].items():
            raw["demo"][s].extend(rows)
    protocol = (history.ROOT / "adverse_timeout_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    reports = {}
    for venue, terms in (("demo", n["products"]), ("production", p["production_products"])):
        tape = history.indexed(raw[venue])
        base = history.model(events, tape, terms, "candidate")
        report = reports[venue] = {}
        for key in ("standalone", "chronological"):
            original = past["venues"][venue]["policies"]["candidate"][key]
            assert base[key] == original
            rows, summary = adjusted_rows(events, tape, terms, key == "chronological")
            report[key] = dict(summary=summary, paired=paired(rows, original), rows=rows)
            if key == "standalone":
                first = sum(e["day"] < "2026-11-26" for e in events)
                report[key].update(first=paired(rows[:first], original[:first]),
                                   later=paired(rows[first:], original[first:]))
        print(venue, report["standalone"]["summary"]["decisions"], report["standalone"]["paired"])
    return dict(venues=reports, entry_clocks=[e["t"] for e in events], orders=0, account_pnl=None,
                protocol_sha256=sha256(protocol).hexdigest(), baseline_sha256=history.digest(history.OUT),
                production_sha256=history.digest(history.MARKET), native_sha256=history.digest(history.NATIVE_PACK))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    artifact = history.ROOT / "adverse_timeout_results.json.gz"
    result = study()
    if parser.parse_args().write:
        history.write(artifact, result)
    assert history.load(artifact) == result
