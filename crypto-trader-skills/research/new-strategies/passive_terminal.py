"""Audit v1/v2 public R3 placements against two independently sealed print/book archives."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
import json
import sqlite3

from passive_print_audit import Archive, evidence

ROOT = Path(__file__).resolve().parent
DEFAULT = Path("F:/Trade-research-scratch/triad-forward")
RULES = ("peer_dip_bid", "wick_supply_offer", "volume_node_recoil")
SYMS = {"BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def decisions(root):
    spec = spec_from_file_location("terminal_funnel", ROOT / "forward-funnel.py")
    funnel = module_from_spec(spec)
    spec.loader.exec_module(funnel)
    retained, versions, seen = {}, {}, Counter()
    for ver in ("v1", "v2"):
        path = root / "round3" / ("passive-forward-" + ver + ".sqlite")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            data = db.execute("SELECT o.slot,o.payload,p.payload FROM observations o "
                              "LEFT JOIN placements p ON p.slot=o.slot ORDER BY o.slot").fetchall()
            ident = json.loads(db.execute("SELECT identity FROM metadata WHERE id=1").fetchone()[0])
            assert ident["venue"] == funnel.VENUE and ident["version"] == "round3-passive-forward-" + ver
            assert ident["hashes"]["passive_quotes"] == funnel.source_hash(funnel.passive_quotes.__file__)
            assert ident["hashes"]["passive_replay"] == funnel.source_hash(funnel.passive_replay.__file__)
            h = sha256()
            for t, d, p in data:
                h.update(f"{t}/{d}/{p}\n".encode())
                decision = json.loads(d)
                placed = json.loads(p) if p is not None else None
                assert decision["slot"] == t
                if t in retained:
                    assert retained[t][1:3] == (decision, placed), "Conflicting same-clock observation"
                    seen["identical_duplicate_observer_clocks"] += 1
                    continue
                retained[t] = (ver, decision, placed, funnel.analyze_r3(t, decision, placed))
            versions[ver] = dict(clocks=len(data), row_digest=h.hexdigest(), identity=ident["version"])
    return retained, versions, seen


def join(archives, symbol, prop, received, expires):
    audited = [(ar.run, evidence(ar, symbol, prop, received, expires)) for ar in archives]
    complete = [(n, row) for n, row in audited if row["coverage"] == ["observed"]]
    # Do not add volume from overlapping observers or infer coverage across a gap.
    if not complete:
        return dict(result="unknown", reasons={n:r["coverage"] for n, r in audited})
    expected = {(r["matching_prints"], r["observed_contracts"], r["threshold_exchange_us"]) for _, r in complete}
    if len(expected) != 1:
        return dict(result="unknown", reasons={"overlap":["conflicting_complete_receipts"]})
    first = complete[0][1]
    result = dict(result="through" if first["three_contract_observation"] else "below_three",
                  archives=[n for n,_ in complete], matching_prints=first["matching_prints"],
                  observed_contracts=first["observed_contracts"], threshold_exchange_us=first["threshold_exchange_us"])
    if first.get("deadline_book") is not None:
        result["deadline_book"] = first["deadline_book"]
    return result


def main(root):
    retained, sources, duplicate = decisions(root)
    archives = []
    tape = {}
    for directory in sorted((root / "microtape").glob("run-*")):
        health = json.loads((directory / "status.json").read_bytes())
        assert health["terminal"] == "duration_reached"
        ar = Archive(directory)
        archives.append(ar)
        tape[directory.name] = dict(terminal=health["terminal"], finalized_chunks=len(ar.chunks),
                                    first_receipt_us=ar.ranges[0][0], last_receipt_us=ar.ranges[-1][1],
                                    manifest_sha256=digest(directory / "status.json"), chunk_hashes=ar.chunks)
    assert len(archives) == 2
    windows, samples, rules = [], [], {k:Counter() for k in RULES}
    per_version = defaultdict(Counter)
    for t, (ver, decision, placement, review) in sorted(retained.items()):
        for name in RULES:
            state = rules[name]
            gate = review["rules"][name]
            state["clocks"] += 1
            state["four_raw"] += int(gate["raw_four"])
            state["four_decision_price_risk_book"] += int(gate["decision_fresh_and_resting_four"])
            observed = bool(decision["fresh"] and placement and placement["status"] == "observed")
            syms = placement["eligible"].get(name, []) if observed else []
            full = set(syms) == SYMS
            assert full == bool(placement and name in placement.get("four_resting_quotes", []))
            state["four_placement"] += int(full)
            state["both_stages"] += int(bool(gate["both_stages"]))
            legs = {}
            for s in syms:
                prop = decision["proposals"][name][s]
                used = placement["books"][s]["received_at"]
                item = dict(slot=t, observer=ver, rule=name, symbol=s, side=prop["side"], limit=prop["limit"],
                            activation_us=int(Decimal(str(used)) * 1000000),
                            expiry_us=(t + 120) * 1000000, **join(archives, s, prop, used, t + 120))
                windows.append(item)
                legs[s] = item
                state[item["result"]] += 1
                per_version[ver][item["result"]] += 1
            if full:
                statuses = [item["result"] for item in legs.values()]
                verdict = ("all_four_through" if all(k == "through" for k in statuses) else
                           "observed_leg_below_three" if "below_three" in statuses else "unknown")
                state["four_" + verdict] += 1
                samples.append(dict(slot=t, rule=name, observer=ver, both_stages=bool(gate["both_stages"]),
                                    verdict=verdict, by_asset={s:item["result"] for s,item in legs.items()},
                                    all_deadline_quotes=(all(item.get("deadline_book",{}).get("coverage")==["observed"]
                                    and item["deadline_book"]["enough_displayed_for_three"] for item in legs.values())
                                    if verdict=="all_four_through" else None)))
    assert len(windows) == len({(r["slot"],r["symbol"],r["rule"]) for r in windows})
    physical = defaultdict(set)
    for r in windows:
        physical[(r["slot"],r["symbol"],r["side"],r["limit"],r["activation_us"],r["expiry_us"])].add(r["result"])
    assert all(len(v)==1 for v in physical.values())
    allcounts = Counter(r["result"] for r in windows)
    pc = Counter(next(iter(v)) for v in physical.values())
    files = [Path(__file__), ROOT / "passive_print_audit.py", ROOT / "forward-funnel.py"]
    out = dict(source_hashes={p.name:digest(p) for p in files}, tape=tape, observers=sources, duplicates=duplicate,
               clocks=len(retained), totals=allcounts, distinct_physical_quotes=pc, per_rule=rules, per_observer=per_version,
               four_leg_placement_samples=samples, windows=windows)
    target = ROOT / "passive_terminal_results.json"
    target.write_text(json.dumps(out,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(json.dumps({k:out[k] for k in ("clocks","totals","distinct_physical_quotes","per_rule","per_observer",
                                        "four_leg_placement_samples")},indent=2))


if __name__ == "__main__":
    args = ArgumentParser()
    args.add_argument("--root",type=Path,default=DEFAULT)
    main(args.parse_args().root)
