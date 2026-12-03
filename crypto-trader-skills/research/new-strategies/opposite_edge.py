"""Replay ordered breaks of both range edges on two saved Delta periods."""

from collections import Counter, defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from rolloff import archives


ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/seasonal-room/production")
BLOCKS = (
    ("july", "2026-07-14", "seasonal_room_07_production.json.gz"),
    ("november", "2026-11-25", "seasonal_room_production.json.gz"),
)
ANCHORS = ("BTCUSD", "ETHUSD")
VENUES = ("demo", "production")
COST_STRESS = D(".001335")


def feature_archive(production):
    """Recover the untrimmed public response behind each published candle pack."""
    feeds = defaultdict(dict)
    provenance = []
    fields = ("time", "open", "high", "low", "close")
    for page in load(ROOT / production):
        source = CACHE / (sha256(page["url"].encode()).hexdigest() + ".gz")
        raw = gzip.decompress(source.read_bytes())
        digest = sha256(raw).hexdigest()
        response = json.loads(raw)
        assert digest == page["response_sha256"] and response["success"] is True
        rows = response["result"]
        assert len(rows) == page["source_rows"]
        key = ("production", "1m", page["symbol"])
        current = {}
        for row in rows:
            t = row["time"]
            assert t % 60 == 0 and t not in current and t not in feeds[key]
            current[t] = row
        for stored in page["rows"]:
            row = current[stored[0]]
            assert [row[k] for k in fields] + [row.get("volume") or 0] == stored
        feeds[key].update(current)
        provenance.append(dict(symbol=page["symbol"], url=page["url"], raw_sha256=digest,
                               rows=len(rows), published_rows=len(page["rows"])))
    return feeds, provenance


def price_series(series, decision, require_volume):
    values = []
    for clock in range(decision - 1920, decision - 60, 60):
        row = series.get(clock)
        if row is None or require_volume and (row["volume"] is None or row["volume"] <= 0):
            return None
        op, high, low, close = (D(str(row[key])) for key in ("open", "high", "low", "close"))
        if not all(value.is_finite() and value > 0 for value in (op, high, low, close)):
            return None
        if not low <= min(op, close) <= max(op, close) <= high:
            return None
        values.append((high, low, close))
    assert len(values) == 31
    return values


def ordered_break(values):
    reference, watch = values[:15], values[15:]
    top = max(value[0] for value in reference)
    bottom = min(value[1] for value in reference)
    last = watch[-1][2]
    if not bottom < last < top:
        return 0
    directions = []
    for high, low, _ in watch:
        above, below = high > top, low < bottom
        if above and below:
            return 0
        sign = above - below
        if sign and (not directions or directions[-1] != sign):
            directions.append(sign)
    return directions[-1] if len(directions) == 2 else 0


def room(terms, feeds, direction):
    legs = {}
    for coin, values in feeds.items():
        trade, mark = (value[15:] for value in values)
        prior = (trade[-1][2] + mark[-1][2]) / 2
        if direction > 0:
            target = min(max(x[0] for x in trade), max(x[0] for x in mark))
        else:
            target = max(min(x[1] for x in trade), min(x[1] for x in mark))
        units = 3 * D(str(terms[coin]["contract_value"]))
        legs[coin] = dict(reference=str(prior), target=str(target),
                          gross=str(units * direction * (target - prior)),
                          stress=str(units * COST_STRESS * (prior + target)))
    gross = sum(D(leg["gross"]) for leg in legs.values())
    cost = sum(D(leg["stress"]) for leg in legs.values())
    clears = all(D(leg["gross"]) > 0 for leg in legs.values()) and gross > cost
    return dict(legs=legs, gross=str(gross), cost=str(cost), passes=clears)


def features(tape, terms, decision):
    feeds = {}
    for coin in ANCHORS:
        feeds[coin] = paths(tape, coin, decision)
    if any(value is None for pair in feeds.values() for value in pair):
        return "anchor_inputs_missing", None
    votes = {ordered_break(value) for pair in feeds.values() for value in pair}
    if votes not in ({-1}, {1}):
        return "no_common_ordered_break", None
    direction = votes.pop()
    for coin in COINS:
        if coin not in feeds:
            feeds[coin] = paths(tape, coin, decision)
    if any(value is None for pair in feeds.values() for value in pair):
        return "other_leg_inputs_missing", None
    estimate = room(terms, feeds, direction)
    return ("passes_room" if estimate["passes"] else "room_veto"), dict(
        t=decision, sides=dict.fromkeys(COINS, direction), estimate=estimate,
    )


def paths(tape, coin, decision):
    trade = price_series(tape["production", "1m", coin], decision, True)
    mark = price_series(tape["production", "1m", f"MARK:{coin}"], decision, False)
    return trade, mark


def run():
    product_pack = ROOT / "openlot_802_market.json.gz"
    terms = load(product_pack)["products"]
    result = {}
    for label, day, production in BLOCKS:
        tape, hashes = archives(label, production)
        source, provenance = feature_archive(production)
        start = utc_date(day)
        statuses = Counter()
        signals = []
        for hour in range(start, start + 7 * 86400, 3600):
            for offset in (300, 1200, 2100):
                status, event = features(source, terms["production"], hour + offset)
                statuses[status] += 1
                if event is not None:
                    signals.append(event)
        assert sum(statuses.values()) == 504
        result[label] = dict(source_hashes=hashes, feature_responses=provenance, counts=dict(statuses),
                             signals=signals, modes={})
        for name, events in (("registered", [event for event in signals if event["estimate"]["passes"]]),
                             ("ignoring_room", signals)):
            result[label]["modes"][name] = {
                venue: {arm: evaluate(events, terms[venue], tape, venue, arm)
                        for arm in ("candidate", "reversed", "all_long")}
                for venue in VENUES
            }
        print(label, dict(statuses), flush=True)
    protocol = (ROOT / "opposite_edge_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(blocks=result, account_orders=0, account_pnl=None,
                product_pack_sha256=sha256(product_pack.read_bytes()).hexdigest(),
                protocol_sha256=sha256(protocol).hexdigest())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    artifact = ROOT / "opposite_edge_results.json.gz"
    computed = run()
    if parser.parse_args().write:
        seal(artifact, computed)
    if load(artifact) != computed:
        raise SystemExit("Saved results differ from the replay")
