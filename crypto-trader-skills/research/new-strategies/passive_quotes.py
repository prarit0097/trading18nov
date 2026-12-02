"""Round 3 passive entry rules, frozen before reading the February–April tapes.

Use 24 completed five-minute trade candles in chronological order for each
asset. Both markets need at least 12 active prior bars and an active final
bar. These are raw one-sided limit instructions for the next eligible slot.
The caller enforces price ticks, funding schedule, margin, risk, quote expiry
and evidence of a trade through the limit. A quote never establishes a fill.

The research in source-transfer.md motivates testing entry costs explicitly.
Let c = 17.8 bp (the earlier round-trip taker cost assumption).

* peer_dip_bid: peer last close > 12 bars ago and own last close >= median
  low of active prior bars. Bid at the lower of the nearest-rank 25th
  percentile of the last eight active lows and current close * (1-c/2).
* wick_supply_offer: peer last close <= three bars ago. Among the 12 latest
  active past bars, select the largest upper wick / close weighted by volume
  divided by median volume. On ties use the most recent. Require a positive
  upper wick of at least half the median relative range of those bars. Offer
  at the higher of the upper wick's midpoint and current close * (1+c/2).
* volume_node_recoil: bin the 23 prior bars' active typical prices (HLC3)
  into 12 equal-width bins from minimum to maximum typical price. Assign each
  active candle's volume to its bin. Pick the highest-volume bin (ties lower).
  Require >= 1/6 of volume in it and |close/center-1| >= c. Below its center
  bid at close * (1-c/2), above it offer at close * (1+c/2). HLC3-volume is
  a proxy; intrabar volume at each price is unavailable from these candles.
"""
from math import isfinite
from statistics import median

LOOKBACK = 24
COST = 0.00178
NAMES = ("peer_dip_bid", "wick_supply_offer", "volume_node_recoil")


def _valid(bar):
    return (isfinite(bar["volume"]) and bar["volume"] >= 0 and isfinite(bar["high"])
            and 0 < bar["low"] <= bar["open"] <= bar["high"]
            and bar["low"] <= bar["close"] <= bar["high"])


def _upper_wick(bar):
    return bar["high"] - max(bar["open"], bar["close"])


def _volume_node(prior):
    prices = [(bar["high"] + bar["low"] + bar["close"]) / 3 for bar in prior]
    low, high = min(prices), max(prices)
    if high == low:
        return None
    width = (high - low) / 12
    masses = [0.0] * 12
    for bar, price in zip(prior, prices):
        bucket = min(11, int((price - low) / width))
        masses[bucket] += bar["volume"]
    winner = masses.index(max(masses))
    if masses[winner] * 6 < sum(masses):
        return None
    return low + (winner + 0.5) * width


def quotes(history, peer):
    """Return the three named raw quotes. Side +1 is a bid and -1 an offer."""
    result = dict.fromkeys(NAMES)
    if min(len(history), len(peer)) < LOOKBACK:
        return result
    own, other = history[-LOOKBACK:], peer[-LOOKBACK:]
    if not all(_valid(bar) for series in (own, other) for bar in series):
        return result
    if any(a.get("time") != b.get("time") for a, b in zip(own, other)):
        return result
    stamps = [bar.get("time") for bar in own]
    if any(t is not None for t in stamps):
        if None in stamps or any(b - a != 300 for a, b in zip(stamps, stamps[1:])):
            return result
    if min(own[-1]["volume"], other[-1]["volume"]) <= 0:
        return result
    prior = [bar for bar in own[:-1] if bar["volume"] > 0]
    if len(prior) < 12 or sum(b["volume"] > 0 for b in other[:-1]) < 12:
        return result
    last = own[-1]["close"]
    peer_close = other[-1]["close"]
    bid_cap, offer_floor = last * (1 - COST / 2), last * (1 + COST / 2)

    if peer_close > other[-13]["close"] and last >= median(b["low"] for b in prior):
        second_low = sorted(b["low"] for b in prior[-8:])[1]
        result["peer_dip_bid"] = (1, min(second_low, bid_cap))

    if peer_close <= other[-4]["close"]:
        recent = prior[-12:]
        typical_volume = median(b["volume"] for b in recent)
        chosen = max(reversed(recent), key=lambda b: _upper_wick(b) / b["close"]
                     * b["volume"] / typical_volume)
        wick = _upper_wick(chosen)
        spread = median((b["high"] - b["low"]) / b["close"] for b in recent)
        if wick > 0 and wick / chosen["close"] >= 0.5 * spread:
            result["wick_supply_offer"] = (-1, max(chosen["high"] - wick / 2, offer_floor))

    node = _volume_node(prior)
    if node is not None and abs(last / node - 1) >= COST:
        result["volume_node_recoil"] = (1, bid_cap) if last < node else (-1, offer_floor)
    return result


if __name__ == "__main__":
    def sample():
        return [dict(time=t * 300, open=100.0, high=100.2, low=99.9,
                     close=100.0, volume=2.0) for t in range(24)]

    bars, peer = sample(), sample()
    bars[-3].update(high=101.0, volume=10)
    bars[-1].update(close=99.0, low=98.9)
    assert quotes(bars, peer)["volume_node_recoil"] == (1, 99 * (1 - COST / 2))
    assert quotes(bars, peer)["wick_supply_offer"] == (-1, 100.5)
    bars[-1].update(close=101.0, high=101.1)
    assert quotes(bars, peer)["volume_node_recoil"] == (-1, 101 * (1 + COST / 2))
    peer[-1].update(close=100.2)
    assert quotes(bars, peer)["peer_dip_bid"] == (1, 99.9)
    assert quotes(bars, peer)["wick_supply_offer"] is None
    assert quotes(bars[:-1], peer) == dict.fromkeys(NAMES)
    bars[3]["time"] += 300
    assert quotes(bars, peer) == dict.fromkeys(NAMES)
    bars[3]["time"] -= 300
    bars[-1]["volume"] = 0
    assert quotes(bars, peer) == dict.fromkeys(NAMES)
