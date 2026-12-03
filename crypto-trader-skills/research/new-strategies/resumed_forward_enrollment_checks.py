"""Check schedule selection and receipt freshness without network or real account state."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import round6_enrollment as enrollment
import ioc_pilot_checks
import ioc_live_checks
import ioc_live_study
from ioc_pilot import registration


class ScheduleChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.path = self.directory / "schedule.json"
        self.manifest = (enrollment.live.ROOT / "resumed_forward_admission_schedule.json").read_bytes()
        self.path.write_bytes(self.manifest)
        self.first = json.loads(self.manifest)["first"]
        fingerprint = next(digest for start, _, digest in enrollment.WINDOWS if start == self.first)
        registry = patch.object(enrollment, "WINDOWS", ((self.first, self.directory, fingerprint),))
        registry.start()
        self.addCleanup(registry.stop)

    def test_approved_schedule_accepts_exact_receipt_and_rejects_replay(self):
        fixture = ioc_pilot_checks.PilotChecks("test_frozen_signed_price_plan")
        with patch("ioc_pilot.FIRST", self.first):
            fixture.setUp()
        row = fixture.public()
        destination = self.directory / f"{self.first}.json"
        destination.write_text(json.dumps(row), encoding="utf8")
        binding = registration(fixture.account, self.first)
        self.assertEqual(enrollment.unpack(binding, self.first + 2)["digest"], row["market_input_sha256"])
        for now in (self.first - 1, self.first + 60):
            with self.assertRaises(ValueError):
                enrollment.unpack(binding, now)
        next_slot = self.first + 300
        (self.directory / f"{next_slot}.json").write_bytes(destination.read_bytes())
        with self.assertRaises(ValueError):
            enrollment.unpack(registration(fixture.account, next_slot), next_slot + 3)

    def test_schedule_tampering_overlap_and_unregistered_clock_fail_closed(self):
        self.assertEqual(enrollment.registered_directory(self.first), self.directory)
        with self.assertRaises(ValueError):
            enrollment.registered_directory(self.first - 300)
        with self.assertRaises(ValueError):
            enrollment.registered_directory(self.first + 18 * 300)
        with self.assertRaises(ValueError):
            enrollment.registered_directory(self.first + 1)
        with patch.object(enrollment, "WINDOWS", enrollment.WINDOWS * 2):
            with self.assertRaises(ValueError):
                enrollment.registered_directory(self.first)
        self.path.write_bytes(self.manifest + b" ")
        with self.assertRaises(ValueError):
            enrollment.registered_directory(self.first)


class PublicOnlyChecks(unittest.TestCase):
    def test_session_manifests_bind_each_of_their_clocks(self):
        from positioning_session_observer import sessions
        from hashlib import sha256
        with TemporaryDirectory() as temporary:
            for first, _, raw in sessions():
                folder = Path(temporary)
                (folder/"schedule.json").write_bytes(raw)
                with patch.object(enrollment,"WINDOWS",((first,folder,sha256(raw).hexdigest()),)):
                    for n in range(18):
                        self.assertEqual(enrollment.registered_directory(first+300*n),folder)
                    for n in (-1,18):
                        with self.assertRaises(ValueError):
                            enrollment.registered_directory(first+300*n)

    def test_public_only_window_has_no_eligible_clocks(self):
        manifest = json.loads((enrollment.live.ROOT / "resumed_forward_schedule.json").read_bytes())
        for slot in range(manifest["first"], manifest["last"] + 1, 300):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                enrollment.registered_directory(slot)

    def test_old_cohort_consumes_the_same_allowance_in_the_new_window(self):
        fixture = ioc_live_checks.EndToEnd("test_mixed_fully_filled_basket_and_deadline_settlement")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        settled = fixture.execute()
        order_count = len(fixture.fx.calls_made)
        self.assertEqual(settled["verified_roundtrips"], 4)
        next_window = enrollment.WINDOWS[-1][0]
        result = ioc_live_study.execute(
            fixture.fx, next_window, "arm", clock=lambda: next_window + 2,
            source=lambda *args: self.fail("A second cohort was evaluated"),
        )
        self.assertEqual(result, settled)
        self.assertEqual(len(fixture.fx.calls_made), order_count)


if __name__ == "__main__":
    unittest.main()
