"""Pre-first-clock checks for cost equality, real quote-side crossing and clock admission."""
from copy import deepcopy
from decimal import Decimal as D
from datetime import datetime,timezone
import json
import unittest

from repricing_forward_check import ASSETS,PRODUCTS,REG,classify,enrolled,obs,report
from residual_forward_review import pnl_legs,book_check


class Tests(unittest.TestCase):
    def setUp(self):
        self.products=json.loads(PRODUCTS.read_bytes())["products"]
        self.sides=dict(BTCUSD=1,ETHUSD=-1,SOLUSD=1,XRPUSD=-1)
        self.book=dict(status="observed",finished=100.,receipts={})
        for s in ASSETS:
            self.book["receipts"]["book/"+s]=dict(symbol=s,bid=99,ask=101,bid_size=3,ask_size=3,received=99.9,updated_at=99.8)
            self.book["receipts"]["mark/"+s]=dict(symbol=s,mark=100,received=99.9,updated_at=99.8)

    def test_exact_threshold_and_book_sides(self):
        prices={s:D(101 if d==1 else 99) for s,d in self.sides.items()}
        target={s:v*(1+self.sides[s]*D(".00267")) for s,v in prices.items()}
        result,px,v=classify(self.book,target,self.sides,self.products)
        self.assertEqual(px,prices);self.assertEqual(result,"rejected");self.assertEqual(D(v["gross"]),D(v["hurdle"]))
        target["BTCUSD"]+=D(".01")
        self.assertEqual(classify(self.book,target,self.sides,self.products)[0],"retained")

    def test_reject_stale_book_and_mark(self):
        book_check(self.book)
        for key in ("book/SOLUSD","mark/ETHUSD"):
            clone=deepcopy(self.book);clone["receipts"][key]["updated_at"]=96.9
            with self.assertRaises(ValueError):book_check(clone)

    def test_side_cross_and_charge(self):
        out=pnl_legs(self.book,self.book,self.sides,self.products)
        for s,vals in out.items():
            amount=D(self.products[s]["contract_value"])*3
            self.assertEqual(D(vals["gross"]),-2*amount)
            self.assertEqual(D(vals["net"]),-(2+D(200)*D(".00089"))*amount)

    def test_schedule_and_cutoffs(self):
        reg=enrolled(); first=reg["first"]
        def snap(t,rows):
            return dict(registration_sha256=obs.filehash(obs.REG),cutoff_utc=datetime.fromtimestamp(t,timezone.utc).isoformat(),records=rows)
        self.assertEqual(report(snap(first-1,[]))["scheduled_future"],132)
        self.assertEqual(report(snap(first+2,[]))["counts"],{"pending_decision":1})
        self.assertEqual(report(snap(first+31,[]))["counts"],{"missing_decision":1})
        with self.assertRaises(ValueError):
            report(snap(first+31,[[first-900,"decision",dict(status="missed_wall_clock",finished=first-890)]]))


if __name__=="__main__":unittest.main()
