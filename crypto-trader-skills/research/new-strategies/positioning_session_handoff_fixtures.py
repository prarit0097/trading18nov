"""Exercise the two actual session manifests with a fake receipt and no exchange access."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ioc_pilot
import ioc_pilot_checks
import positioning_session_handoff_check as audit
import round6_enrollment


class PublicHandoff(unittest.TestCase):
    def test_both_sessions_and_funding_clocks(self):
        for first,_,_ in audit.sessions():
            slots=range(first,first+5400,300)
            usable=[t for t in slots if t%3600 and t//3600==(t+600)//3600]
            self.assertEqual((len(usable),usable[0]),(13,1796285100) if first==1796284500 else (14,1796307900))
            for t in set(slots)-set(usable):
                self.assertEqual(audit.review(t,lambda:t+2)["status"],"funding_boundary_excluded")

    def test_session_binding_current_expiry_tamper_missed_and_slot_replay(self):
        for first,_,raw in list(audit.sessions()):
            slot=next(t for t in range(first,first+5400,300) if t%3600 and t//3600==(t+600)//3600)
            with TemporaryDirectory() as tmp:
                folder=Path(tmp)
                with patch.object(round6_enrollment,"WINDOWS",((first,folder,sha256(raw).hexdigest()),)),patch.object(audit,"sessions",return_value=[(first,folder,raw)]):
                    (folder/"schedule.json").write_bytes(raw)
                    fixture=ioc_pilot_checks.PilotChecks("test_frozen_signed_price_plan")
                    with patch.object(ioc_pilot,"FIRST",slot):
                        fixture.setUp()
                    receipt=fixture.public()
                    self.assertEqual(audit.review(slot,lambda:slot-1)["status"],"before_slot")
                    self.assertEqual(audit.review(slot,lambda:slot+2)["status"],"public_receipt_pending")
                    source=folder/f"{slot}.json"
                    source.write_text(json.dumps(receipt),encoding="utf8")
                    valid=audit.review(slot,lambda:slot+2)
                    self.assertEqual(valid["market_input_sha256"],receipt["market_input_sha256"])
                    self.assertEqual(valid["receipt_sha256"],sha256(source.read_bytes()).hexdigest())
                    self.assertEqual(audit.review(slot,lambda:slot+60)["status"],"slot_expired")
                    (folder/f"{slot+300}.json").write_bytes(source.read_bytes())
                    self.assertEqual(audit.review(slot+300,lambda:slot+302)["status"],"public_evidence_incomplete_or_vetoed")
                    receipt["market_input_sha256"]="0"*64
                    source.write_text(json.dumps(receipt),encoding="utf8")
                    self.assertEqual(audit.review(slot,lambda:slot+2)["status"],"public_evidence_incomplete_or_vetoed")
                    source.write_text(json.dumps(dict(slot=slot,status="missed_prefetch")),encoding="utf8")
                    self.assertEqual(audit.review(slot,lambda:slot+2)["status"],"missed_prefetch")


if __name__=="__main__":
    unittest.main()
