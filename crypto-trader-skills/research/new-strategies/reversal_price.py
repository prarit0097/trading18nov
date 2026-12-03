"""Price registered #4828 inventory reversals after their source bar closes."""

from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from basket_replay import DRAG, FEE
from grid_release import load, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from rolloff import archives


ROOT = Path(__file__).resolve().parent
PROTOCOL_SHA = "e4d3f909e115929415c8de0df3d702a024980f44857d8261b18cf965b39d842c"
ORIGINAL_SHA = "4cfcd67fe729dbb792aba49d34e4f20b96edf31a2fd2244848f64bf31cbb1d1b"
BLOCKS = {
    "july": ("2026-07-14", "seasonal_room_07_production.json.gz"),
    "november": ("2026-11-25", "seasonal_room_production.json.gz"),
}
VENUES = ("demo", "production")


def traded_open(series, clock):
    row = series.get(clock)
    if row is None or row["volume"] is None or row["volume"] < 3 or row["open"] is None:
        return None
    price = D(str(row["open"]))
    return price if price.is_finite() and price > 0 else None


def endpoint(t, symbol, anchor, tape, terms):
    observed = tape[symbol]
    entry, exit_ = (traded_open(observed, t + offset) for offset in (0, 600))
    row = dict(t=t, symbol=symbol, side=anchor["side"],
               reference=str(anchor["reference"]), entry=None if entry is None else str(entry),
               exit=None if exit_ is None else str(exit_))
    if entry is None or exit_ is None:
        reason = "entry_unpriced" if entry is None else "deadline_unpriced"
        return dict(row, status=reason)
    mark = D(str(anchor["reference"]))
    assert mark.is_finite() and mark > 0
    qty = 3 * D(str(terms[symbol]["contract_value"]))
    gross = qty * anchor["side"] * (exit_ - entry)
    reference_benefit = qty * anchor["side"] * (entry - mark)
    costs = qty * (entry + exit_) * (FEE + DRAG)
    stress = costs * D("1.5")
    return dict(row, status="priced", gross=str(gross), source_price_benefit=str(reference_benefit),
                source_price_gross=str(gross + reference_benefit), baseline_cost=str(costs),
                market_net=str(gross - costs), market_stress=str(gross - stress),
                reverse_net=str(-gross - costs), reverse_stress=str(-gross - stress))


def anchor_summary(rows):
    priced = [row for row in rows if row["status"] == "priced"]
    metrics = ("gross", "source_price_benefit", "source_price_gross", "baseline_cost", "market_net",
               "market_stress", "reverse_net", "reverse_stress")
    return dict(statuses=dict(Counter(row["status"] for row in rows)),
                stressed_wins=sum(D(row["market_stress"]) > 0 for row in priced),
                sums={m: str(sum(D(row[m]) for row in priced)) if priced else None for m in metrics})


def compare_arms(candidate, control):
    paired = [(a["standalone"], b["standalone"])
              for a, b in zip(candidate["events"], control["events"], strict=True)
              if a["standalone"]["status"] == b["standalone"]["status"] == "modeled"]
    return dict(n=len(paired),
                candidate_net=sum(a["net"] for a, _ in paired) if paired else None,
                control_net=sum(b["net"] for _, b in paired) if paired else None,
                candidate_stress=sum(a["stress"] for a, _ in paired) if paired else None,
                control_stress=sum(b["stress"] for _, b in paired) if paired else None)


def fold(label, block, products):
    day, production = BLOCKS[label]
    start = utc_date(day)
    tape, digests = archives(label, production)
    market = {v: {s: data for (venue, freq, s), data in tape.items() if venue == v and freq == "1m"}
              for v in VENUES}
    events = []
    anchors = {venue: [] for venue in VENUES}
    seen = set()
    assert sum(block["counts"].values()) == 504
    assert block["counts"].get("signal", 0) == len(block["events"])
    for record in block["events"]:
        t = record["t"]
        assert start <= t < start + 7 * 86400 and t % 3600 in (300, 1200, 2100)
        assert t not in seen and set(record["anchors"]) <= {"BTCUSD", "ETHUSD"}
        seen.add(t)
        directions = {a["side"] for a in record["anchors"].values()}
        assert directions in ({-1}, {1})
        direction = directions.pop()
        events.append(dict(t=t, sides=dict.fromkeys(COINS, direction)))
        for symbol, data in record["anchors"].items():
            for venue in VENUES:
                anchors[venue].append(endpoint(t, symbol, data, market[venue], products[venue]))
    assert [e["t"] for e in events] == sorted(seen)

    results = {}
    for venue in VENUES:
        arms = {mode: evaluate(events, products[venue], tape, venue, mode)
                for mode in ("candidate", "reversed", "all_long")}
        results[venue] = dict(anchors=anchors[venue], anchor_summary=anchor_summary(anchors[venue]),
                              arms=arms, matched_controls={mode: compare_arms(arms["candidate"], arms[mode])
                                                          for mode in ("reversed", "all_long")})
    return dict(counts=block["counts"], eligible_common_direction=len(events),
                market_hashes=digests, venues=results)


def replay(source):
    source = Path(source)
    protocol = (ROOT / "reversal_price_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(protocol).hexdigest() == PROTOCOL_SHA
    result = load(source)
    assert result["source_hashes"]["protocol"] == PROTOCOL_SHA
    assert result["source_hashes"]["original"] == ORIGINAL_SHA
    product_pack = ROOT / "openlot_802_market.json.gz"
    products = load(product_pack)["products"]
    assert set(result["blocks"]) == set(BLOCKS)
    folds = {label: fold(label, result["blocks"][label], products) for label in BLOCKS}
    return dict(blocks=folds, protocol_sha256=PROTOCOL_SHA, orders=0, account_pnl=None,
                source_sha256=sha256(source.read_bytes()).hexdigest(),
                products_sha256=sha256(product_pack.read_bytes()).hexdigest())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT / "reversal_price_source.json.gz")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = replay(args.source)
    artifact = ROOT / "reversal_price_results.json.gz"
    if args.write:
        seal(artifact, result)
    assert load(artifact) == result
    for label, block in result["blocks"].items():
        print(label, block["counts"], block["eligible_common_direction"])
        for v, row in block["venues"].items():
            print(v, row["anchor_summary"], row["arms"]["candidate"]["standalone"])
