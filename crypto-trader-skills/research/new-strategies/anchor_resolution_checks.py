"""Independently recover causal leader signs, fee allowance and comparable clocks."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction as Q
import gzip
from hashlib import sha256
import json
from math import isclose, log
from pathlib import Path

from r6_session_transport_checks import simulation
from thin_shock_checks import STATUS


ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/seasonal-room/production")
ANCHOR = ("BTCUSD", "ETHUSD")
COINS = ANCHOR + ("SOLUSD", "XRPUSD")


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def signed_movement(view, t):
    ratios = []
    for seq in view:
        end = [seq[t-k] for k in (720, 420, 120)]
        ratios.append((end[1]/end[0], end[2]/end[1], end[2]/end[0]))
    a, b = ratios
    if (a[0]-1)*(b[0]-1) >= 0 or (a[1]-1)*(b[1]-1) <= 0:
        return None
    side = 1 if a[1] > 1 else -1
    best = 0 if (a[0] - 1)*side > 0 else 1
    gap = side * log(float(ratios[best][2] / ratios[1-best][2]))
    return ANCHOR[best], side, gap


def clocks(start, pages):
    sources = defaultdict(dict)
    for map_ in pages:
        s = map_["symbol"]
        if s.removeprefix("MARK:") not in ANCHOR:
            continue
        file = CACHE / (sha256(map_["url"].encode()).hexdigest() + ".gz")
        raw = gzip.decompress(file.read_bytes())
        assert sha256(raw).hexdigest() == map_["raw_sha256"]
        r = json.loads(raw)
        assert r["success"] and len(r["result"]) == map_["rows"]
        for bar in r["result"]:
            o, h, l, c = [Q(str(bar[k])) for k in ("open", "high", "low", "close")]
            if 0 < l <= min(o,c) <= max(o,c) <= h and (s.startswith("MARK:") or (bar.get("volume") or 0) > 0):
                assert bar["time"] not in sources[s]
                sources[s][bar["time"]] = c
    counts = Counter()
    decisions = {}
    for i in range(7*1440):
        if i % 60 not in (5,20,35):
            continue
        t = start + 60*i
        trade, mark = [[sources[prefix+s] for s in ANCHOR] for prefix in ("","MARK:")]
        required = set(range(t-960,t-60,60))
        if any(not required.issubset(view) for view in trade + mark):
            counts["feature_missing"] += 1
            continue
        results = [signed_movement(view, t) for view in (trade, mark)]
        if any(item is None for item in results):
            counts["sequence_no_match"] += 1
            continue
        x, y = results
        if x[:2] != y[:2]:
            counts["disagreed_on_leader_or_direction"] += 1
            continue
        g = min(x[2], y[2])
        if g <= 0:
            counts["no_positive_residual"] += 1
            continue
        ready = g > .00267
        counts["passed" if ready else "cost_veto"] += 1
        decisions[t] = (x[0], x[1], x[2], y[2], ready)
    return counts, decisions


def check_legs(variants, decisions, archives, terms):
    lookup = defaultdict(lambda: defaultdict(dict))
    for filename, expected in archives.items():
        p = ROOT / filename
        assert sha256(p.read_bytes()).hexdigest() == expected
        venue = "demo" if "_demo_" in filename else "production"
        for page in load(p):
            m = lookup[venue][page["symbol"]]
            for row in page["rows"]:
                assert m.setdefault(row[0], row) == row
    count = 0
    for variant, venues in variants.items():
        selected = [t for t, row in decisions.items() if variant == "ungated" or row[-1]]
        for v, section in venues.items():
            for mode, arm in section["policies"].items():
                assert [r["t"] for r in arm["events"]] == selected
                for item in arm["events"]:
                    t = item["t"]
                    direction = decisions[t][1]
                    direction = 1 if mode == "all_long" else -direction if mode == "reversed" else direction
                    status, legs = simulation(t, dict.fromkeys(COINS, direction), lookup[v], terms[v], D("136.8"), D(0))
                    got = item["standalone"]
                    assert got["status"] in STATUS[status]
                    if status != "settled":
                        continue
                    for s, (_, leg) in legs.items():
                        for k in ("entry", "exit", "fee", "drag", "gross", "net", "exit_evidence_clock"):
                            assert isclose(leg[k], got["legs"][s][k], abs_tol=1e-10)
                        count += 1
                    g, fee, d = (sum(leg[k] for _, leg in legs.values()) for k in ("gross","fee","drag"))
                    assert isclose(g - 1.5*(fee+d), got["stress"], abs_tol=1e-10)
    return count


if __name__ == "__main__":
    results = load(ROOT / "anchor_resolution_results.json.gz")
    assert results["actual_orders"] == 0 and results["actual_pnl"] is None
    protocol = (ROOT / "anchor_resolution_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    f = ROOT / "openlot_802_market.json.gz"
    assert sha256(f.read_bytes()).hexdigest() == results["terms_sha256"]
    assert sha256(protocol).hexdigest() == results["protocol_lf_sha256"]
    terms = load(f)["products"]
    seen = legs = 0
    for label, block in results["blocks"].items():
        m,d = (7,14) if label == "july" else (11,25)
        start = int(datetime(2026,m,d,tzinfo=timezone.utc).timestamp())
        counts, decisions = clocks(start, block["feature_sources"])
        assert counts == block["counts"] and counts.total() == 504
        assert list(decisions) == [item["t"] for item in block["signals"]]
        for row in block["signals"]:
            leader, sign, trade_gap, mark_gap, admitted = decisions[row["t"]]
            assert (leader, dict.fromkeys(COINS, sign), admitted) == (row["leader"], row["sides"], row["passed"])
            assert isclose(trade_gap, float(row["gap_trade"]), abs_tol=1e-14)
            assert isclose(mark_gap, float(row["gap_mark"]), abs_tol=1e-14)
        legs += check_legs(block["variants"], decisions, block["market_hashes"], terms)
        seen += counts.total()
    print(f"Reconstructed {seen} clocks and {legs} priced protection leg occurrences.")
