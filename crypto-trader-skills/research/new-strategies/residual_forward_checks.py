"""Offline chronology and restart checks for the finite forward observer."""
from unittest import TestCase, main
from unittest.mock import patch
import sqlite3

import residual_forward as obs


class ObserverChecks(TestCase):
    def test_schedule_and_dependencies(self):
        slots=obs.schedule()
        self.assertEqual(len(slots),141)
        self.assertEqual(len({t//86400 for t in slots}),2)
        t=slots[0]
        done={}
        self.assertEqual(list(obs.tasks([t],done)),[(t+1,t+30,t,"decision",None)])
        done[t,"decision"]=dict(status="signal",finished=t+2)
        self.assertIn((t+2,t+55,t,"entry",None),list(obs.tasks([t],done)))
        self.assertFalse(any(a[3]=="exit" for a in obs.tasks([t],done)))
        done[t,"entry"]=dict(status="observed",finished=t+4)
        self.assertIn((t+604,t+609,t,"exit",None),list(obs.tasks([t],done)))
        self.assertIn((t+905,t+935,t,"closed_bars",None),list(obs.tasks([t],done)))

    def test_candle_bounds_and_receipt_order(self):
        row=dict(time=600,open=1.,high=1.,low=1.,close=1.,volume=1.)
        with patch.object(obs,"request",return_value=({},[row])):
            with self.assertRaises(ValueError):
                obs.candles("BTCUSD",300,600)
        for requested,received,finish in ((99,102,103),(104,103,104),(101,102,131),(101,106,105)):
            self.assertFalse(obs.timely({"BTC":dict(requested=requested,received=received)},100,130,finish))
        self.assertTrue(obs.timely({"BTC":dict(requested=101,received=102)},100,130,103))

    def test_interrupted_attempt_and_declined_signal(self):
        db=sqlite3.connect(":memory:")
        t=obs.schedule()[0]
        db.execute("CREATE TABLE receipt(slot INTEGER, phase TEXT, payload TEXT, PRIMARY KEY(slot,phase))")
        obs.save(db,t,"decision",dict(status="in_progress",finished=t+2))
        with patch.object(obs.time,"time",return_value=t+4):
            done=obs.restore(db)
        self.assertEqual(done[t,"decision"]["status"],"interrupted")
        self.assertTrue(all(a[-1]=="no_on_time_signal" for a in obs.tasks([t],done)))
        self.assertFalse(any(a[3]=="decision" for a in obs.tasks([t],done)))
        db.close()


if __name__=="__main__":
    main()
