"""Check printed long entries against actual buy caps from the old planner."""

from decimal import Decimal as D

from openlot_802_transfer import CASH, DRAG, plan_batch
from reversal_price import BLOCKS, COINS, ROOT, archives, load


def buy_caps(t, venue, tape, terms):
    inputs = []
    for symbol in COINS:
        product = terms[symbol]
        bar = tape[venue, "1m", symbol][t - 60]
        close = D(str(bar["close"]))
        ticker = dict(product_id=product["id"], timestamp=t * 1_000_000,
                      turnover_usd=close * D(str(bar["volume"])) * D(product["contract_value"]),
                      quotes=dict(best_bid=close * (1 - DRAG), best_ask=close * (1 + DRAG)))
        inputs.append((product, ticker, dict(side=1)))
    plan = plan_batch(inputs, t, CASH, D(0), contracts=3)
    assert plan["status"] == "planned"
    assert all(row["side"] == "buy" for row in plan["entries"])
    return {row["symbol"]: D(row["limit"]) for row in plan["entries"]}


def compare():
    products = load(ROOT / "openlot_802_market.json.gz")["products"]
    source = load(ROOT / "reversal_price_source.json.gz")["blocks"]
    saved = load(ROOT / "reversal_price_results.json.gz")["blocks"]
    findings = {}
    for block, rows in saved.items():
        tape, digests = archives(block, BLOCKS[block][1])
        assert digests == rows["market_hashes"]
        directions = {e["t"]: next(iter(e["anchors"].values()))["side"] for e in source[block]["events"]}
        for venue, value in rows["venues"].items():
            long_priced = short_priced = usable = 0
            retained = D(0)
            for event in value["arms"]["candidate"]["events"]:
                row = event["standalone"]
                if row["status"] != "modeled":
                    continue
                t, side = event["t"], directions[event["t"]]
                # The original research planner reserves with buy limits even for a short simulation.
                if side < 0:
                    short_priced += 1
                    continue
                long_priced += 1
                limits = buy_caps(t, venue, tape, products[venue])
                if all(D(str(leg["entry"])) <= limits[s] for s, leg in row["legs"].items()):
                    usable += 1
                    retained += D(str(row["stress"]))
            findings[block, venue] = (usable, long_priced, short_priced, retained if usable else None)
    return findings


if __name__ == "__main__":
    results = compare()
    expected = {("july", "demo"): (0, 0, 1, None), ("november", "demo"): (0, 0, 3, None),
                ("july", "production"): (10, 10, 18, D("-15.0826868865")),
                ("november", "production"): (1, 3, 13, D("-2.3041741245"))}
    for group, (usable, long_priced, short_priced, net) in expected.items():
        actual = results[group]
        assert actual[:3] == (usable, long_priced, short_priced)
        assert actual[3] is None if net is None else abs(actual[3] - net) < D(".00000001")
        print(group, "cap-compatible long opens, priced longs, shorts without caps, retained long stress", *actual)
