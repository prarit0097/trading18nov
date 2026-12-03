"""Check exact-second, direction, depth and cost accounting independently on small fixtures."""
import json
import unittest
from decimal import Decimal as D

from quote_path import PRODUCTS, SYMBOLS, UNITS, COST, score


def sample(bid, ask, strict=True):
    return {s:{"prices":[str(bid),str(ask)],"strict":strict} for s in SYMBOLS}


class QuotePathTest(unittest.TestCase):
    def setUp(self):
        self.products=json.loads(PRODUCTS.read_bytes())["products"]
        self.slots=[{} for _ in range(601)]
        self.slots[0]=sample(10,11)
        self.slots[1]=sample(15,16)
        self.slots[3]=sample(15,16)
        self.slots[600]=sample(8,9,False)

    def test_side_correct_friction_and_missing_immediate_exit(self):
        report=score(self.slots,False,self.products)
        long=report["configurations"]["LLLL"]
        short=report["configurations"]["SSSS"]
        units=sum(UNITS.values())
        self.assertEqual(long["best"],units*(4-COST*26))
        self.assertEqual(short["deadline"][0],units*(1-COST*19))
        self.assertEqual((long["profitable_seconds"],long["consecutive_profitable_pairs"],long["missing_followup"]),(2,0,2))
        self.assertEqual((report["observably_priced_exit_seconds"],report["missing_exit_seconds"]),(3,597))
        self.slots[2]=sample(15,16)
        self.assertEqual(score(self.slots,False,self.products)["configurations"]["LLLL"]["consecutive_profitable_pairs"],2)

    def test_clock_and_partial_quote_exclusion(self):
        del self.slots[1][SYMBOLS[-1]]
        strict=score(self.slots,True,self.products)
        self.assertEqual(strict["observably_priced_exit_seconds"],1)
        self.assertIsNone(strict["configurations"]["LLLL"]["deadline"])
        del self.slots[0][SYMBOLS[0]]
        self.assertFalse(score(self.slots,False,self.products)["entry_available"])

if __name__=="__main__":
    unittest.main()
