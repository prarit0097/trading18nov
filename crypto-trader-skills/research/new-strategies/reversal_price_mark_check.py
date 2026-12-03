"""Post-hoc price plausibility sensitivity on the original demo anchor endpoints."""

from decimal import Decimal as D

from reversal_price import BLOCKS, ROOT, archives, load


def compare():
    products = load(ROOT / "openlot_802_market.json.gz")["products"]["demo"]
    result = load(ROOT / "reversal_price_results.json.gz")
    checks = {}
    for label, block in result["blocks"].items():
        tapes, digests = archives(label, BLOCKS[label][1])
        assert digests == block["market_hashes"]
        rows = [row for row in block["venues"]["demo"]["anchors"] if row["status"] == "priced"]
        dislocated = []
        marked = D(0)
        for row in rows:
            symbol, t, side = row["symbol"], row["t"], row["side"]
            tape = tapes["demo", "1m", f"MARK:{symbol}"]
            first, last = (D(str(tape[t + offset]["open"])) for offset in (0, 600))
            a, b = D(row["entry"]), D(row["exit"])
            qty = D(str(products[symbol]["contract_value"])) * 3
            marked += qty * (side * (last - first) - D(".001335") * (last + first))
            if max(abs(a - first) / first, abs(b - last) / last) > D(".05"):
                dislocated.append(row)
        original = sum(D(row["market_stress"]) for row in rows)
        excluded = sum(D(row["market_stress"]) for row in dislocated)
        checks[label] = (len(rows), len(dislocated), original, original - excluded, marked)
    return checks


if __name__ == "__main__":
    actual = compare()
    assert actual == {
        "july": (29, 6, D("20.678071608"), D("-5.733126852"), D("-4.49273891985045315")),
        "november": (18, 0, D("-.6126868455"), D("-.6126868455"), D("-.92646677703502230")),
    }
    for block, values in actual.items():
        print(block, "priced, flagged, original stress, retained stress, mark-valued stress", *values)
