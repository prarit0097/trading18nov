"""Synthetic causality, exact-deadline, depth and arithmetic checks."""
from decimal import Decimal as D
import json
import unittest

from executable_ceiling import AGE, HOLD, PRODUCTS, SYMBOLS, Tape, US, score, summarize


class AuditChecks(unittest.TestCase):
    def setUp(self):
        self.t=Tape()
        self.terms=json.loads(PRODUCTS.read_bytes())["products"]
        self.now=86_400*US+900*US

    def sample(self,ts, drift=0):
        for s in SYMBOLS:
            self.t.add(s,ts,ts-100,ts-50,100+drift,101+drift,3,3,"fixture")
        self.t.seal()

    def test_future_stale_receipt_and_depth(self):
        self.sample(self.now)
        self.assertIsNone(self.t.at(self.now-1))
        self.assertIsNotNone(self.t.at(self.now-100+AGE))
        self.assertIsNone(self.t.at(self.now+AGE))
        self.t.add("ETHUSD",self.now+10,self.now+12,self.now+13,99,100,3,3,"fixture")
        self.t.seal()
        self.assertIsNone(self.t.at(self.now+100))
        self.t.add("ETHUSD",self.now+110,self.now+100,self.now+100,99,100,2,3,"fixture")
        self.t.seal()
        self.assertIsNone(self.t.at(self.now+120))

    def test_fixed_deadline_and_cash_boundary(self):
        self.sample(self.now)
        self.sample(self.now+HOLD+1,drift=1)
        out=summarize(self.t,[self.now],self.terms)
        self.assertEqual(out["counts"]["ten_minute_pairs"],0)

    def test_directions_fees_and_spread(self):
        self.sample(self.now-HOLD,-4)
        self.sample(self.now)
        self.sample(self.now+HOLD,3)
        out=summarize(self.t,[self.now],self.terms,True)
        self.assertEqual(out["counts"]["funding_clear_pairs"],1)
        self.assertEqual(out["matched_momentum"]["same_clocks"],1)
        self.assertEqual(out["slots"][0]["best_ex_post_pattern"],"LLLL")
        units=sum(3*D(self.terms[s]["contract_value"]) for s in SYMBOLS)
        scored=score(self.t.at(self.now),self.t.at(self.now+HOLD),self.terms)
        self.assertEqual(scored["LLLL"][:3],(units*(2-204*D(".00059")),units*204*D(".00059"),units))
        self.assertEqual(scored["SSSS"][0],units*(-4-204*D(".00059")))
        self.assertEqual(out["counts"]["any_direction_passes_margin_and_risk"],0)


if __name__=="__main__":
    unittest.main()
