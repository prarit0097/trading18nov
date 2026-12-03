"""Read an agreed BTC/ETH mark and trade retest before a protected basket."""

from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from opposite_edge import ANCHORS, BLOCKS, VENUES, feature_archive
from peer_beta import same_standalone
from rolloff import archives


ROOT = Path(__file__).resolve().parent


def zones(series, t, traded):
    rows = []
    for clock in range(t - 1560, t - 60, 60):
        row = series.get(clock)
        if row is None or traded and (not row.get("volume") or row["volume"] <= 0):
            return None
        numbers = [D(str(row[key])) for key in ("open", "high", "low", "close") if row[key] is not None]
        if len(numbers) != 4 or any(not value.is_finite() or value <= 0 for value in numbers):
            return None
        opening, high, low, closing = numbers
        if not low <= min(opening, closing) <= max(opening, closing) <= high:
            return None
        rows.append((high, low, closing))
    assert len(rows) == 25
    reference = max(x[0] for x in rows[:15]), min(x[1] for x in rows[:15])
    return dict(reference=reference, breakout=rows[15:20], retest=rows[20:])


def direction(data):
    high, low = data["reference"]
    if high == low:
        return 0
    breakout, retest = data["breakout"], data["retest"]
    breakout_close = breakout[-1][2]
    if (breakout_close > high and min(row[1] for row in breakout) >= low
        and low < min(row[1] for row in retest) <= high
        and all(row[2] > high for row in retest)):
        return 1
    if (breakout_close < low and max(row[0] for row in breakout) <= high
        and low <= max(row[0] for row in retest) < high
        and all(row[2] < low for row in retest)):
        return -1
    return 0


def event(tape, t, quantities):
    values = {}
    for coin in COINS:
        trade = zones(tape["production", "1m", coin], t, True)
        mark = zones(tape["production", "1m", f"MARK:{coin}"], t, False)
        values[coin] = trade, mark
    anchors = [v for s in ANCHORS for v in values[s]]
    if any(value is None for value in anchors):
        return "anchor_path_missing", None
    votes = {direction(value) for value in anchors}
    if votes not in ({1}, {-1}):
        return "no_common_retest", None
    if any(value is None or value["reference"][0] == value["reference"][1]
           for pair in values.values() for value in pair):
        return "other_leg_path_missing_or_flat", None
    sign = votes.pop()
    detail = {}
    gross = turnover = D(0)
    for coin, (trade, mark) in values.items():
        a = (trade["retest"][-1][2] + mark["retest"][-1][2]) / 2
        if sign == 1:
            b = min(max(row[0] for row in x["breakout"]) for x in (trade, mark))
        else:
            b = max(min(row[1] for row in x["breakout"]) for x in (trade, mark))
        amount = sign * quantities[coin] * (b - a)
        gross += amount
        turnover += quantities[coin] * (a + b)
        detail[coin] = dict(start=str(a), target=str(b), gross=str(amount))
    cost = turnover * D(".001335")
    chosen = gross > cost and all(D(x["gross"]) > 0 for x in detail.values())
    return ("passes_room" if chosen else "room_veto"), dict(
        t=t, sides=dict.fromkeys(COINS, sign), gross=str(gross), cost=str(cost), detail=detail, passes=chosen,
    )


def study():
    product_file = ROOT / "openlot_802_market.json.gz"
    terms = load(product_file)["products"]
    quantities = {s: 3 * D(terms["production"][s]["contract_value"]) for s in COINS}
    output = {}
    for name, day, batch in BLOCKS:
        feature, provenance = feature_archive(batch)
        market, digests = archives(name, batch)
        start = utc_date(day)
        outcomes = Counter()
        signals = []
        for hour in range(start, start + 7 * 86400, 3600):
            for offset in (300, 1200, 2100):
                status, record = event(feature, hour + offset, quantities)
                outcomes[status] += 1
                if record is not None:
                    signals.append(record)
        assert sum(outcomes.values()) == 504
        result = output[name] = dict(counts=dict(outcomes), signals=signals, market_hashes=digests,
                                     feature_sources=provenance, variants={})
        for kind, subset in (("registered", [e for e in signals if e["passes"]]), ("no_cost_gate", signals)):
            result["variants"][kind] = {}
            for venue in VENUES:
                arms = {k: evaluate(subset, terms[venue], market, venue, k)
                        for k in ("candidate", "all_long", "reversed")}
                result["variants"][kind][venue] = dict(arms=arms, matched={
                    k: same_standalone(arms["candidate"], arms[k]) for k in ("reversed", "all_long")})
        print(name, dict(outcomes), flush=True)
    proto = (ROOT / "four_stream_retest_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(blocks=output, protocol_sha256=sha256(proto).hexdigest(),
                product_sha256=sha256(product_file.read_bytes()).hexdigest(), account_orders=0, account_pnl=None)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = study()
    artifact = ROOT / "four_stream_retest_results.json.gz"
    if parser.parse_args().write:
        seal(artifact, result)
    assert load(artifact) == result
