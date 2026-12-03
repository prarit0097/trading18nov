"""Test unwinding of an asset's deviation from its own trailing peer response."""

from collections import Counter
from hashlib import sha256
from math import exp, fsum, isfinite, log
from pathlib import Path

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from opposite_edge import BLOCKS, feature_archive
from rolloff import archives


ROOT = Path(__file__).resolve().parent
VENUES = ("demo", "production")


def features(series, t):
    rows = []
    for clock in range(t - 3960, t - 60, 60):
        row = series.get(clock)
        if row is None or not row["volume"] or row["volume"] <= 0:
            return None
        values = [row[k] for k in ("open", "high", "low", "close")]
        if any(value is None or not isfinite(value) or value <= 0 for value in values):
            return None
        op, high, low, close = values
        if not low <= min(op, close) <= max(op, close) <= high:
            return None
        rows.append((op, close))
    assert len(rows) == 65
    returns = [log(rows[i + 4][1] / rows[i][0]) for i in range(0, len(rows), 5)]
    return returns, rows[-1][1]


def propose(t, inputs, units):
    if any(value is None for value in inputs.values()):
        return "feature_missing", None
    returns = {s: values[0] for s, values in inputs.items()}
    if abs(returns["BTCUSD"][-1]) <= .00178:
        return "btc_shock_below_hurdle", None
    detail = {}
    for coin, market in returns.items():
        peers = [fsum(returns[s][i] for s in returns if s != coin) / 3 for i in range(len(market))]
        earlier = peers[:-1]
        norm = fsum(x * x for x in earlier)
        if norm <= 0:
            return "nonpositive_response", None
        beta = fsum(a * b for a, b in zip(earlier, market[:-1], strict=True)) / norm
        if not isfinite(beta) or beta <= 0:
            return "nonpositive_response", None
        deviation = market[-1] - beta * peers[-1]
        detail[coin] = dict(beta=beta, deviation=deviation, market=market[-1], peers=peers[-1])
    if sum(x["deviation"] > 0 for x in detail.values()) != 2 or sum(x["deviation"] < 0 for x in detail.values()) != 2:
        return "relative_signs_not_balanced", None
    gross = turnover = 0.0
    directions = {}
    for coin, value in detail.items():
        current = inputs[coin][1]
        move = value["deviation"]
        side = directions[coin] = -1 if move > 0 else 1
        if abs(move) > 700:
            return "unrepresentable_scenario", None
        target = current * exp(-move)
        if not isfinite(target) or target <= 0:
            return "unrepresentable_scenario", None
        pos = units[coin]
        gross += pos * side * (target - current)
        turnover += pos * (current + target)
        value.update(close=current, projected_price=target)
    stressed_cost = turnover * .001335
    if not isfinite(gross) or not isfinite(stressed_cost):
        return "unrepresentable_scenario", None
    passes = gross > stressed_cost
    event = dict(t=t, sides=directions, detail=detail, gross=gross, cost=stressed_cost, passes=passes)
    return ("passes_room" if passes else "room_veto"), event


def same_standalone(left, right):
    rows = [(a["standalone"], b["standalone"])
            for a, b in zip(left["events"], right["events"], strict=True)
            if a["standalone"]["status"] == b["standalone"]["status"] == "modeled"]
    return dict(n=len(rows), candidate_net=fsum(a["net"] for a, _ in rows) if rows else None,
                control_net=fsum(b["net"] for _, b in rows) if rows else None)


def run():
    path = ROOT / "openlot_802_market.json.gz"
    terms = load(path)["products"]
    units = {s: 3 * float(terms["production"][s]["contract_value"]) for s in COINS}
    result = {}
    for label, day, production in BLOCKS:
        market, hashes = archives(label, production)
        source, provenance = feature_archive(production)
        start = utc_date(day)
        counts = Counter()
        signals = []
        for hour in range(start, start + 7 * 86400, 3600):
            for offset in (300, 1200, 2100):
                t = hour + offset
                input_values = {s: features(source["production", "1m", s], t) for s in COINS}
                status, event = propose(t, input_values, units)
                counts[status] += 1
                if event is not None:
                    signals.append(event)
        assert sum(counts.values()) == 504
        result[label] = dict(sources=[row for row in provenance if row["symbol"] in COINS],
                             market_hashes=hashes, counts=dict(counts), signals=signals, policies={})
        for name, events in (("registered", [e for e in signals if e["passes"]]),
                             ("without_cost_gate", signals)):
            outcomes = {}
            for venue in VENUES:
                arms = {arm: evaluate(events, terms[venue], market, venue, arm)
                        for arm in ("candidate", "reversed", "all_long")}
                outcomes[venue] = dict(arms=arms, matched={k: same_standalone(arms["candidate"], arms[k])
                                                           for k in ("reversed", "all_long")})
            result[label]["policies"][name] = outcomes
        print(label, dict(counts), flush=True)
    protocol = (ROOT / "peer_beta_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(protocol_sha256=sha256(protocol).hexdigest(), products_sha256=sha256(path.read_bytes()).hexdigest(),
                blocks=result, account_orders=0, account_pnl=None)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = run()
    path = ROOT / "peer_beta_results.json.gz"
    if parser.parse_args().write:
        seal(path, result)
    assert load(path) == result
