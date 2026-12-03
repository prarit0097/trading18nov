"""Reprice the original public tape's fixed neighborhoods for same-roster readiness."""
from collections import Counter
from decimal import Decimal as D
import gzip
import json
from hashlib import sha256
import sys

from aggregate_sweep_forward_audit import SOURCE, WIRE
from aggregate_sweep_forward import ROOT, SLOTS
from aligned_pair_checks import provider_bounds
from multiday_quotes_score import grade, selection
from paired_clock import arm
from paired_clock_checks import evidence_index, inspect
from roster_books_checks import verify_budget
from sweep_depletion import FIVE, at
from roster_books import blob


REPORT = ROOT / "aggregate_sweep_forward_results.json.gz"
OUT = ROOT / "multiday_roster_diagnostic.json.gz"


def read_pack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def phase(clock, rows, probes, reference):
    for probe in reversed(probes):
        try:
            lower, upper = provider_bounds(probe, reference, clock, True)
        except (AssertionError, KeyError, ValueError):
            continue
        if rows[-1]["wall_ms"] + lower <= clock * 1000:
            return None, "tape_ends_before_postclock_watermark"
        before = [row for row in rows if row["wall_ms"] + 1 + upper < clock * 1000]
        types = {c["name"] for row in before if row["message"]["type"] == "subscriptions"
                 for c in row["message"]["channels"]}
        if not {"ob_l2", "mark_price"} <= types:
            return None, "subscription_not_yet_proven"
        result = at(clock, rows, FIVE, [float(lower), float(upper)])
        for coin in result.values():
            for channel in ("books", "marks"):
                issues = coin[channel + "_errors"]
                if "age_or_clock" not in issues:
                    continue
                issues.remove("age_or_clock")
                for row in coin[channel]:
                    message = row["message"]
                    updated = message.get("lts", message["ts"])
                    if clock * 1_000_000 - updated > 3_000_000:
                        issues.append("stale_exchange_update")
                    if updated > clock * 1_000_000:
                        issues.append("future_exchange_update")
                    if message["ts"] > (row["wall_ms"] + lower) * 1000:
                        issues.append("publication_order_uncertain")
                coin[channel + "_errors"] = sorted(set(issues))
        return result, None
    return None, "no_causal_probe"


def diagnostic():
    wire = gzip.decompress(WIRE.read_bytes())
    source, published = read_pack(SOURCE), read_pack(REPORT)
    wire_sha = sha256(wire).hexdigest()
    assert published["public_feed_sha256"] == wire_sha
    rows = [json.loads(line) for line in wire.splitlines()]
    assert len(rows) == source["terminal"]["records"]
    windows = {}
    for t in SLOTS:
        observed = published["windows"][str(t)]["probes_and_frames"]
        probes = [observed[str(u)]["probe"] for u in (t - 70, t - 10, t, t + 600)]
        terms, reference = source["products"], source["reference"]
        clocks = {s + offset for s in range(t - 30, t + 31) for offset in (-10, 0, 600)}
        phases = {u: phase(u, rows, probes, reference) for u in sorted(clocks)}
        cases = []
        counts = Counter()
        for s in range(t - 30, t + 31):
            proposed, issue = phases[s - 10]
            offer = selection(proposed, terms, s) if proposed is not None else None
            # Off-grid selections are derived offline. The witness pass only exposes
            # what the same-roster gate would have measured on original source frames.
            scenario = grade("flexible", s, offer, issue, True, phases[s], phases[s + 600], terms)
            stage, status, reason = (scenario[key] for key in ("stage", "status", "reason"))
            choice = offer["flexible"] if offer else None
            counts[f"{stage}:{status}"] += 1
            counts["had_locked_roster"] += choice is not None
            counts["exit_clock_has_causal_frame"] += phases[s + 600][0] is not None
            counts["all_three_causal_frames"] += all(phases[u][0] is not None for u in (s - 10, s, s + 600))
            cases.append(dict(clock=s, status=status, stage=stage, reason=reason,
                              roster=choice["roster"] if choice else None,
                              sides=choice["sides"] if choice else None,
                              issues=scenario.get("issues"), entry_risk=scenario.get("entry_risk")))
        assert sum(v for k, v in counts.items() if ":" in k) == len(cases) == 61
        windows[str(t)] = dict(counts=dict(counts), cases=cases)
    return dict(wire_sha256=wire_sha, windows=windows, timing="retrospective nearby causal calibrations",
                prospective_witnesses=0, orders=0, actual_pnl=None)


def audit_successes(record):
    raw = [json.loads(line) for line in gzip.decompress(WIRE.read_bytes()).splitlines()]
    source, report = read_pack(SOURCE), read_pack(REPORT)
    ref, terms, index = source["reference"], source["products"], evidence_index(raw)
    checked = Counter()
    for t, window in record["windows"].items():
        probes = [f["probe"] for _, f in sorted(report["windows"][t]["probes_and_frames"].items())]
        for case in window["cases"]:
            if case["status"] != "success":
                continue
            s = case["clock"]
            roster, sides = case["roster"], case["sides"]
            caps = []
            for u in (s - 10, s, s + 600):
                for probe in reversed(probes):
                    try:
                        limits = provider_bounds(probe, ref, u, True)
                    except (AssertionError, KeyError, ValueError):
                        continue
                    break
                else:
                    raise AssertionError("Complete roster without causal clock proof")
                details = arm(raw, terms, u, probe, ref)
                inspect(details, index, terms, u, limits, checked)
                by_coin = details["per_coin"]
                for symbol in roster:
                    info = by_coin[symbol]
                    assert all(not info[channel]["issues"] for channel in ("books", "marks"))
                    direction = sides[symbol]
                    if u < s + 600:
                        assert not info["sides"][str(direction)]["reasons"]
                        continue
                    exit_side = "b" if direction > 0 else "a"
                    for seq in info["books"]["observations"]:
                        book = raw[seq]["message"]
                        bid, ask = D(book["b"][0][0]), D(book["a"][0][0])
                        tick = D(terms[symbol]["tick_size"])
                        assert 0 < bid < ask and not bid % tick and not ask % tick
                        assert ask - bid <= bid * D(".003") and D(book[exit_side][0][1]) >= 3
                if u < s + 600:
                    caps.append({q: list(map(D, by_coin[q]["sides"][str(sides[q])]["caps"]))
                                 for q in roster})
            budgets = [verify_budget(roster, sides, cap, terms) for cap in caps]
            assert all(budgets)
            assert case["entry_risk"] == {k: max(b[k] for b in budgets) for k in budgets[0]}
            for symbol in roster:
                direction = sides[symbol]
                assert max(direction * x for x in caps[1][symbol]) <= min(direction * x for x in caps[0][symbol])
                interval = int(terms[symbol]["product_specs"]["rate_exchange_interval"])
                assert s % interval and s // interval == (s + 600) // interval
            checked["complete_rosters"] += 1
    return dict(checked)


if __name__ == "__main__":
    result = diagnostic()
    print("Independent checks", audit_successes(result))
    payload = blob(result)
    if "--write" in sys.argv:
        with OUT.open("xb") as handle:
            handle.write(gzip.compress(payload, mtime=0))
    assert gzip.decompress(OUT.read_bytes()) == payload
    print(json.dumps({t: w["counts"] for t, w in result["windows"].items()}, indent=2))
