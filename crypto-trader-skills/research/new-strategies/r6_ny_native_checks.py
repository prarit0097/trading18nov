"""Offline tests for the NYC-only calendar, single-use lifecycle and market admission."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import r6_ny_native as ny
import r6_ny_native_audit as player
import r6_ny_observer as observer


class Checks(TestCase):
    def test_original_session_and_funding(self):
        self.assertLess(ny.checked(),ny.START)
        self.assertEqual(ny.END-ny.START,5820)
        self.assertEqual((len(ny.CLOCKS),len(ny.TARGETS)),(18,20))
        self.assertEqual(len([t for t in ny.CLOCKS if t%3600 and t//3600==(t+600)//3600]),14)
        self.assertEqual(ny.CLOCKS[0],1796307900)
        with patch.object(observer.time,"time",return_value=ny.FIRST-24):
            with self.assertRaises(RuntimeError):observer.check()

    def test_waiting_stop_and_unavailable_observations(self):
        with TemporaryDirectory() as d,patch.object(ny,"LOCAL",Path(d)),patch.object(ny,"stopped",return_value=True),patch.object(ny.subprocess,"Popen") as spawn:
            ny.run()
            spawn.assert_not_called()
            s=ny.read_state()
            self.assertEqual(s["terminal"],"owner_or_quota_stop_before_start")
            self.assertEqual(s["missing_clocks"],list(ny.CLOCKS))
            self.assertEqual(s["missing_probes"],ny.TARGETS)
            with self.assertRaises(AssertionError):ny.request_stop(-1)
            with self.assertRaises(FileExistsError):ny.run()
            a=player.audit()
            self.assertEqual(len(a["slots"]),18)
            self.assertEqual(set(r["status"] for r in a["slots"].values()),{"unobserved"})
            self.assertEqual(a["orders"],0)
            self.assertIsNone(a["recorder"])

    def test_late_start_has_no_network_or_replacement_clock(self):
        with TemporaryDirectory() as d,patch.object(ny,"LOCAL",Path(d)),patch.object(ny.time,"time",return_value=ny.START+6),patch.object(ny.subprocess,"Popen") as spawn:
            ny.run();spawn.assert_not_called()
            self.assertEqual(ny.read_state()["terminal"],"missed_fixed_launch")


if __name__=="__main__":main()
