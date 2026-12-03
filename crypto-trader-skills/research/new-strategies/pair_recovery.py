"""Compare paired trade/mark ratio recoveries on predeclared historical clocks."""

from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from opposite_edge import BLOCKS, VENUES, feature_archive
from peer_beta import same_standalone
from rolloff import archives


ROOT = Path(__file__).resolve().parent
PAIRS = (("ETHUSD", "BTCUSD"), ("SOLUSD", "XRPUSD"))


def closes(series, t, traded):
    prices = []
    for clock in range(t - 1260, t - 60, 60):
        row = series.get(clock)
        if row is None or traded and (not row.get("volume") or row["volume"] <= 0):
            return None
        fields = ("open", "high", "low", "close")
        if any(row[k] is None for k in fields):
            return None
        op, high, low, close = (D(str(row[k])) for k in fields)
        if not all(value.is_finite() and value > 0 for value in (op, high, low, close)):
            return None
        if not low <= min(op, close) <= max(op, close) <= high:
            return None
        prices.append(close)
    assert len(prices) == 20
    return tuple(prices[index] for index in (4, 9, 19))


def recovery(numerator, denominator):
    ratios = [(n / d).ln() for n, d in zip(numerator, denominator, strict=True)]
    first, second = ratios[1] - ratios[0], ratios[2] - ratios[1]
    if first * second >= 0:
        return None
    # Multiplication preserves the inclusive bounds without division by the first move.
    if not abs(first) <= 4 * abs(second) <= 3 * abs(first):
        return None
    sign = 1 if second > 0 else -1
    return dict(side=sign, residual=abs(first + second), first=first, second=second)


def signal(t, tape, quantities):
    closes_at = {
        s: (closes(tape["production", "1m", s], t, True),
            closes(tape["production", "1m", f"MARK:{s}"], t, False)) for s in COINS
    }
    if any(row is None for streams in closes_at.values() for row in streams):
        return "feature_missing", None
    directions = {}
    details = []
    gross = turnover = D(0)
    for lead, hedge in PAIRS:
        moves = [recovery(n, d) for n, d in zip(closes_at[lead], closes_at[hedge], strict=True)]
        if any(m is None for m in moves):
            return "pair_condition_failed", None
        trade, mark = moves
        if trade["side"] != mark["side"]:
            return "trade_mark_direction_conflict", None
        side = trade["side"]
        directions |= {lead: side, hedge: -side}
        strength = min(trade["residual"], mark["residual"])
        details.append(dict(numerator=lead, denominator=hedge,
                            trade={k: str(v) if isinstance(v, D) else v for k, v in trade.items()},
                            mark={k: str(v) if isinstance(v, D) else v for k, v in mark.items()},
                            projected_log_move=str(strength)))
        for symbol, exposure in ((lead, side), (hedge, -side)):
            first = closes_at[symbol][0][-1]
            target = first * (strength * exposure / 2).exp()
            gross += quantities[symbol] * exposure * (target - first)
            turnover += quantities[symbol] * (target + first)
    if directions[PAIRS[0][0]] == directions[PAIRS[1][0]]:
        return "same_recovery_direction", None
    cost = turnover * D(".001335")
    allow = gross > cost
    return ("passes_room" if allow else "room_veto"), dict(
        t=t, sides=directions, details=details, gross=str(gross), cost=str(cost), passes=allow,
    )


def study():
    pack = ROOT / "openlot_802_market.json.gz"
    terms = load(pack)["products"]
    quantities = {s: 3 * D(terms["production"][s]["contract_value"]) for s in COINS}
    output = {}
    for label, day, name in BLOCKS:
        feature, sources = feature_archive(name)
        market, digests = archives(label, name)
        start = utc_date(day)
        counts = Counter()
        signals = []
        for hour in range(start, start + 7 * 86400, 3600):
            for offset in (300, 1200, 2100):
                status, event = signal(hour + offset, feature, quantities)
                counts[status] += 1
                if event is not None:
                    signals.append(event)
        assert sum(counts.values()) == 504
        block = output[label] = dict(counts=dict(counts), market_hashes=digests, feature_sources=sources,
                                     signals=signals, results={})
        for name, selected in (("registered", [event for event in signals if event["passes"]]),
                               ("no_cost_gate", signals)):
            block["results"][name] = {}
            for venue in VENUES:
                arms = {mode: evaluate(selected, terms[venue], market, venue, mode)
                        for mode in ("candidate", "reversed", "all_long")}
                block["results"][name][venue] = dict(arms=arms, matched={
                    mode: same_standalone(arms["candidate"], arms[mode]) for mode in ("reversed", "all_long")})
        print(label, dict(counts), flush=True)
    protocol = (ROOT / "pair_recovery_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(blocks=output, products_sha256=sha256(pack.read_bytes()).hexdigest(),
                protocol_sha256=sha256(protocol).hexdigest(), orders=0, account_pnl=None)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = study()
    path = ROOT / "pair_recovery_results.json.gz"
    if parser.parse_args().write:
        seal(path, result)
    assert load(path) == result
