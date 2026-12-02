"""Mark-led repricing, round 2, frozen before the May–July Delta replay.

Inputs are aligned completed five-minute bars with separate trade and MARK
candles. The mark is a pricing reference. Only trade prices can be used for
entry and exit. A two-interval mark shock in the direction of the other
asset's mark proposes a trade when the local market has only partly caught up.
Centering the trade/mark discrepancy on its own pre-shock median discounts a
persistent premium. The residual must clear historical noise and stressed costs.

The fee hurdle follows stratergies.xlsx's nominal 5.9 bp commission and 3 bp
execution drag per side. In trade1.xlsx, 42 gross winners became net losers;
that evidence motivated testing a pricing discrepancy with a measurable size.
The common replay and prospective demo protocol evaluate the hypothesis. A
favorable change in mark without a tradable follow-through is a failed premise.
"""

from math import isfinite, log
from statistics import median


LOOKBACK = 14
STRESSED_ROUND_TRIP = 26.7 / 10_000


def signal(bars, marks, peer, peer_marks):
    """Return a direction on the first asset from information at signal close."""
    if min(len(bars), len(marks), len(peer_marks)) < LOOKBACK:
        return 0
    bars, marks = bars[-LOOKBACK:], marks[-LOOKBACK:]
    closes = [bar["close"] for bar in bars]
    mark_closes = [bar["close"] for bar in marks]
    other_closes = [bar["close"] for bar in peer_marks[-3:]]
    if any(x <= 0 or not isfinite(x) for x in closes + mark_closes + other_closes):
        return 0
    if any(bar["volume"] <= 0 or not isfinite(bar["volume"]) for bar in bars[-3:]):
        return 0

    first_step = log(mark_closes[-2] / mark_closes[-3])
    last_step = log(mark_closes[-1] / mark_closes[-2])
    if first_step * last_step <= 0:
        return 0
    side = 1 if first_step > 0 else -1
    if side * log(other_closes[-1] / other_closes[0]) <= 0:
        return 0
    mark_move = abs(first_step + last_step)
    trade_move = side * log(closes[-1] / closes[-3])
    if not 0 <= trade_move <= 0.5 * mark_move:
        return 0

    basis = [log(price / reference) for price, reference in zip(closes[:-2], mark_closes[:-2])]
    center = median(basis)
    noise = median(abs(value - center) for value in basis)
    gap = side * (center - log(closes[-1] / mark_closes[-1]))
    if gap <= max(STRESSED_ROUND_TRIP, 2 * noise):
        return 0
    return side
