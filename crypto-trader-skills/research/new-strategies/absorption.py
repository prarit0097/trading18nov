"""Volume absorption after a temporary excursion from the Delta mark.

The paired workbook audit (../workbook-analysis-2026-12-03.md) found that 42
gross winners became net losers and no matched Delta directional rule stayed
profitable after costs in both windows. This hypothesis requires a large,
symbol-specific excursion on elevated volume. It waits until ordinary basis
has returned, then tests for continued buying or selling beyond the recovery.
OHLCV can show rejection of a price, but cannot identify an aggressor or prove
absorption. The mark can depend on local prices and is never a fill price.

Use the 12 preceding bars to estimate each symbol's normal close-to-mark
basis and the traded symbol's median volume. On the next bar require at
least twice that median volume and a one-sided excursion of 26.7 log bp
(the stressed round-trip friction) beyond ordinary basis. Comparing both
lows or both highs is conservative even when the extrema occur at different
times. Veto the same-side excursion on the peer. Require own closing basis
within 8.9 log bp of normal on the excursion bar. On the final bar require
both the trade close and basis to move in the recovery direction and finish
on its side of ordinary basis. The excursion measures event size, not an
expected payoff. Entry and exit follow the common subsequent-bar protocol.
"""

from math import isfinite, log
from statistics import median

LOOKBACK = 14
EXCURSION = 26.7 / 10_000
RECOVERY_BAND = 8.9 / 10_000


def _basis(bar, mark, field):
    return log(bar[field] / mark[field])


def signal(bars, marks, peer, peer_marks):
    """Return +1, -1 or 0 for the first symbol on completed five-minute bars."""
    feeds = (bars, marks, peer, peer_marks)
    if min(map(len, feeds)) < LOOKBACK:
        return 0
    bars, marks, peer, peer_marks = (feed[-LOOKBACK:] for feed in feeds)
    first = bars[0]["time"]
    for i, aligned in enumerate(zip(bars, marks, peer, peer_marks)):
        for row in aligned:
            if row["time"] != first + 300 * i:
                return 0
            low, close, high = (row[key] for key in ("low", "close", "high"))
            if not 0 < low <= close <= high or not isfinite(high):
                return 0
        for row in (aligned[0], aligned[2]):
            if row["volume"] < 0 or not isfinite(row["volume"]):
                return 0

    normal_volume = median(bar["volume"] for bar in bars[:-2])
    shock = bars[-2]
    if normal_volume <= 0 or shock["volume"] < 2 * normal_volume:
        return 0
    if min(bars[-1]["volume"], peer[-2]["volume"]) <= 0:
        return 0

    normal = median(_basis(b, m, "close") for b, m in zip(bars[:-2], marks[:-2]))
    recovered = _basis(shock, marks[-2], "close") - normal
    if abs(recovered) > RECOVERY_BAND:
        return 0
    down = _basis(shock, marks[-2], "low") - normal <= -EXCURSION
    up = _basis(shock, marks[-2], "high") - normal >= EXCURSION
    if down == up:
        return 0
    side, field = (1, "low") if down else (-1, "high")
    peer_normal = median(_basis(b, m, "close") for b, m in zip(peer[:-2], peer_marks[:-2]))
    peer_extreme = _basis(peer[-2], peer_marks[-2], field) - peer_normal
    if side * peer_extreme <= -EXCURSION:
        return 0

    latest = _basis(bars[-1], marks[-1], "close") - normal
    if side * latest <= 0 or side * (latest - recovered) <= 0:
        return 0
    return side if side * (bars[-1]["close"] - shock["close"]) > 0 else 0


if __name__ == "__main__":
    def fixture(direction):
        def flat():
            return [dict(time=i * 300, low=100., high=100., close=100., volume=10.)
                    for i in range(LOOKBACK)]

        bars, marks, peer, peer_marks = (flat() for _ in range(4))
        field = "low" if direction > 0 else "high"
        bars[-2].update({field: 100 - direction * 0.4, "volume": 20.})
        confirmed = 100 + direction * 0.1
        bars[-1].update(close=confirmed, high=max(100., confirmed), low=min(100., confirmed))
        for row in marks + peer_marks:
            row["volume"] = 0.
        return bars, marks, peer, peer_marks

    for side in (1, -1):
        streams = fixture(side)
        assert signal(*streams) == side
        assert signal(*(s[1:] for s in streams)) == 0
        for stream, idx, update in (
            (0, -2, {"volume": 19.}),
            (0, -2, {"high": 100.4, "low": 99.6}),
            (0, -2, {"close": 100. - side * 0.2}),
            (0, -1, {"close": 100.}),
            (2, -2, {"low" if side == 1 else "high": 100. - side * 0.4}),
            (3, -2, {"time": -1}),
            (0, -1, {"volume": 0.}),
        ):
            streams = fixture(side)
            streams[stream][idx].update(update)
            assert signal(*streams) == 0
