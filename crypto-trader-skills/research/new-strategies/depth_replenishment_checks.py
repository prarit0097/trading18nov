"""Boundary and arithmetic checks for the forward depth study."""
import itertools
import unittest
from copy import deepcopy
from decimal import Decimal

from depth_replenishment import SYMBOLS, UNITS, book, forecast, score


def row(bid_qty, ask_qty, tail_bid, tail_ask, us):
    return dict(wall_ms=us//1000+1, message=dict(ts=us, lts=us-1,
        b=[[str(100-i), str(bid_qty if i<2 else tail_bid)] for i in range(8)],
        a=[[str(101+i), str(ask_qty if i<2 else tail_ask)] for i in range(8)]))


def fixture():
    slots = {}
    for i, tag in enumerate(("first", "middle", "last", "entry", "exit")):
        q = (4, 7, 12, 12, 12)[i]
        slots[tag] = {s:row(q, 6, 4, 10, (i+1)*100000) for s in SYMBOLS}
    return slots


class ForwardStudy(unittest.TestCase):
    def test_monotone_depth_and_quote_roundtrip(self):
        slots = fixture()
        self.assertEqual(forecast(slots, True)["proposal"], dict.fromkeys(SYMBOLS,1))
        report = score(slots, True, 0, 602000)
        self.assertTrue(report["endpoint_window_finished"])
        q = sum(UNITS.values())
        expected = -q*(1+Decimal("201")*Decimal(".00089"))
        for rule in ("candidate", "long", "reverse"):
            self.assertEqual(Decimal(report["comparisons"][rule]["net_usd"]), expected)

    def test_strict_clocks_and_publication_age(self):
        r = row(20,15,4,10,100000)
        r["wall_ms"] = 99
        self.assertIsNotNone(book(r, False))
        self.assertIsNone(book(r, True))
        r["message"]["ts"] += 3000001
        self.assertIsNone(book(r, False))

    def test_ordering_and_missing_leg(self):
        for a,b in itertools.combinations(("first", "middle", "last"),2):
            slots = fixture()
            slots[b]["ETHUSD"] = deepcopy(slots[a]["ETHUSD"])
            self.assertIsNone(forecast(slots, False)["proposal"])
        slots = fixture()
        del slots["entry"]["BTCUSD"]
        self.assertIsNone(score(slots, True, 0, 602000)["comparisons"])
        self.assertEqual(score(slots, True, 5, 4), {"status":"awaiting_decision"})

    def test_shuffled_levels(self):
        r = row(20,15,4,10,100000)
        r["message"]["b"].reverse()
        self.assertIsNone(book(r, False))


if __name__ == "__main__":
    unittest.main()
