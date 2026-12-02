"""Offline checks for pilot_margin. All exchange replies and times are synthetic."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pilot_margin as margin

CHECKS = """registered_four_anchored_bids public_anchored_limits_reproduced india_testnet
legacy_entry_holds_present usd_available_positive no_positions no_open_pending_orders
product_units_and_ticks ist_day_costs_verified_below_limit authenticated_leverage_within_cap
account_reads_recent current_four_post_only_bids_and_mark_brackets""".split()


class MarginChecks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.journal = self.root / "attempts.sqlite"
        self.hold = self.root / "hold"
        self.hold.touch()
        held = patch.object(margin.account, "HOLDS", (self.hold,))
        held.start()
        self.addCleanup(held.stop)
        self.now = 1001
        self.level = 1
        self.owner = "synthetic-owner-A"
        self.pending = []
        self.inventory = []
        self.env = "india_testnet"
        self.set_mode = "ok"
        self.requests = []
        self.after_proof = lambda: None
        self.receipt = dict(status="do_not_submit", proof_digest="synthetic-proof",
                            family="peer_dip_bid", slot=1000, decision_and_placement_digest="synthetic-digest",
                            margin_review="current_margin_veto_adjustment_would_fit", candidate_risk_passed=True,
                            checks={**dict.fromkeys(CHECKS, True), "authenticated_budget_pass": False},
                            proposed_levels_only={"ETHUSD": 2}, review_expires_at=1004, expiry_utc_epoch=1120)
        self.grant = dict(approved=True, scope="pilot_margin_only", environment="india_testnet",
                          family="peer_dip_bid", slot=1000, decision_and_placement_digest="synthetic-digest",
                          proposed_levels_only={"ETHUSD": 2},
                          account_binding=margin.wallet_identity([{"user_id": self.owner}]),
                          issued_at=1000, expires_at=1003)

    async def exchange(self, name, args):
        self.requests.append((name, dict(args)))
        if name == "get_wallet_balances":
            return {"result": [{"user_id": self.owner}]}
        if name == "get_product":
            return {"result": {"symbol": "ETHUSD", "id": 9}}
        if name == "get_product_leverage":
            return {"result": {"user_id": self.owner, "product_id": 9, "leverage": self.level}}
        if name == "get_connection_status":
            return {"environment": self.env, "credentials_configured": True}
        if name == "get_open_orders":
            return {"result": self.pending, "meta": {"after": None}}
        if name == "get_margined_positions":
            return {"result": self.inventory, "meta": {"after": None}}
        if name == "set_product_leverage":
            self.assertEqual(args, {"product_id": 9, "leverage": "2"})
            if self.set_mode in {"ok", "timeout_applied"}:
                self.level = int(args["leverage"])
            if self.set_mode.startswith("timeout"):
                raise TimeoutError("synthetic ack loss")
            return {"success": True}
        self.fail("Unexpected call: " + name)

    async def preflight(self, read, ledger, *, clock):
        self.assertEqual(ledger, self.root / "synthetic-ledger")
        await read("get_wallet_balances", {})
        await read("get_product", {"symbol": "ETHUSD"})
        await read("get_product_leverage", {"product_id": 9})
        self.after_proof()
        return self.receipt

    async def run_case(self, apply=True):
        result = await margin._request(self.exchange, self.root / "synthetic-ledger", self.journal,
                                       self.grant, apply, lambda: self.now, self.preflight)
        self.assertEqual(result["orders_submitted"], 0)
        self.assertEqual(result["state"], "do_not_submit")
        self.assertNotIn("synthetic-owner", json.dumps(result))
        return result

    def writes(self):
        return [r for r in self.requests if r[0] == "set_product_leverage"]

    async def denied(self, reason):
        self.assertEqual((await self.run_case())["reason"], reason)
        self.assertFalse(self.writes())

    async def test_read_only(self):
        self.grant = None
        self.assertEqual((await self.run_case(False))["reason"], "read_only_margin_review")
        self.assertFalse(self.writes())
        self.assertFalse(self.journal.exists())

    async def test_same_granted_slot_verified_once(self):
        result = await self.run_case()
        self.assertEqual(result["reason"], "settings_verified_new_preflight_required")
        self.assertEqual(result["verified_changes"], ["ETHUSD"])
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(self.requests[-1][0], "get_product_leverage")

    async def test_duplicate_durable_even_if_level_returns_to_one(self):
        await self.run_case()
        self.level = 1
        self.assertEqual((await self.run_case())["reason"], "candidate_setting_attempt_already_claimed")
        self.assertEqual(len(self.writes()), 1)

    async def test_ack_lost_after_apply(self):
        self.set_mode = "timeout_applied"
        self.assertEqual((await self.run_case())["verified_changes"], ["ETHUSD"])
        self.assertEqual(len(self.writes()), 1)

    async def test_ack_lost_unconfirmed_no_second_write(self):
        self.set_mode = "timeout_unknown"
        self.assertEqual((await self.run_case())["reason"], "setting_outcome_unverified")
        self.assertEqual((await self.run_case())["reason"], "candidate_setting_attempt_already_claimed")
        self.assertEqual(len(self.writes()), 1)

    async def test_wrong_slot(self):
        self.grant["slot"] += 300
        await self.denied("wrong_candidate")

    async def test_wrong_digest(self):
        self.grant["decision_and_placement_digest"] = "other"
        await self.denied("wrong_candidate")

    async def test_expired_grant(self):
        self.now = self.grant["expires_at"]
        await self.denied("permission_outside_quote")

    async def test_expired_review(self):
        self.receipt["review_expires_at"] = self.now
        await self.denied("quote_or_permission_expired")

    async def test_future_permission(self):
        self.grant["issued_at"] = self.now + 1
        await self.denied("permission_outside_quote")

    async def test_grant_exceeds_slot_ttl(self):
        self.grant["expires_at"] = 1121
        await self.denied("permission_outside_quote")

    async def test_other_account_grant(self):
        self.grant["account_binding"] = "delta-demo-other"
        await self.denied("private_account_mismatch")

    async def test_account_switch_after_proof(self):
        self.after_proof = lambda: setattr(self, "owner", "synthetic-owner-B")
        await self.denied("leverage_or_account_changed")

    async def test_levels_not_the_approved_minimum(self):
        self.grant["proposed_levels_only"] = {"ETHUSD": 5}
        await self.denied("wrong_leverage_targets")

    async def test_open_order(self):
        self.pending = [{"synthetic": True}]
        await self.denied("inventory_changed")

    async def test_position(self):
        self.inventory = [{"size": 1}]
        await self.denied("inventory_changed")

    async def test_second_gate_failed(self):
        self.receipt["checks"]["account_reads_recent"] = False
        await self.denied("other_gate_failed")

    async def test_no_permission(self):
        self.grant = None
        await self.denied("missing_exact_permission")

    async def test_no_margin_only_veto(self):
        self.receipt.pop("margin_review")
        await self.denied("fresh_margin_only_proof_unavailable")

    async def test_environment_switch(self):
        self.env = "india_prod"
        await self.denied("environment_changed")

    async def test_removed_hold(self):
        self.hold.unlink()
        await self.denied("campaign_hold_changed")


if __name__ == "__main__":
    unittest.main()
