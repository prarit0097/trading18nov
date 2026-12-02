"""BTC/ETH peer-shock catch-up, frozen research candidate v1.

Call with matching, contiguous and completed five-minute trade candles. Only
the last 27 bars are used. The traded instrument is always the first argument.
"""
from math import isfinite, log
from statistics import median

LOOKBACK = 27
ROUND_TRIP_COST = 0.00178  # historical model: twice 5.9 bp fees + 3 bp drag


def _measure(history):
    previous = history[-LOOKBACK:-3]
    recent = history[-3:]
    ranges = []
    for bar in previous:
        high, low = bar["high"], bar["low"]
        if not 0 < low <= high or not isfinite(high):
            return None
        ranges.append(log(high / low))
    last = recent[-1]
    prices = (previous[-1]["close"], recent[-2]["close"], last["open"], last["close"])
    if not all(isfinite(p) and p > 0 for p in prices):
        return None
    for bar in recent:
        if not isfinite(bar["volume"]) or bar["volume"] <= 0:
            return None
    regular_range = median(ranges)
    if regular_range <= 0:
        return None
    return (regular_range, log(prices[3] / prices[0]), log(prices[3] / prices[1]),
            log(prices[3] / prices[2]))


def signal(history, peer_history):
    """Return 1 for long, -1 for short and 0 for no entry."""
    if min(len(history), len(peer_history)) < LOOKBACK:
        return 0
    own, peer = _measure(history), _measure(peer_history)
    if own is None or peer is None:
        return 0
    own_range, own_move, own_last, own_body = own
    peer_range, peer_move, peer_last, _ = peer
    if abs(peer_move) < 2.0 * peer_range:
        return 0
    side = 1 if peer_move > 0 else -1
    implied = abs(peer_move) * own_range / peer_range
    aligned = side * own_move
    if not 0 <= aligned <= 0.5 * implied:
        return 0
    if implied - aligned < 1.5 * ROUND_TRIP_COST:
        return 0
    if side * own_last <= 0 or side * own_body <= 0 or side * peer_last < 0:
        return 0
    return side
