"""End-to-end checks of the opt-in R6 supervisor path on an isolated fake venue."""
from contextlib import ExitStack
from unittest.mock import patch
import unittest

import ioc_live_checks as existing
import ioc_live_study as live
import ioc_margin


class SupervisorMarginChecks(unittest.TestCase):
    def setUp(self):
        self.harness=existing.EndToEnd("test_mixed_fully_filled_basket_and_deadline_settlement")
        self.addCleanup(self.harness.doCleanups)
        self.harness.setUp()
        self.fx=self.harness.fx
        self.fx.wallet[0]["available_balance"]="90"
        self.levels={1:5,2:1,3:5,4:5}
        self.events=[]
        self.setter_mode="ok"
        self.refuse_replan=False
        self.slot=self.harness.slot
        self.source=lambda b,t:dict(self.harness.source(b,t),slot=self.slot)
        overrides=ExitStack();self.addCleanup(overrides.close)
        overrides.enter_context(patch.object(ioc_margin,"unpack",self.source))
        original_call=self.fx.call
        async def instrument(name,args):
            if name=="get_product_leverage":
                pid=args["product_id"]
                return dict(result=dict(user_id=17,product_id=pid,leverage=self.levels[pid]))
            if name=="set_product_leverage":
                self.events.append(("setting",args["product_id"],args["leverage"]))
                self.assertEqual(args,{"product_id":2,"leverage":"2"})
                if self.setter_mode in ("ok","ack_lost_after"):
                    self.levels[2]=2
                if self.setter_mode.startswith("ack_lost"):
                    raise TimeoutError("synthetic lost reply")
                return dict(result={})
            if name=="place_order":
                self.events.append(("order",args["product_id"],args["reduce_only"]))
            return await original_call(name,args)
        self.fx.call=instrument
        saved_initial=live.initial
        def tracked_initial(broker,signal,clock):
            if isinstance(broker,live.ArmedIOC):
                self.events.append(("fresh_initial",self.levels[2]))
                if self.refuse_replan and self.levels[2]==2:
                    raise ValueError("Synthetic changed portfolio after adjustment")
            return saved_initial(broker,signal,clock)
        overrides.enter_context(patch.object(live,"initial",tracked_initial))

    def execute(self,mode="arm",**kwargs):
        return live.execute(self.fx,self.slot,mode,clock=lambda:self.fx.now,source=self.source,**kwargs)

    def setters(self):
        return [event for event in self.events if event[0]=="setting"]

    def test_default_arm_cannot_change_leverage(self):
        with self.assertRaisesRegex(ValueError,"Cash or loss reserve insufficient"):
            self.execute()
        self.assertFalse(self.setters());self.assertFalse(self.fx.calls_made)
        self.assertFalse((live.common.IOC_DIRECTORY/"margin-settings.sqlite").exists())

    def test_preview_with_opt_in_stays_read_only(self):
        with self.assertRaisesRegex(ValueError,"Cash or loss reserve insufficient"):
            self.execute("preview",allow_margin=True)
        self.assertFalse(self.setters());self.assertFalse(self.fx.calls_made)

    def test_explicit_arm_changes_only_eth_then_replans(self):
        outcome=self.execute(allow_margin=True)
        self.assertEqual(outcome["verified_roundtrips"],4)
        self.assertEqual(self.setters(),[("setting",2,"2")])
        self.assertLess(self.events.index(("setting",2,"2")),self.events.index(("fresh_initial",2)))
        first_entry=next(i for i,v in enumerate(self.events) if v[0]=="order")
        self.assertLess(self.events.index(("fresh_initial",2)),first_entry)
        self.assertEqual(self.execute("recover",allow_margin=True),outcome)
        self.assertEqual(len(self.setters()),1)
        self.assertEqual(len(self.fx.calls_made),8)

    def test_verified_setting_cannot_bypass_refused_fresh_plan(self):
        self.refuse_replan=True
        with self.assertRaisesRegex(ValueError,"changed portfolio"):
            self.execute(allow_margin=True)
        self.assertEqual(self.setters(),[("setting",2,"2")])
        self.assertIn(("fresh_initial",2),self.events)
        self.assertFalse(self.fx.calls_made)

    def test_unknown_setting_reply_durable_on_next_arm(self):
        self.setter_mode="ack_lost_before"
        first=self.execute(allow_margin=True)
        self.assertEqual(first["status"],"setting_outcome_unverified_reconcile_only")
        self.assertEqual(self.execute(allow_margin=True)["status"],"prior_attempt_reconcile_only")
        self.assertEqual(self.setters(),[("setting",2,"2")])
        self.assertFalse(self.fx.calls_made)

    def test_lost_ack_with_confirmed_value_runs_one_new_plan(self):
        self.setter_mode="ack_lost_after"
        outcome=self.execute(allow_margin=True)
        self.assertEqual(outcome["verified_roundtrips"],4)
        self.assertEqual(len(self.setters()),1)
        self.assertEqual(self.events.count(("fresh_initial",2)),1)

    def test_affordable_batch_avoids_setting_even_when_opted_in(self):
        self.fx.wallet[0]["available_balance"]="300"
        outcome=self.execute(allow_margin=True)
        self.assertEqual(outcome["verified_roundtrips"],4)
        self.assertFalse(self.setters())


if __name__=="__main__":
    unittest.main()
