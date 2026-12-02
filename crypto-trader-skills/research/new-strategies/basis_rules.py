"""Local premium convergence, round 2, frozen before its historical replay.

The 209-trade ledger and paired strategy audit in ../workbook-analysis-2026-12-03.md
motivated filtering for excess movement above the 17.8 bp nominal round-trip
cost. Delta's trade candles record actual prints; its MARK candles represent
the reference for unrealized P&L. A discrepancy can persist and is not itself
an executable spread. Only the traded instrument is bought or sold.

Sources: https://docs.delta.exchange/#candlesticks
https://guides.delta.exchange/delta-exchange-india-user-guide/trading-guide/fair-price-marking

The caller supplies closed, aligned 5-minute candles. Enter on a subsequent
executable quote; use the common ten-minute exit and risk checks. The peer is
unused. The combined rule is new to the experiment. No worldwide exclusivity
or likelihood of positive returns is inferred.
"""

from math import isfinite, log

LOOKBACK = 3
BASE_COST = 0.00178


def signal(bars, marks, peer, peer_marks):
    """Fade a newly opened dislocation only after the traded price turns back."""
    if min(len(bars), len(marks)) < LOOKBACK:
        return 0
    traded, fair = bars[-LOOKBACK:], marks[-LOOKBACK:]
    for bar, mark in zip(traded, fair):
        if not all(isfinite(v) and v > 0 for v in (bar["close"], bar["volume"], mark["close"])):
            return 0
        if bar.get("time") != mark.get("time"):
            return 0
    premium = [log(bar["close"] / mark["close"]) for bar, mark in zip(traded, fair)]
    neutral, opened, latest = premium
    if abs(neutral) > 0.5 * BASE_COST or abs(opened) < 2 * BASE_COST:
        return 0
    side = 1 if opened > 0 else -1
    remaining = side * latest
    if remaining < 1.5 * BASE_COST or side * (opened - latest) < 0.0001:
        return 0
    if side * (traded[-1]["close"] - traded[-2]["close"]) >= 0:
        return 0
    if abs(log(fair[-1]["close"] / fair[-2]["close"])) > 0.5 * remaining:
        return 0
    return -side


if __name__ == "__main__":
    # Symmetric synthetic scenarios at fixed mark; volumes of mark candles
    # have no trade interpretation and must not veto a legitimate reference.
    def fixture(values):
        return [dict(time=i * 300, close=c, volume=1.0) for i, c in enumerate(values)]

    reference = fixture([100., 100., 100.])
    premium = fixture([100., 100.5, 100.35])
    discount = fixture([100., 99.5, 99.65])
    assert signal(premium, reference, [], []) == -1
    assert signal(discount, reference, [], []) == 1
    assert signal(fixture([100., 100.5, 100.55]), reference, [], []) == 0
    assert signal(fixture([100., 100.5, 100.10]), reference, [], []) == 0
    assert signal(fixture([100.35, 100.5, 100.35]), reference, [], []) == 0
    inactive = fixture([100., 100.5, 100.35])
    inactive[-2]["volume"] = 0
    assert signal(inactive, reference, [], []) == 0
    shifted = fixture([100., 100., 100.])
    shifted[-1]["time"] += 300
    assert signal(premium, shifted, [], []) == 0
