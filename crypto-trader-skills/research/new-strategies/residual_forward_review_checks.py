"""Tests of as-of chronology, estimated execution costs, exposure and censoring."""
from copy import deepcopy
import gzip
import json
import unittest
import residual_forward_review as review


SLOT=review.obs.schedule()[0]
PRODUCTS=json.loads(review.frozen.engine.PRODUCTS.read_bytes())["products"]
PRICES=dict(BTCUSD=20000,ETHUSD=1000,SOLUSD=20,XRPUSD=1)
HIST={s:[dict(close=p,volume=10000)]*13 for s,p in PRICES.items()}
SIDES=dict(BTCUSD=1,ETHUSD=-1,SOLUSD=1,XRPUSD=-1)


def observation(clock):
    rc={}
    for s,price in PRICES.items():
        tick=float(PRODUCTS[s]["tick_size"])
        base=dict(symbol=s,received=clock-.1,updated_at=clock-.3)
        rc["book/"+s]=dict(base,bid=price-tick,ask=price+tick,bid_size=3,ask_size=3)
        rc["mark/"+s]=dict(base,mark=price)
    return dict(status="observed",finished=clock,receipts=rc)


def candles():
    data={}
    for k in review.obs.STREAMS:
        p=PRICES[k.split(":")[-1]]
        data[k]=dict(bars=[dict(time=t,open=p,close=p,low=p,high=p,volume=100)
                            for t in (SLOT,SLOT+300,SLOT+600)])
    return dict(status="observed",receipts=data)


class Tests(unittest.TestCase):
    def test_execution_sides_cost_and_delay(self):
        state=review.Account()
        entry,exit_=observation(SLOT+9),observation(SLOT+611)
        review.book_check(entry)
        detail=review.model_quotes(SLOT,state,(SIDES,HIST),entry,exit_,PRODUCTS)
        self.assertEqual(detail["status"],"priced_endpoint")
        self.assertEqual(detail["observed_seconds_after_deadline"],2)
        self.assertIsNone(detail["protected_ten_minute_outcome"])
        cost=review.D(0)
        for s,l in detail["legs"].items():
            p,tick=review.D(PRICES[s]),review.D(PRODUCTS[s]["tick_size"])
            qty=3*review.D(PRODUCTS[s]["contract_value"])
            cost+=2*qty*(tick+p*(review.frozen.engine.FEE+review.frozen.engine.DRAG))
            self.assertEqual(review.D(l["entry"]),p+SIDES[s]*tick)
            self.assertEqual(review.D(l["exit"]),p-SIDES[s]*tick)
        self.assertEqual(review.D(state.stats()["net_usd"]),-cost)
        self.assertEqual(state.stats()["wins"],0)
        self.assertFalse(state.hold)

    def test_quote_identity_and_unknown_exit(self):
        bad=observation(SLOT+10)
        bad["receipts"]["book/SOLUSD"]["ask_size"]=2
        with self.assertRaises(ValueError):
            review.book_check(bad)
        stale=dict(bad,status="stale_or_unusable_price",symbols=["SOLUSD"])
        review.book_check(stale)
        state=review.Account()
        self.assertEqual(review.model_quotes(SLOT,state,(SIDES,HIST),stale,None,PRODUCTS)["status"],
                         "stale_or_unusable_price")
        self.assertFalse(state.hold)
        entry=observation(SLOT+12)
        self.assertEqual(review.model_quotes(SLOT,state,(SIDES,HIST),entry,None,PRODUCTS)["status"],
                         "pending_exit")
        self.assertTrue(state.hold)
        self.assertIsNone(state.stats()["net_usd"])

    def test_original_deadline_and_missing_exposure(self):
        data=candles()
        state=review.Account()
        out=review.model_candles(SLOT,state,(SIDES,HIST),data,PRODUCTS)
        self.assertEqual(out["status"],"settled")
        self.assertEqual({(l["exit"],l["reason"]) for l in out["result"]["legs"]},{(SLOT+600,"deadline")})
        self.assertLess(review.D(state.stats()["net_usd"]),0)
        data["receipts"]["XRPUSD"]["bars"][-1]["volume"]=0
        self.assertEqual(review.model_candles(SLOT,state,(SIDES,HIST),data,PRODUCTS)["status"],"exit_unobservable")
        self.assertTrue(state.hold)

    def test_snapshot_chronology_and_registration(self):
        p=review.obs.ROOT/"residual_forward_review_inputs.json.gz"
        snap=json.loads(gzip.decompress(p.read_bytes()))
        report=review.report(snap)
        self.assertEqual(report["finished_phases"],len(snap["records"]))
        mutant=deepcopy(snap)
        for t,phase,row in mutant["records"]:
            if phase=="decision" and row.get("receipts"):
                next(iter(row["receipts"].values()))["requested"]=t-10
                break
        with self.assertRaises(ValueError):
            review.report(mutant)
        mutant=deepcopy(snap)
        mutant["registration_sha256"]="0"*64
        with self.assertRaises(ValueError):
            review.report(mutant)


if __name__=="__main__":
    unittest.main()
