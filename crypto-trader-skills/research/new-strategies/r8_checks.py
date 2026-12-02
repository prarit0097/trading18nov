"""Deterministic tests of R8 order chronology, quantity, costs and missing evidence."""
import unittest
from r8_replay import SYMBOLS, replay_slot

T = 900000
PRODUCTS = {s: {"tick_size": ".01", "contract_value": ".001"} for s in SYMBOLS}


class SyntheticTape:
    def __init__(self):
        self.trades = {s: [] for s in SYMBOLS}
        self.end = T+700000
        self.gap = None
        self.target_book = False
        self.stop_book = False
        self.flat = False

    def broken(self, s, start, end):
        return False

    def book(self, s, t, conn=None):
        if (s, t) == self.gap:
            return None
        side = 1 if s in SYMBOLS[:2] else -1
        bid = 100.
        if t<T and not self.flat:
            bid += .5*side
        if self.target_book and t>=T+2000:
            bid += .25*side
        if self.stop_book and t>=T+2000:
            bid -= 1.5*side
        return dict(bid=round(bid,2),ask=round(bid+.01,2),bid_contracts=4,ask_contracts=4,connection=1)

    def print(self,s,delay,price,qty,aggressor,conn=1,exchange_ms=None):
        at=T+delay
        venue=at if exchange_ms is None else T+exchange_ms
        self.trades[s].append(dict(observable=at,received_ms=at,exchange_us=venue*1000,
                                   publish_us=venue*1000,price=price,aggressor=aggressor,
                                   contracts=qty,connection=conn))

    def entry(self, s, delay=500, qty=3):
        long=s in SYMBOLS[:2]
        self.print(s,delay,99.99 if long else 100.02,qty,"sell" if long else "buy")

    def run(self):
        return replay_slot(self,T,PRODUCTS,136.8,0)


class Tests(unittest.TestCase):
    def test_flat(self):
        a=SyntheticTape()
        a.flat=True
        self.assertEqual(a.run()["status"],"flat_dispersion")

    def test_all_four_are_required(self):
        a=SyntheticTape()
        a.gap=("BTCUSD",T)
        self.assertEqual(a.run()["status"],"history_or_quote_unobservable")

    def test_wrong_side_touch_preplacement_stale_and_connection(self):
        a=SyntheticTape()
        s=SYMBOLS[0]
        a.print(s,200,99.9,3,"sell")
        a.print(s,300,100.,3,"sell")
        a.print(s,350,99.9,3,"buy")
        a.print(s,400,99.9,3,"sell",conn=2)
        a.print(s,450,99.9,3,"sell",exchange_ms=190)
        self.assertEqual(a.run()["status"],"unfilled")

    def test_partial_entry_cancel_and_taker_flatten(self):
        a=SyntheticTape()
        a.entry(SYMBOLS[0],qty=1)
        a.entry(SYMBOLS[0],delay=60000,qty=2)
        r=a.run()
        self.assertEqual(r["status"],"partial_flattened")
        self.assertEqual(r["observed_entry_contracts"],1)
        self.assertEqual(r["observed_legs"][SYMBOLS[0]]["exits"],[[T+60000,"partial_cleanup",1]])
        self.assertLess(r["net"],0)

    def test_deadline_is_shared_and_exact(self):
        a=SyntheticTape()
        for i,s in enumerate(SYMBOLS):
            a.entry(s,500+i*300)
        r=a.run()
        self.assertEqual(r["status"],"completed")
        for leg in r["observed_legs"].values():
            self.assertEqual(leg["exits"],[[T+600500,"timeout",3]])

    def test_target_partial_then_timeout_with_remaining_size(self):
        a=SyntheticTape()
        a.target_book=True
        for s in SYMBOLS:
            a.entry(s)
        a.print(SYMBOLS[0],2100,100.30,2,"buy") # still in modeled post latency
        a.print(SYMBOLS[0],2500,100.26,1,"buy") # exact target touch
        a.print(SYMBOLS[0],2700,100.27,1,"buy")
        r=a.run()
        self.assertEqual(r["observed_legs"][SYMBOLS[0]]["exits"],
                         [[T+2700,"passive_target",1],[T+600500,"timeout",2]])
        self.assertAlmostEqual(r["net"],r["gross"]-r["fees"]-r["drag"],7)

    def test_parallel_partial_targets_do_not_sell_future_contracts(self):
        a=SyntheticTape()
        a.target_book=True
        a.entry(SYMBOLS[0],qty=1)
        a.entry(SYMBOLS[0],delay=2400,qty=2)
        a.print(SYMBOLS[0],2500,100.27,3,"buy")
        for s in SYMBOLS[1:]:
            a.entry(s)
        r=a.run()
        self.assertEqual(r["observed_legs"][SYMBOLS[0]]["exits"][0],[T+2500,"passive_target",1])

    def test_missing_exit_cannot_create_net_result(self):
        a=SyntheticTape()
        for s in SYMBOLS:
            a.entry(s)
        a.gap=(SYMBOLS[2],T+600500)
        r=a.run()
        self.assertEqual(r["status"],"unresolved")
        self.assertNotIn("net",r)

    def test_stop_and_day_budget(self):
        a=SyntheticTape()
        for s in SYMBOLS:
            a.entry(s)
        a.stop_book=True
        r=a.run()
        self.assertTrue(all(v["exits"]==[[T+2000,"stop",3]] for v in r["observed_legs"].values()))
        self.assertEqual(replay_slot(a,T,PRODUCTS,136.8,29.)["status"],"budget_veto")
        self.assertEqual(replay_slot(a,T,PRODUCTS,.10,0.)["status"],"budget_veto")


if __name__=="__main__":
    unittest.main()
