"""Round 5, indivisible 3-contract BTC/ETH/SOL/XRP basket proposals.

Each input maps the symbol to chronological, timestamped trade or mark bars.
Only completed bars lagged before the proposed execution may be supplied.
Each leg needs positive modeled room after 5.9 bp fees plus 3 bp execution
allowance at entry and exit. Combined projected gross USD must exceed 1.5
times combined costs. Current active traded closes must be within 1% of their
own marks. A projection uses historical closes, and never proves an executable
fill. The caller enforces simultaneous fresh quotes, combined margin, risk,
stops, hold limits and accounting. No proposal can omit or duplicate a leg.

common_discount: all four traded closes stay on the same side of their
respective marks over two active bars. All legs fade toward their own marks.
relative_rotation: buy both laggards and sell both leaders in 15-minute mark
returns. Project each starting mark forward by the median four-asset return.
Reject imbalanced baskets with absolute signed entry notional >35% of gross.
trend_breadth: extrapolate each asset's median of six disjoint ten-minute
mark returns; at least four returns must agree with that asset's sign and its
last five-minute mark must confirm. At least three assets share direction.
These are hypotheses about closing prices, not promised returns or hedges.
"""
from math import exp, isfinite, log
from statistics import median

LOOKBACK = 24
UNITS = {"BTCUSD": .003, "ETHUSD": .03, "SOLUSD": 3., "XRPUSD": 3.}
SYMBOLS = tuple(UNITS)
NAMES = ("common_discount", "relative_rotation", "trend_breadth")
COST_PER_SIDE = .00089


def _direction(x):
    return (x > 0) - (x < 0)


def _arrays(history, marks):
    traded, fair, active = {}, {}, {}
    clock = None
    for s in SYMBOLS:
        trade_rows, mark_rows = history.get(s, ())[-LOOKBACK:], marks.get(s, ())[-LOOKBACK:]
        if len(trade_rows) != LOOKBACK or len(mark_rows) != LOOKBACK:
            return None
        timestamps = [r.get("time") for r in trade_rows]
        if None in timestamps or any(b - a != 300 for a, b in zip(timestamps, timestamps[1:])):
            return None
        if timestamps != [r.get("time") for r in mark_rows] or (clock is not None and clock != timestamps):
            return None
        clock = timestamps
        traded[s] = [r["close"] for r in trade_rows]
        fair[s] = [r["close"] for r in mark_rows]
        active[s] = [r["volume"] for r in trade_rows]
        if (any(not isfinite(x) or x <= 0 for x in (*traded[s], *fair[s]))
                or any(not isfinite(x) or x < 0 for x in active[s])
                or active[s][-1] == 0 or abs(traded[s][-1] / fair[s][-1] - 1) > .01):
            return None
    return traded, fair, active


def _clears_costs(traded, projection, side):
    total_cost = gross = 0.0
    for s, units in UNITS.items():
        entry, exit_ref = traded[s][-1], projection[s]
        projected_gain = units * side[s] * (exit_ref - entry)
        cost = units * COST_PER_SIDE * (exit_ref + entry)
        if projected_gain <= cost:
            return False
        gross += projected_gain
        total_cost += cost
    return gross > 1.5 * total_cost


def propose(history, marks):
    """Map each rule name to None or exactly four signed order directions."""
    proposals = dict.fromkeys(NAMES)
    arrays = _arrays(history, marks)
    if arrays is None:
        return proposals
    traded, fair, active = arrays
    side = {s: _direction(fair[s][-1] - traded[s][-1]) for s in SYMBOLS}
    if len(set(side.values())) == 1 and all(active[s][-2] > 0 and
            side[s] * (fair[s][-2] - traded[s][-2]) > 0 for s in SYMBOLS):
        if _clears_costs(traded, {s: fair[s][-1] for s in SYMBOLS}, side):
            proposals["common_discount"] = side

    returns = {s: log(fair[s][-1] / fair[s][-4]) for s in SYMBOLS}
    center = median(returns.values())
    side = {s: _direction(center - returns[s]) for s in SYMBOLS}
    notional = {s: UNITS[s] * traded[s][-1] for s in SYMBOLS}
    imbalance = abs(sum(side[s] * notional[s] for s in SYMBOLS)) / sum(notional.values())
    projection = {s: fair[s][-4] * exp(center) for s in SYMBOLS}
    if (sorted(side.values()) == [-1, -1, 1, 1] and imbalance <= .35
            and _clears_costs(traded, projection, side)):
        proposals["relative_rotation"] = side

    side, projection = {}, {}
    for s, prices in fair.items():
        returns_10m = [log(prices[j + 2] / prices[j]) for j in range(-13, -1, 2)]
        impulse = median(returns_10m)
        direction = _direction(impulse)
        if (not direction or sum(direction * r > 0 for r in returns_10m) < 4
                or direction * (prices[-1] - prices[-2]) <= 0):
            return proposals
        side[s] = direction
        projection[s] = prices[-1] * exp(impulse)
    if abs(sum(side.values())) >= 2 and _clears_costs(traded, projection, side):
        proposals["trend_breadth"] = side
    return proposals


if __name__ == "__main__":
    def fixture(values):
        # Chosen so every instrument represents the same notional in this
        # synthetic test only; real proportions are recomputed at each entry.
        return {s: [dict(time=i * 300, close=100 / UNITS[s] * v, volume=10.)
                    for i, v in enumerate(series)] for s, series in values.items()}

    flat = fixture({s: [1.] * 24 for s in SYMBOLS})
    assert propose(flat, flat) == dict.fromkeys(NAMES)
    for polarity in (-1, 1):
        trades = fixture({s: [1.] * 22 + [1 - polarity * .004] * 2 for s in SYMBOLS})
        assert propose(trades, flat)["common_discount"] == dict.fromkeys(SYMBOLS, polarity)
        wash = fixture({s: [1.] * 22 + [1 - polarity * .0001] * 2 for s in SYMBOLS})
        assert propose(wash, flat)["common_discount"] is None
        temp = {s: polarity * (1 if i < 2 else -1) for i, s in enumerate(SYMBOLS)}
        varied = fixture({s: [1.] * 21 + [1 + .005 * temp[s]] * 3 for s in SYMBOLS})
        assert propose(varied, varied)["relative_rotation"] == {s: -d for s, d in temp.items()}
        trend = fixture({s: [exp(polarity * .0025 * j) for j in range(24)] for s in SYMBOLS})
        assert propose(trend, trend)["trend_breadth"] == dict.fromkeys(SYMBOLS, polarity)
    flat["XRPUSD"][-1]["volume"] = 0
    assert propose(flat, flat) == dict.fromkeys(NAMES)
