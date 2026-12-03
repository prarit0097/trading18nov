"""Exact sign enumeration for independently funded non-overlapping March mark intervals."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
import json

from collect import utc
from replay import day
from residual_newdays import ASSETS, DEFAULT, ROOT, engine
from round7_replay import deserialize, index

PATTERNS = list(product((-1, 1), repeat=4))
ALONG = (1,) * 4
ASHORT = (-1,) * 4
SEED = "delta-march-four-market-mark-endpoint-v1"


def dec(value):
    return D(str(value))


def random_pattern(t):
    # Sixteen equally sized buckets, independent of future or current prices.
    return PATTERNS[sha256(f"{SEED}:{t}".encode()).digest()[0] % 16]


def endpoint(tapes, t, products):
    movements, turn = [], D(0)
    for s in ASSETS:
        first, last = (tapes["MARK:" + s].get(w) for w in (t, t + 600))
        if first is None or last is None:
            return None
        start, end = dec(first["open"]), dec(last["open"])
        size = D(3) * dec(products[s]["contract_value"])
        movements.append(size * (end - start))
        turn += size * (start + end)
    return movements, turn * D(".00089")


def sign_pnl(movements, sides, cost):
    return sum((m * a for m, a in zip(movements, sides)), D(0)) - cost


def summarize(rows):
    counts, pnl = Counter(), defaultdict(D)
    for row in rows:
        counts["clocks"] += 1
        counts["plan_" + row["plan_status"]] += 1
        counts["feasible_pattern_offers"] += len(row["feasible"])
        if row["moves"] is None:
            counts["missing_endpoints"] += 1
            continue
        counts["priced"] += 1
        moves, cost = row["moves"]
        nets = {pat: sign_pnl(moves, pat, cost) for pat in PATTERNS}
        oracle = max(nets.values())
        assert oracle == sum(map(abs, moves)) - cost
        assert sum(nets.values()) / 16 == -cost
        scopes = [("all", PATTERNS)]
        if row["feasible"]:
            scopes.append(("feasible", row["feasible"]))
        for scope, pats in scopes:
            counts[scope + "_sample"] += 1
            ceiling = max(nets[pat] for pat in pats)
            controls = {"oracle": ceiling, "uniform_mean": sum(nets[p] for p in pats) / len(pats)}
            for name, pat in (("long", ALONG), ("short", ASHORT), ("random", row["random"])):
                if pat in pats:
                    controls[name] = nets[pat]
            counts[scope + "_positive_pattern_offers"] += sum(nets[p] > 0 for p in pats)
            counts[scope + "_priced_pattern_offers"] += len(pats)
            counts[scope + "_positive_stressed_oracle"] += ceiling > cost * D(".5")
            if row["candidate"] in pats:
                controls["candidate_on_signals"] = nets[row["candidate"]]
                controls["oracle_on_signals"] = ceiling
                controls["random_on_signals"] = nets[row["random"]] if row["random"] in pats else None
                for name, pat in (("long_on_signals", ALONG), ("short_on_signals", ASHORT)):
                    if pat in pats:
                        controls[name] = nets[pat]
            for k, v in controls.items():
                if v is None:
                    continue
                key = scope + "_" + k
                counts[key + "_n"] += 1
                counts[key + "_positive"] += v > 0
                pnl[key] += v
    return dict(counts=counts, sum_mark_net_usd={k:float(v) for k,v in pnl.items()})


def main():
    raw = deserialize(DEFAULT)
    tapes = index(raw["march"])
    env = json.loads((ROOT / "residual_newdays_enrollment.json").read_bytes())
    results = json.loads((ROOT / "residual_newdays_results.json").read_bytes())
    assert results["capture_sha256"] == sha256(DEFAULT.read_bytes()).hexdigest()
    products = json.loads(engine.PRODUCTS.read_bytes())["products"]
    enrolled = {r["t"]:tuple(r["sides"][s] for s in ASSETS) for r in results["blocks"]["march"]["observations"]}
    rows = []
    for t in range(utc("2026-03-16"), utc("2026-04-01") - 600, 300):
        if t % 3600 not in (300, 1200, 2100) or env["previous_sources_by_planned_date"]["march"][day(t)]:
            continue
        history = {s:[tapes[s].get(c) for c in range(t - 3900, t, 300)] for s in ASSETS}
        feasible = []
        if any(None in v for v in history.values()):
            status = "missing_trade_history"
        elif any(v[-1]["volume"] <= 0 for v in history.values()):
            status = "inactive_latest_trade"
        else:
            for pat in PATTERNS:
                sides = dict(zip(ASSETS, pat))
                plan = engine.plan(history, sides, t, products, engine.CASH, D(0))
                if plan is not None:
                    _, info = plan
                    assert info["margin"] <= 136.8 * .8 + 1e-8 and info["planned_loss"] <= 30
                    feasible.append(pat)
            status = "any_feasible" if feasible else "all_patterns_vetoed"
        rows.append(dict(t=t, plan_status=status, moves=endpoint(tapes, t, products),
                         feasible=feasible, random=random_pattern(t), candidate=enrolled.get(t)))
    assert len(enrolled) == sum(r["candidate"] is not None for r in rows)
    assert all(a["t"] + 600 <= b["t"] for a,b in zip(rows, rows[1:]))
    all_days = sorted({day(r["t"]) for r in rows})
    by_day = {d:summarize([r for r in rows if day(r["t"]) == d]) for d in all_days}
    overall = summarize(rows)
    for field in overall["counts"]:
        assert overall["counts"][field] == sum(r["counts"][field] for r in by_day.values())
    # Hashes commit to all 16 enumerated sign possibilities for each slot.
    receipts = [dict(t=r["t"], plan_status=r["plan_status"], feasible=[PATTERNS.index(p) for p in r["feasible"]],
                     asset_moves=[str(m) for m in r["moves"][0]] if r["moves"] else None,
                     roundtrip_cost=str(r["moves"][1]) if r["moves"] else None,
                     random_id=PATTERNS.index(r["random"]),
                     candidate_id=PATTERNS.index(r["candidate"]) if r["candidate"] is not None else None) for r in rows]
    sources = (DEFAULT, ROOT / "residual_newdays_enrollment.json", ROOT / "residual_newdays_results.json",
               ROOT / "residual_ceiling.py", ROOT / "basket_replay.py", engine.PRODUCTS, engine.PROJECT / "crypto_skills/delta_plan.py")
    out = dict(public_input_hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in sources},
               asset_order=ASSETS, patterns=PATTERNS, random_seed=SEED, offers=overall, by_day=by_day,
               clock_receipts_sha256=sha256(json.dumps(receipts,sort_keys=True,separators=(",",":")).encode()).hexdigest())
    (ROOT / "residual_ceiling_results.json").write_text(json.dumps(out, indent=2, sort_keys=True)+"\n",encoding="utf8")
    print(json.dumps(overall, indent=2))


if __name__ == "__main__":
    main()
