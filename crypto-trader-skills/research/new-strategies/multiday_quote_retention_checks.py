"""Offline tests for rechecking signed original quote selections."""
from copy import deepcopy
from decimal import Decimal
import unittest
from unittest.mock import patch

import multiday_quote_retention as R
from multiday_quotes_observer_checks import fixture
from multiday_quotes_score import selection


class Checks(unittest.TestCase):
    def test_serial_uses_its_own_cut_and_frozen_caps(self):
        terms, base = fixture()
        entry = R.observer.manifest(1)["phase3"]
        offer = selection(base, terms, entry)
        phases = {i: (deepcopy(base), None) for i in range(1, 5)}
        symbol = sorted(offer["flexible"]["roster"])[1]
        bbo = phases[2][0][symbol]["books"][0]["message"]
        tick = Decimal(terms[symbol]["tick_size"])
        for side in ("a", "b"):
            bbo[side][0][0] = str(Decimal(bbo[side][0][0]) + 3*tick)
        result = R.score_timings("flexible", entry, offer, terms, phases)
        self.assertEqual([x["status"] for x in result.values()], ["pass", "pass", "veto"])
        self.assertIn("would_chase_original_cap", result["staggered_to_4"]["reasons"][symbol])
        self.assertEqual(offer["flexible"]["decision_caps"][symbol], offer["checks"][symbol]["1"]["caps"])

        phases[4] = None, "watermark_missing"
        result = R.score_timings("flexible", entry, offer, terms, phases)
        self.assertEqual([x["status"] for x in result.values()], ["pass", "missing", "missing"])
        self.assertEqual(result["staggered_to_4"]["reasons"], {4: "watermark_missing"})

    def test_all_arms_retained_when_archive_is_unavailable_or_invalid(self):
        for session in (1, 8):
            with self.subTest(session=session), patch.object(R.observer, "read_sealed_bundle", side_effect=ValueError("hash mismatch")):
                with patch("pathlib.Path.is_file", return_value=True):
                    out = R.session_rows(session)
                self.assertEqual(len(out["arms"]), 2)
                for value in out["arms"].values():
                    for name in R.ROSTERS:
                        self.assertEqual(value[name], {"status": "missing", "reason": "sealed_session_invalid"})

    def test_paired_preference_requires_three_dates(self):
        def arm(entry, together, serial):
            return dict(entry=entry, flexible=dict(status="compared", timings={
                "together_plus_1": {"status": "pass"},
                "together_plus_4": {"status": together},
                "staggered_to_4": {"status": serial},
            }))
        sessions = []
        for i in (1, 3, 5):
            clocks = R.observer.manifest(i)
            sessions.append(dict(session=i, arms={
                "phase1": arm(clocks["phase1"], "pass", "veto"),
                "phase3": arm(clocks["phase3"], "pass", "pass"),
            }))
        self.assertEqual(R.aggregate(sessions[:2],"flexible")["verdict"],"indeterminate")
        out = R.aggregate(sessions,"flexible")
        self.assertEqual(out["verdict"], "prefer_together")
        self.assertEqual(out["pairs"], {"pass/veto": 3, "pass/pass": 3})
        self.assertEqual(len(out["shared_dates"]), 3)

    def test_original_witness_required(self):
        terms, phase = fixture()
        entry = R.observer.manifest(1)["phase3"]
        t = entry-10
        witness = dict(offer=selection(phase,terms,entry))
        original = dict(arms={"phase3": dict(entry=entry, **{name:dict(
            stage="witness", status="missing", measured=False, reason="late") for name in R.ROSTERS})})
        pack = dict(registration=dict(reference=(0,0)),catalog=dict(products=terms),
                    arms={"phase3":dict(witness=witness, frames={str(t):dict(probe={})})})
        with patch.object(R.observer,"replay",return_value=original), patch.object(R,"seal_valid",return_value=False), patch.object(R,"prepared") as prepare:
            result = R.analyze_session(pack,[])
            self.assertEqual(result["phase3"]["flexible"]["status"],"missing")
            prepare.assert_not_called()

    def test_valid_witness_uses_only_original_probe_for_four_cuts(self):
        terms, phase = fixture()
        entry = R.observer.manifest(1)["phase3"]
        cut = entry-10
        offer = selection(phase,terms,entry)
        probe, anchor, wire = {"selection_clock": cut}, (0,0), []
        original = dict(arms={"phase3": dict(entry=entry, **{name:dict(
            stage="exit", status="success", measured=True, reason="same_roster") for name in R.ROSTERS})})
        pack = dict(registration=dict(reference=anchor),catalog=dict(products=terms),
                    arms={"phase3":dict(witness={"offer":offer},seal={},frames={str(cut):dict(probe=probe)})})
        with patch.object(R.observer,"replay",return_value=original), patch.object(R,"seal_valid",return_value=True), patch.object(R,"prepared",return_value=(phase,None)) as prepare:
            rechecked = R.analyze_session(pack,wire)["phase3"]
        self.assertEqual([c.args for c in prepare.call_args_list],
                         [(wire,cut+offset,probe,anchor) for offset in range(1,5)])
        self.assertTrue(all(c.kwargs=={"probe_cut":cut} for c in prepare.call_args_list))
        self.assertEqual(rechecked["flexible"]["roster"],offer["flexible"]["roster"])
        self.assertEqual({v["status"] for v in rechecked["flexible"]["timings"].values()},{"pass"})


if __name__ == "__main__":
    unittest.main()
