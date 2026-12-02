"""Round 4, frozen before scoring the November archive or prospective books.

Input is 61 consecutive one-second receipt-aligned samples. The caller checks
per-feed freshness, timestamps and instrument identity before calling signals.
Prices refer to the current best displayed executable bid and ask. Size is in
contracts. Public depth can disappear before an actual exchange fill.

The passive experiment had a near-flat gross result over 782 settled proxies
and $180.07 of modeled costs. Last-trade price extremes distorted markouts.
Here every candidate tests its projected exit bid or ask against the current
executable entry side, including 5.9 bp fees and 3 bp extra cost on both legs.
The common spread cap is 8.9 bp. The projections are hypotheses, not quotes
that will necessarily be available. All three rules can go long or short.

mark_catchup: a mark leads the midpoint over 15s. For each of three successive
samples, exiting at the mark less (plus) half its same-sample spread must pay
the costs of buying at its ask (selling at its bid).

quote_refill: the same best bid (ask) shows two displayed-size reductions to
half or less followed by a restoration to the prior size over the trailing
21s. The upper quartile of bids (lower quartile of asks) from the preceding
40s is the reference exit. A size decrease could be a cancellation or trade.

depth_breakout: the bid (ask) exceeds (undershoots) all asks (bids) in the
oldest 30s. The microprice is skewed toward the breakout on at least 4 of the
last 5 samples (signed size imbalance >=0.30). Mark confirms over 20s. Assume
one continuation of the last 20s' median-to-median midpoint drift and test the
projected exit on the bid or ask. No private orders, account state or tape.
"""
from math import isfinite
from statistics import median

LOOKBACK = 61
NAMES = ("mark_catchup", "quote_refill", "depth_breakout")
SIDE_COST = 0.00089
MAX_SPREAD = 0.00089


def _mid(row):
    return (row["bid"] + row["ask"]) / 2


def _valid(row):
    values = [row.get(key) for key in ("bid", "ask", "bid_size", "ask_size", "mark")]
    if any(value is None or not isfinite(value) or value <= 0 for value in values):
        return False
    return row["bid"] < row["ask"] and abs(row["mark"] / _mid(row) - 1) <= 0.01


def _room(row, side, exit_quote):
    entry = row["ask"] if side > 0 else row["bid"]
    return side * (exit_quote - entry) > SIDE_COST * (entry + exit_quote)


def _refills(tail, side):
    px_key, size_key = ("bid", "bid_size") if side > 0 else ("ask", "ask_size")
    price = tail[-1][px_key]
    anchor, low, count = 0.0, False, 0
    for row in tail:
        if row[px_key] != price:
            anchor, low, count = 0.0, False, 0
            continue
        size = row[size_key]
        if low:
            if size >= anchor:
                count += 1
                anchor, low = size, False
        elif size <= anchor / 2:
            low = True
        else:
            anchor = max(anchor, size)
    return count


def signals(history):
    """Return one directional entry decision per candidate."""
    out = dict.fromkeys(NAMES, 0)
    if len(history) < LOOKBACK:
        return out
    rows = history[-LOOKBACK:]
    if not all(_valid(r) for r in rows):
        return out
    last = rows[-1]
    if (min(last["bid_size"], last["ask_size"]) < 3 or
            last["ask"] - last["bid"] > _mid(last) * MAX_SPREAD):
        return out
    drift = median(_mid(r) for r in rows[-5:]) - median(_mid(r) for r in rows[-25:-20])
    for side in (1, -1):
        mk = side * (last["mark"] - rows[-16]["mark"])
        book = side * (_mid(last) - _mid(rows[-16]))
        if mk > max(0, book) and all(
            _room(r, side, r["mark"] - side * (r["ask"] - r["bid"]) / 2) for r in rows[-3:]
        ):
            out["mark_catchup"] = side

    bids = sorted(r["bid"] for r in rows[:40])
    asks = sorted(r["ask"] for r in rows[:40])
    refill_buy = _refills(rows[-21:], 1) >= 2 and _room(last, 1, bids[29])
    refill_sell = _refills(rows[-21:], -1) >= 2 and _room(last, -1, asks[9])
    if refill_buy != refill_sell:
        out["quote_refill"] = 1 if refill_buy else -1

    for side in (1, -1):
        exit_side = last["bid"] if side > 0 else last["ask"]
        old_edge = max(r["ask"] for r in rows[:30]) if side > 0 else min(r["bid"] for r in rows[:30])
        if side * (exit_side - old_edge) <= 0 or side * (last["mark"] - rows[-21]["mark"]) <= 0:
            continue
        supportive = sum(side * (r["bid_size"] - r["ask_size"]) >=
                         0.30 * (r["bid_size"] + r["ask_size"]) for r in rows[-5:])
        if supportive >= 4 and _room(last, side, exit_side + drift):
            out["depth_breakout"] = side
    return out


if __name__ == "__main__":
    def quote(mid=100., mark=None, bid_size=10., ask_size=10.):
        return dict(bid=mid-.01, ask=mid+.01, bid_size=bid_size, ask_size=ask_size,
                    mark=mid if mark is None else mark)

    flat = [quote() for _ in range(61)]
    assert signals(flat) == dict.fromkeys(NAMES, 0)
    for side in (1, -1):
        catch = flat[:-3] + [quote(mark=100.+side*.30) for _ in range(3)]
        assert signals(catch)["mark_catchup"] == side
        thin = catch[:-1] + [dict(catch[-1], bid_size=2)]
        assert signals(thin) == dict.fromkeys(NAMES, 0)
        wide = catch[:-1] + [dict(catch[-1], bid=99.8)]
        assert signals(wide) == dict.fromkeys(NAMES, 0)
        refill = [quote(100.+side*.35) for _ in range(40)] + [quote() for _ in range(21)]
        for i in (-6, -3):
            refill[i]["bid_size" if side == 1 else "ask_size"] = 4
        assert signals(refill)["quote_refill"] == side
        trend = flat[:-5] + [quote(100.+side*.4, bid_size=20 if side==1 else 5,
                                    ask_size=5 if side==1 else 20) for _ in range(5)]
        assert signals(trend)["depth_breakout"] == side
        assert signals(trend[:60]) == dict.fromkeys(NAMES, 0)
