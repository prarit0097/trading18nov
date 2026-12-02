"""Frozen v1: eight-bar compression followed by volume breakout and retest.

Supply contiguous, completed five-minute candles. Use the next bar for entry;
the trade study gives each position ten minutes. Peer input is not needed.
The 17.8 bp hurdle comes from the paired historical cost model. The demo
ledger's frequent gross-to-net reversals motivated screening for room to move.
"""
from math import isfinite, log
from statistics import median

LOOKBACK = 34
ROUND_TRIP_COST = 0.00178


def signal(history, peer_history):
    """Return the direction after the retest closes, or zero."""
    if len(history) < LOOKBACK:
        return 0
    bars = history[-LOOKBACK:]
    for bar in bars:
        low, high = bar["low"], bar["high"]
        if not (0 < low <= bar["open"] <= high and low <= bar["close"] <= high
                and isfinite(high) and isfinite(bar["volume"]) and bar["volume"] > 0):
            return 0

    prior, box = bars[:24], bars[24:32]
    breakout, retest = bars[-2:]
    lower = min(bar["low"] for bar in box)
    upper = max(bar["high"] for bar in box)
    if log(upper / lower) < ROUND_TRIP_COST:
        return 0
    prior_range = median(log(bar["high"] / bar["low"]) for bar in prior)
    box_range = median(log(bar["high"] / bar["low"]) for bar in box)
    if prior_range <= 0 or box_range > 0.75 * prior_range:
        return 0
    if breakout["volume"] < 1.5 * median(bar["volume"] for bar in prior):
        return 0

    body = log(breakout["close"] / breakout["open"])
    midpoint = (lower + upper) / 2
    if body >= prior_range and breakout["close"] > upper:
        reclaim = (upper + breakout["close"]) / 2
        if midpoint <= retest["low"] <= upper and retest["close"] >= reclaim:
            return 1
    if body <= -prior_range and breakout["close"] < lower:
        reclaim = (lower + breakout["close"]) / 2
        if lower <= retest["high"] <= midpoint and retest["close"] <= reclaim:
            return -1
    return 0
