"""Replay an original two-anchor disagreement-resolution rule."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from opposite_edge import ANCHORS, BLOCKS, VENUES, feature_archive
from peer_beta import same_standalone
from rolloff import archives


ROOT = Path(__file__).resolve().parent


def sample(stream, t, traded):
    selected = []
    for k in range(t - 960, t - 60, 60):
        bar = stream.get(k)
        if bar is None or traded and (not bar.get("volume") or bar["volume"] <= 0):
            return None
        o, h, l, c = [D(str(bar[key])) for key in ("open", "high", "low", "close")]
        if not all(x.is_finite() and x > 0 for x in (o, h, l, c)):
            return None
        if not l <= min(o, c) <= max(o, c) <= h:
            return None
        if k in (t - 720, t - 420, t - 120):
            selected.append(c)
    assert len(selected) == 3
    return selected


def resolve(left, right):
    first = [(c[1] / c[0]).ln() for c in (left, right)]
    second = [(c[2] / c[1]).ln() for c in (left, right)]
    if first[0] * first[1] >= 0 or second[0] * second[1] <= 0:
        return None
    side = 1 if second[0] > 0 else -1
    leader = 0 if side * first[0] > 0 else 1
    follower = 1 - leader
    cumulative = [(c[2] / c[0]).ln() for c in (left, right)]
    room = side * (cumulative[leader] - cumulative[follower])
    return (leader, side), room


def decide(tape, t):
    anchor = [[sample(tape["production", "1m", f"{prefix}{s}"], t, not prefix)
               for s in ANCHORS] for prefix in ("", "MARK:")]
    if any(x is None for stream in anchor for x in stream):
        return "feature_missing", None
    trade, mark = [resolve(*stream) for stream in anchor]
    if trade is None or mark is None:
        return "sequence_no_match", None
    if trade[0] != mark[0]:
        return "disagreed_on_leader_or_direction", None
    room = min(trade[1], mark[1])
    if room <= 0:
        return "no_positive_residual", None
    leader, side = trade[0]
    eligible = room > D(".00267")
    return ("passed" if eligible else "cost_veto"), dict(
        t=t, leader=ANCHORS[leader], sides=dict.fromkeys(COINS, side),
        gap_trade=str(trade[1]), gap_mark=str(mark[1]), passed=eligible,
    )


def study():
    market_terms = ROOT / "openlot_802_market.json.gz"
    products = load(market_terms)["products"]
    blocks = {}
    for name, date, data in BLOCKS:
        features, source = feature_archive(data)
        market, hashes = archives(name, data)
        start = utc_date(date)
        counts = Counter()
        events = []
        for hour in range(start, start + 7 * 24 * 3600, 3600):
            for offset in (300, 1200, 2100):
                state, row = decide(features, hour + offset)
                counts[state] += 1
                if row:
                    events.append(row)
        assert counts.total() == 504
        variants = {}
        for variant, selected in (("registered", [item for item in events if item["passed"]]), ("ungated", events)):
            variants[variant] = {}
            for venue in VENUES:
                policies = {mode: evaluate(selected, products[venue], market, venue, mode)
                            for mode in ("candidate", "reversed", "all_long")}
                variants[variant][venue] = dict(
                    policies=policies,
                    matched={mode: same_standalone(policies["candidate"], policies[mode])
                             for mode in ("reversed", "all_long")},
                )
        blocks[name] = dict(counts=dict(counts), signals=events, variants=variants, feature_sources=source, market_hashes=hashes)
        print(name, dict(counts), flush=True)

    return dict(blocks=blocks, terms_sha256=sha256(market_terms.read_bytes()).hexdigest(), actual_orders=0, actual_pnl=None,
                protocol_lf_sha256=sha256((ROOT / "anchor_resolution_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = study()
    path = ROOT / "anchor_resolution_results.json.gz"
    if args.write:
        seal(path, result)
    assert load(path) == result
