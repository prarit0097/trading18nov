import unittest
from book_clock_room import explain


def example(updates, received=103, at=103):
    books=[dict(updated_at=t,received=received,bid=90,ask=91,bid_size=3,ask_size=3) for t in updates]
    return explain(dict(due=100,at=at),books)


class TimeRoomTests(unittest.TestCase):
    def test_inclusive_three_second_boundary(self):
        self.assertEqual(example([100,101,102,103])["state"],"priced")

    def test_delay_after_the_last_reply(self):
        self.assertEqual(example([100]*4,103,103.1)["state"],"local_processing")

    def test_network_delay_and_nonoverlapping_publications(self):
        self.assertEqual(example([98.5,99,99,100],102,102)["state"],"delivery_or_exchange_timing")
        r=example([98.5,99,100,102],102.5,102.5)
        self.assertEqual(r["state"],"no_common_instant")
        self.assertTrue(r["span_over_three"])
        self.assertFalse(r["stale_at_due"])

    def test_identically_stale_even_at_scheduled_time(self):
        r=example([96.5]*4)
        self.assertTrue(r["stale_at_due"])
        self.assertFalse(r["span_over_three"])

    def test_late_or_inconsistent_exchange_timestamp(self):
        self.assertEqual(example([104]*4,104,104)["state"],"no_common_instant")
        self.assertEqual(example([104]*4,102,102)["state"],"clock_inconsistent")

    def test_missing_and_thin(self):
        p=dict(due=100,at=101)
        self.assertEqual(explain(p,[])["state"],"unobserved_packet")
        self.assertEqual(explain(p,[dict(bid=1,ask=2,ask_size=2,bid_size=3)]*4)["state"],"price_or_size")
