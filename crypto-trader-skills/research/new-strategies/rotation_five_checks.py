"""Exercise the pass path, fixed-vs-ranked difference, fresh depth and missing DOGE book."""
from copy import deepcopy
import json
import unittest

from rotation_five import ALL, SOURCE, evaluate


class RotationChecks(unittest.TestCase):
    def setUp(self):
        self.slot = 3600*10000 + 1200
        self.terms = json.loads(SOURCE.read_bytes())["current_products"]
        self.hist = {}
        self.books = {}
        for i,(s,price) in enumerate(zip(ALL,(50_000,1_000,30,1,.10))):
            volume = int(100_000*(i+1)/(price*float(self.terms[s]["contract_value"])))
            self.hist[s] = [dict(time=t,open=price,high=price,low=price,close=price,volume=volume)
                            for t in range(self.slot-7200,self.slot,300)]
            tick = float(self.terms[s]["tick_size"])
            self.books[s] = dict(bid=price,ask=price+tick,bid_contracts=5,ask_contracts=5,
                                 exchange_at=self.slot+1,received_at=self.slot+2)

    def run_it(self, books=None):
        return evaluate(self.slot,self.slot+2,self.hist,self.books if books is None else books,self.terms)

    def test_eligible_coin_is_selected_before_observing_unknown_or_stale_book(self):
        both = self.run_it()
        self.assertEqual(both["rotation_status"],"passed")
        self.assertEqual(both["fixed_status"],"passed")
        self.assertEqual(both["selected"], sorted(ALL[1:]))
        self.assertEqual(len(both["combinations"]),5)
        missing = deepcopy(self.books)
        del missing["DOGEUSD"]
        outcome = self.run_it(missing)
        self.assertEqual(outcome["fixed_status"],"passed")
        self.assertEqual(outcome["rotation_status"],"book_missing")
        self.assertEqual(outcome["selected"],both["selected"])
        self.books["DOGEUSD"]["exchange_at"] -= 4
        self.assertEqual(self.run_it()["rotation_status"],"book_veto")

    def test_late_missing_or_inactive_bar_cannot_enter_turnover_ranking(self):
        self.hist["DOGEUSD"][-1]["time"] = self.slot
        self.hist["ETHUSD"][-2]["volume"] = 0
        outcome=self.run_it()
        self.assertIsNone(outcome["selected"])
        self.assertEqual(outcome["rotation_status"],"history_veto")
        self.assertEqual(outcome["coin_histories"]["DOGEUSD"]["status"],"missing_history")


if __name__ == "__main__":
    unittest.main()
