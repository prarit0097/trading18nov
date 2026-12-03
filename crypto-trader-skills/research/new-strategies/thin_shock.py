"""Replay a preregistered reversal of low-turnover trade and mark impulses."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import median

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from opposite_edge import ANCHORS, BLOCKS, VENUES, feature_archive
from peer_beta import same_standalone
from rolloff import archives


ROOT = Path(__file__).resolve().parent


def measure(tape, symbol, t):
    trade = tape["production", "1m", symbol]
    mark = tape["production", "1m", f"MARK:{symbol}"]
    history = range(t - 1320, t - 60, 60)
    trades = [trade.get(clock) for clock in history]
    marks = [mark.get(clock) for clock in history]
    if any(row is None or not row.get("volume") or row["volume"] <= 0 for row in trades):
        return None
    if any(row is None for row in marks):
        return None

    def endpoints(rows):
        return [(D(str(row["open"])), D(str(row["close"]))) for row in rows]

    prices = endpoints(trades)
    marks_at = endpoints(marks)
    if not all(price.is_finite() and price > 0 for row in prices + marks_at for price in row):
        return None
    movements = [(c - o) / o for o, c in prices]
    turnover = [D(str(row["volume"])) * c for row, (_, c) in zip(trades, prices, strict=True)]
    typical_move = median(abs(v) for v in movements[:-1])
    typical_turnover = median(turnover[:-1])
    displacement = movements[-1]
    mark_open, mark_close = marks_at[-1]
    mark_displacement = (mark_close - mark_open) / mark_open
    test = (
        abs(displacement) > 2 * typical_move
        and turnover[-1] < typical_turnover
        and displacement * mark_displacement > 0
        and 2 * abs(mark_displacement) >= abs(displacement)
    )
    o, c = prices[-1]
    return {
        "shock": (1 if displacement > 0 else -1) if test else 0,
        "room": abs(o - c) > D(".001335") * (o + c),
        "trade_return": str(displacement),
        "mark_return": str(mark_displacement),
        "prior_move_median": str(typical_move),
        "turnover": str(turnover[-1]),
        "prior_turnover_median": str(typical_turnover),
    }


def study():
    terms_file = ROOT / "openlot_802_market.json.gz"
    terms = load(terms_file)["products"]
    blocks = {}
    for label, date, production in BLOCKS:
        start = utc_date(date)
        features, sources = feature_archive(production)
        prices, digests = archives(label, production)
        counts = Counter()
        offers = []
        for hour in range(start, start + 7 * 86400, 3600):
            for offset in (300, 1200, 2100):
                clock = hour + offset
                first, second = (measure(features, symbol, clock) for symbol in ANCHORS)
                if first is None or second is None:
                    counts["missing"] += 1
                elif first["shock"] == 0 or second["shock"] == 0:
                    counts["shock_rejected"] += 1
                elif first["shock"] != second["shock"]:
                    counts["opposed"] += 1
                else:
                    cleared = first["room"] and second["room"]
                    counts["ready" if cleared else "cost_veto"] += 1
                    offers.append(dict(t=clock, sides=dict.fromkeys(COINS, -first["shock"]),
                                       anchors=dict(zip(ANCHORS, (first, second), strict=True)), room=cleared))
        assert counts.total() == 504
        results = {}
        for arm, events in (("cost_checked", [x for x in offers if x["room"]]), ("no_cost_check", offers)):
            results[arm] = {}
            for venue in VENUES:
                policies = {mode: evaluate(events, terms[venue], prices, venue, mode)
                            for mode in ("candidate", "reversed", "all_long")}
                results[arm][venue] = dict(policies=policies, matched={
                    mode: same_standalone(policies["candidate"], policies[mode])
                    for mode in ("reversed", "all_long")
                })
        blocks[label] = dict(counts=dict(counts), offers=offers, results=results,
                             input_receipts=sources, market_hashes=digests)
        print(label, dict(counts), flush=True)
    return dict(blocks=blocks, market_terms=sha256(terms_file.read_bytes()).hexdigest(),
                protocol_lf_sha256=sha256((ROOT / "thin_shock_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                orders=0, account_pnl=None)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    path = ROOT / "thin_shock_results.json.gz"
    result = study()
    if args.write:
        seal(path, result)
    assert load(path) == result
