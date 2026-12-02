"""Offline checks on the published event clock, decision input and settled cash flows."""
from datetime import datetime, timezone
import json
from math import isclose
import unittest

from round9_collect import calendar, ROOT, STREAMS
from round9_replay import observe, run


def tape(changes, trades=None):
    def bar(bp):
        last = 100 + bp / 100
        return dict(open=100, close=last, low=min(100, last), high=max(100, last), volume=10)
    vals = (trades or changes) + changes
    return {s: {300: bar(bp), 600: bar(-3*bp)} for s, bp in zip(STREAMS, vals)}


class Verify(unittest.TestCase):
    def test_release_and_control_clock(self):
        cal = calendar()
        self.assertEqual(len(cal), 22)
        index = {datetime.fromtimestamp(t, timezone.utc).strftime("%m-%d"): (t,c) for _,t,c in cal}
        winter, _ = index["03-06"]
        spring, before_dst = index["03-11"]
        self.assertEqual([datetime.fromtimestamp(n, timezone.utc).hour for n in (winter, spring, before_dst)], [13,12,13])
        event, control = index["04-10"]
        self.assertEqual(event-control, 14 * 86400)
        self.assertFalse({t for _,t,_ in cal} & {c for _,_,c in cal})

    def test_precise_boundary_confirmation_and_time(self):
        self.assertEqual(observe(tape([26.7]*4),300)["direction"],1)
        self.assertEqual(observe(tape([-26.7]*4),300)["direction"],-1)
        self.assertEqual(observe(tape([26.69]*4),300)["signal_status"],"below_cost_hurdle")
        self.assertIsNone(observe(tape([50,50,50,-50],[50,-50,-50,-50]),300)["direction"])
        market = tape([50,50,50,-50])
        self.assertEqual(observe(market,300)["direction"],1)
        del market["MARK:SOLUSD"][300]
        self.assertEqual(observe(market,300)["signal_status"],"missing_candle")
        market = tape([50]*4)
        market["XRPUSD"][300]["volume"] = 0
        self.assertEqual(observe(market,300)["signal_status"],"inactive_trade")

    def test_real_evidence(self):
        saved = json.loads((ROOT / "round9-results.json").read_bytes())
        self.assertEqual(run(),saved)
        expected = {"first": (12,3,1,-3.779377179), "second": (10,1,0,-.773723502)}
        for split,(events,settled,wins,pnl) in expected.items():
            x = saved["periods"][split]
            self.assertEqual((x["events"],x["economics"]["count"],x["economics"]["wins"]), (events,settled,wins))
            self.assertAlmostEqual(x["economics"]["net"],pnl)
        for row in saved["events"]:
            for key in ("event_execution", "control_execution"):
                e = row.get(key, {})
                if e.get("status") != "settled":
                    continue
                legs = e["record"]["legs"]
                net = sum((leg["exit_price"] - leg["entry_price"]) * leg["quantity"] * leg["side"] -
                          (leg["exit_price"] + leg["entry_price"]) * leg["quantity"] * .00089 for leg in legs)
                self.assertEqual(len({leg["symbol"] for leg in legs}),4)
                self.assertTrue(all(leg["entry"] <= leg["exit"] <= leg["entry"] + 600 for leg in legs))
                self.assertTrue(isclose(net, e["record"]["net"], abs_tol=1e-9))


if __name__ == "__main__":
    unittest.main()
