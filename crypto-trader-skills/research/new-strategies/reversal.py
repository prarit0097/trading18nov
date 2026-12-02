"""BTC/ETH isolated range rejection, frozen research hypothesis V1.

Use aligned, gap-free, fully completed five-minute BTCUSD and ETHUSD bars.
The caller enforces chronology, rejects missing bars and stale markets, enters
at the next executable price, and enforces the common ten-minute maximum hold.
The output is the direction to test on the first asset alone.

Rationale: the ledger analysis in ../workbook-analysis-2026-12-03.md found
42 gross winners turned into net losers; the 13 legacy directional rules
had zero repeat after-cost winners in their matched markets. This proposes
fading an excursion unique to one asset after costly marginal signals are
filtered using the distance to its own prior median. That distance is a
measure of potential room, not a target fill or an expected return.

The last completed bar must sweep exactly one extremum from the preceding
hour, close strictly back inside that hourly range and in the reversal half
of the signal bar. Above-median volume on the traded asset marks activity.
The peer must hold the corresponding hourly edge. A move back to the median
close must offer 35.6 bp from the signal close, twice the original directional
study's nominal round-trip fee and execution drag. No parameters were fitted.

Failure criterion: the hypothesis loses support when untouched chronological
blocks or independent demo fills fail to retain positive net expectancy under
observed costs and the project's cost stress. Sparse fills are inconclusive.
The rule combines established ingredients; independent market-wide authorship
cannot be inferred from the catalogue or the two source workbooks.
"""

from math import isfinite
from statistics import median


LOOKBACK = 12
MIN_ROOM = 35.6 / 10_000


def _valid_bar(bar):
    values = [bar.get(key) for key in ("open", "high", "low", "close", "volume")]
    if any(value is None or not isfinite(value) for value in values):
        return False
    opening, high, low, close, volume = values
    return 0 < low <= min(opening, close) <= max(opening, close) <= high and volume >= 0


def signal(history, peer_history):
    """Return +1, -1, or 0 from the two completed, time-aligned bar sequences."""
    required = LOOKBACK + 1
    if min(len(history), len(peer_history)) < required:
        return 0
    own = history[-required:]
    peer = peer_history[-required:]
    if not all(_valid_bar(bar) for bars in (own, peer) for bar in bars):
        return 0
    previous, current = own[:-1], own[-1]
    if current["volume"] <= median(bar["volume"] for bar in previous):
        return 0
    if peer[-1]["volume"] == 0:
        return 0
    lower = min(bar["low"] for bar in previous)
    upper = max(bar["high"] for bar in previous)
    close = current["close"]
    if not lower < close < upper:
        return 0
    swept_low = current["low"] < lower
    swept_high = current["high"] > upper
    if swept_low == swept_high:
        return 0
    middle = (current["high"] + current["low"]) / 2
    anchor = median(bar["close"] for bar in previous)
    if swept_low and close > middle and anchor >= close * (1 + MIN_ROOM):
        if peer[-1]["low"] >= min(bar["low"] for bar in peer[:-1]):
            return 1
    if swept_high and close < middle and anchor <= close * (1 - MIN_ROOM):
        if peer[-1]["high"] <= max(bar["high"] for bar in peer[:-1]):
            return -1
    return 0
