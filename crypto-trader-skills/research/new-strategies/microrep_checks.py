"""Regression checks for frozen clocks, lookahead censoring, signs and cost accounting."""
from decimal import Decimal as D
from unittest import TestCase, main
from unittest.mock import patch

from microrep_replay import SYMS, interval, sides, study_clocks


class FrozenStudy(TestCase):
    def test_clocks_and_ties(self):
        first, second = study_clocks(1796258621387)
        self.assertEqual(first, 1796259660000)
        self.assertGreater(second, first + 600250)
        self.assertIsNone(sides(dict.fromkeys(SYMS, D(0))))

    def test_partial_and_complete_paths(self):
        clock = 10000
        products = {s:dict(contract_value="0.001", tick_size="0.01", taker_commission_rate="0.0005") for s in SYMS}
        breaks = {s:[] for s in SYMS}
        def read(index,t):
            quotes = {s:dict(bid="99",ask="101",bid_contracts=8-i,ask_contracts=6) for i,s in enumerate(SYMS)}
            if t==clock+600250:
                for i,s in enumerate(SYMS):
                    px = 115 if i<2 else 85
                    quotes[s].update(bid=str(px-1),ask=str(px+1))
            return quotes, {}
        with patch("microrep_replay.snapshot",side_effect=read):
            self.assertEqual(interval(({},breaks,(0,0)),clock,None,products)["status"],"pending_direction")
            self.assertEqual(interval(({},breaks,(0,clock)),clock,True,products)["status"],"censored_entry")
            self.assertEqual(interval(({},breaks,(0,clock+250)),clock,None,products)["status"],"pending_endpoint")
            row=interval(({},breaks,(0,clock+600250)),clock,True,products)
            self.assertEqual(row["directions"],dict(zip(SYMS,[1,1,-1,-1])))
            self.assertTrue(row["initial_budget_eligible"])
            self.assertTrue(row["path_complete"])
            self.assertEqual(row["gross_usd"],D("0.156"))
            self.assertEqual(row["net_usd"],row["gross_usd"]-row["fees_usd"]-row["drag_usd"])
            self.assertLess(row["stress_net_usd"],row["net_usd"])


if __name__=="__main__":
    main()
