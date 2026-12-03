"""Causality and bound regression fixtures, without public network calls."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase,main
from unittest.mock import patch

from vol_clock_coverage import compare,grade,prepared
from vol_clock_capture import SLOTS


class ClockCases(TestCase):
    def setUp(self):
        self.slot=SLOTS[0]
        self.ns=10**9
        self.at=lambda i:[int((self.slot+i)*self.ns),int((5000+i)*self.ns)]
        self.rd=lambda i:dict(begin=self.at(i),finish=self.at(i+.1),samples=[])
        self.record=dict(slot=self.slot,rounds={str(self.slot+i):self.rd(i) for i in (15,75)},
                         heartbeats=[self.at(i) for i in range(5,120)],terminal="fixed_deadline")
        self.public=lambda r:(Fraction(100),Fraction(120))
    def get(self,v=None):
        with patch("vol_clock_coverage.interval",side_effect=self.public):
            return prepared(v or self.record,self.at(0))
    def test_finish_strict_and_no_future(self):
        cb=(self.slot+75)*1000+100
        out=self.get()
        self.assertIsNone(out((self.slot+15)*1000))
        old=deepcopy(self.record);del old["rounds"][str(self.slot+75)]
        old_cb=self.get(old)
        # Fixture float conversion can shift an exact nominal decimal by fractions of a microsecond.
        edge=(self.record["rounds"][str(self.slot+75)]["finish"][0]+999999)//10**6
        self.assertEqual(out(edge-1),old_cb(edge-1))
        self.assertGreater(out(edge+1)[0],old_cb(edge+1)[0])
        old["rounds"][str(self.slot+75)]=dict(error="missed_fixed_start",finish=self.at(75))
        with patch("vol_clock_coverage.interval",side_effect=lambda r:None if "error" in r else self.public(r)):
            prior=prepared(old,self.at(0))
        self.assertIsNotNone(prior(cb-150));self.assertIsNone(prior(cb+10))
    def test_gap_and_wall_step(self):
        degraded=deepcopy(self.record)
        degraded["heartbeats"]=[s for j,s in enumerate(degraded["heartbeats"],5) if j not in (18,19,20,21)]
        self.assertIsNone(self.get(degraded)((self.slot+22)*1000+20))
        self.assertIsNotNone(self.get(degraded)((self.slot+17)*1000))
        altered=deepcopy(self.record);altered["heartbeats"][22][1]+=20000000
        self.assertIsNone(self.get(altered)((self.slot+29)*1000))
    def test_packet_bounds(self):
        r=dict(received_ms=1000,publish_us=1100000)
        limits=(Fraction(100),Fraction(120))
        self.assertEqual(grade(r,limits),"proven_order")
        self.assertEqual(grade(dict(r,publish_us=1100001),limits),"ambiguous_order")
        self.assertEqual(grade(dict(r,publish_us=1121001),limits),"publication_after_callback")
        self.assertEqual(grade(r,None),"unknown")
        self.assertEqual(compare([r],lambda _:None,lambda _:limits)["transition"],{"unknown -> proven_order":1})


if __name__=="__main__":main()
