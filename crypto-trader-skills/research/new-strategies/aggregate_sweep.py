"""Evaluate aggregate room with the same native depth and entry protection as the strict rule."""
from argparse import ArgumentParser
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations
import gzip
import json

from aligned_pair_checks import provider_bounds
from sweep_depletion_replay import (
    F, T, FIVE, FIX, ROOT, at, cap_budget, decide, markout, public_checks, read, tape, top,
)

REG = ROOT / "aggregate_sweep_protocol.md"
OUT = ROOT / "aggregate_sweep_results.json.gz"


def select(decision, products):
    options = []
    d = decision["legs"]
    checks = decision["ioc"]
    viable = [s for s in sorted(d) if d[s]["side"] in (-1, 1) and d[s]["room"] is not None
              and not checks[s][str(d[s]["side"])]["reasons"]]
    for group in combinations(viable, 4):
        room = [D(d[s]["room"]) for s in group]
        if sum(r > 0 for r in room) < 2 or sum(room) <= 0:
            continue
        side = {s: d[s]["side"] for s in group}
        risk = cap_budget(group, side, checks, products)
        if risk:
            options.append(dict(roster=group, sides=side, room=str(sum(room)), risk=risk))
    options.sort(key=lambda q: (-D(q["room"]), q["roster"]))
    return dict(viable=viable, feasible_count=len(options),
                flexible=options[0] if options else None,
                fixed=next((q for q in options if set(q["roster"]) == set(FIX)), None))


def endpoint(t, phases, offer, decision, products):
    if not offer:
        return dict(status="no_candidate")
    directions = offer["sides"]
    ss = offer["roster"]
    checks = public_checks(phases[t], products, decision["ioc"])
    bad = {s: checks[s][str(directions[s])]["reasons"] for s in ss
           if checks[s][str(directions[s])]["reasons"]}
    if bad:
        return dict(status="entry_veto", reasons=bad)
    for s in ss:
        interval = int(products[s]["product_specs"]["rate_exchange_interval"])
        if t // interval != (t + 600) // interval:
            return dict(status="funding_boundary")
    risk = cap_budget(ss, directions, checks, products)
    if not risk:
        return dict(status="risk_veto")
    before = {s: top(phases[t][s]) for s in ss}
    after = {s: top(phases[t+600][s]) for s in ss}
    values = markout(ss, directions, before, after, products)
    return dict(status="public_quote_diagnostic" if values else "missing_exit", risk=risk, prices=values)


def phases(t, shift, ref, rows):
    frames = {}
    for u in (t - 70, t - 10, t, t + 600):
        probe = read(F / f"probe-{u-shift}.json")
        bounds = provider_bounds(probe, ref, u, True)
        frames[u] = at(u, rows, FIVE, list(map(float, bounds)))
    return frames


def run():
    raw = F / "native.jsonl"
    source = read(F / "source.json")
    terms = read(F / "products.json")["products"]
    rows = tape(raw)
    assert source["code"] == 0
    checksum = sha256(raw.read_bytes()).hexdigest()
    pack = json.loads(gzip.decompress((ROOT / "sweep_depletion_market.json.gz").read_bytes()))
    assert checksum == pack["source_sha256"]
    results = {}
    for original in T:
        for shift in (0, 3):
            t = original+shift
            frames = phases(t, shift, source["reference"], rows)
            strict = decide(frames[t-70], frames[t-10], terms)
            flexible = select(strict, terms)
            results[t] = dict(shift=shift, candidate=flexible, strict_legs=strict["legs"],
                              strict={k: endpoint(t, frames, strict[k], strict, terms)
                                      for k in ("selected", "fixed")},
                              aggregate={k: endpoint(t, frames, flexible[k], strict, terms)
                                         for k in ("flexible", "fixed")})
    return dict(protocol=sha256(REG.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                tape_sha256=checksum, retrospective=True, account_orders=0, results=results)


if __name__ == "__main__":
    cli = ArgumentParser()
    cli.add_argument("--write", action="store_true")
    data = run()
    blob = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if cli.parse_args().write:
        OUT.write_bytes(gzip.compress(blob, mtime=0))
    assert gzip.decompress(OUT.read_bytes()) == blob
    for slot, row in data["results"].items():
        print(slot, row["candidate"]["viable"], row["candidate"]["feasible_count"],
              row["aggregate"]["flexible"]["status"])
