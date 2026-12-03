"""Edge checks for matched-local-clock transport observations."""
import unittest
from types import SimpleNamespace

from book_transport_audit import AGE, fields, native

S = "BTCUSD"
DECISION = 10_000_999


def quote(receipt, exchange=None, publish=None, bid="100", ask="101", depth=3):
    return receipt, exchange or receipt - 500, publish or receipt - 100, True, bid, depth, ask, depth


def tape(rows, gaps=()):
    return SimpleNamespace(books={S: rows}, book_times={S: [v[0] for v in rows]},
                           coverage=lambda *args: list(gaps))


class MatchedChecks(unittest.TestCase):
    def test_future_receipt_never_replaces_last_predecision_book(self):
        before = quote(DECISION - 2000)
        after = quote(DECISION + 4000, bid="200", ask="201")
        result = native(tape([before, after]), S, DECISION)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["exchange_age_ms"], 2.5)

    def test_same_millisecond_and_gap_are_unobservable(self):
        for t in (tape([quote(10_000_000)]), tape([quote(DECISION-4000)], ["right_censored"])):
            self.assertIsNone(native(t, S, DECISION)["eligible"])
        ts = DECISION - 4000
        self.assertIsNone(native(tape([quote(ts), quote(ts, bid="99")]), S, DECISION)["eligible"])

    def test_depth_clock_order_and_threshold_are_required(self):
        ok = fields(DECISION - AGE, DECISION, DECISION - 50, 100, 101, 3, 3, DECISION)
        self.assertTrue(ok["eligible"])
        for e,r,p,b,a,bs,az in [
            (DECISION - AGE - 1, DECISION, DECISION, 100, 101, 3, 3),
            (DECISION - 100, DECISION - 100, DECISION, 100, 101, 3, 3),
            (DECISION - 100, DECISION, DECISION - 200, 100, 101, 3, 3),
            (DECISION, DECISION, DECISION, 100, 101, 3, 2),
            (DECISION, DECISION, DECISION, 100, 100, 3, 3),
        ]:
            self.assertFalse(fields(e,r,p,b,a,bs,az,DECISION)["eligible"])


if __name__ == "__main__":
    unittest.main()
