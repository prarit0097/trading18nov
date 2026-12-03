"""Audit the two existing gated long clocks against their modeled buy limits."""

from decimal import Decimal as D

from reversal_price import ROOT, archives, load
from reversal_price_cap_check import buy_caps


def measure():
    result = load(ROOT / "tfo_release_results.json.gz")
    block = result["blocks"]["november"]
    products = load(ROOT / "openlot_802_market.json.gz")["products"]
    tape, hashes = archives("november", "seasonal_room_production.json.gz")
    assert hashes == block["archive_hashes"]
    selected = {event["t"] for event in block["events"] if event["ok"]}
    assert selected == {1795620000, 1795792800}
    output = {}
    for venue in ("demo", "production"):
        for event in block["models"]["gated"][venue]["candidate"]["events"]:
            t = event["t"]
            assert t in selected
            row = event["standalone"]
            if row["status"] != "modeled":
                output[venue, t] = dict(status=row["status"])
                continue
            caps = buy_caps(t, venue, tape, products[venue])
            failed = {}
            for symbol, leg in row["legs"].items():
                entry = D(str(leg["entry"]))
                market = tape[venue, "1m", symbol][t]
                assert market["volume"] >= 3 and entry == D(str(market["open"]))
                if entry > caps[symbol]:
                    low = D(str(market["low"]))
                    failed[symbol] = dict(open=str(entry), limit=str(caps[symbol]), low=str(low),
                                          no_cap_compatible_print=low > caps[symbol])
            output[venue, t] = dict(status="modeled", failed=failed, stress=row["stress"])
    return output


if __name__ == "__main__":
    actual = measure()
    for venue, price, cap in (("demo", "67.34", "67.3172"), ("production", "66.664", "66.6540")):
        assert actual[venue, 1795620000]["failed"] == {
            "SOLUSD": dict(open=price, limit=cap, low=price, no_cap_compatible_print=True)}
    assert actual["demo", 1795792800] == {"status": "inactive_planning_minute"}
    second = actual["production", 1795792800]
    assert second["status"] == "modeled" and not second["failed"]
    assert abs(D(str(second["stress"])) - D(".2520956535")) < D(".00000001")
    for key, record in actual.items():
        print(key, record)
