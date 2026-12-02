"""Fixtures for enrollment, coherent liquidation receipts, executable prices and censoring."""
import json
import unittest
from unittest.mock import patch
from event_clock import START,SYMS,PRODUCTS,D,CASH,basket,proposals

T=START+65000
PRODUCT=json.loads(PRODUCTS.read_bytes())["products"]


def event(t,s,side="Buy",reason=None):
    return dict(reason=reason,row=dict(received_ms=t,symbol=s,source_position_side=side,connection=1,observation_seq=100))


class Checks(unittest.TestCase):
    def test_cluster_requires_two_coins_and_no_contrary(self):
        controls=[dict(received_ms=t,event=typ,connection=1,observation_seq=1) for t,typ in
                  ((START-1,"subscribed"),(START+15000,"pong"),(START+35000,"pong"),(START+55000,"pong"))]
        ev=[event(START-1,SYMS[1]),event(T-5000,SYMS[0]),event(T,SYMS[1])]
        self.assertEqual(list(proposals(ev,controls)),[(T,1,sorted(SYMS[:2]))])
        self.assertFalse(list(proposals([ev[1],event(T,SYMS[1],"Sell")],controls)))
        self.assertFalse(list(proposals([ev[1],event(T,SYMS[1],reason="ambiguous")],controls)))
        later=controls+[dict(received_ms=T,observation_seq=101,event="connection_end",connection=1)]
        self.assertEqual(list(proposals(ev,later)),[(T,1,sorted(SYMS[:2]))])

    def test_costs_exact_deadline_and_unavailable_quotes(self):
        idx=({},dict.fromkeys(SYMS,[]),(T-10000,T+605000))
        def quotes(idx,s,t,side):
            px={"BTCUSD":30000,"ETHUSD":1500,"SOLUSD":60,"XRPUSD":1}[s]
            return (D(px),D(3)),None
        with patch("event_clock.top",side_effect=quotes):
            for side in (1,-1):
                r=basket(idx,T,side,PRODUCT,CASH,D(0),False)
                self.assertEqual(r["status"],"settled")
                self.assertTrue(all(z["exit_ms"]==T+600250 for z in r["legs"].values()))
                self.assertEqual(r["gross"],0)
                self.assertLess(r["stress"],r["net"])
                self.assertLess(r["net"],0)
            short=({},dict.fromkeys(SYMS,[]),(T-1000,T+599000))
            self.assertEqual(basket(short,T,1,PRODUCT,CASH,D(0),False)["status"],"pending_exit_tape")
            self.assertEqual(basket(short,T,1,PRODUCT,CASH,D(0),True)["status"],"unresolved")
        with patch("event_clock.top",return_value=((D(1),D(2)),None)):
            self.assertEqual(basket(idx,T,1,PRODUCT,CASH,D(0),False)["status"],"entry_depth_veto")


if __name__=="__main__":
    unittest.main()
