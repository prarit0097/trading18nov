"""R6 isolated margin checks. No credentials, network, orders or account settings."""
import asyncio
from contextlib import ExitStack, closing
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ioc_margin as margin
import ioc_pilot_checks
from ioc_pilot import RULE, RULE_HASH, registration, stable_batch_id
from pilot_delta_broker import wallet_identity


class Checks(unittest.TestCase):
    def setUp(self):
        st=ExitStack();self.addCleanup(st.close)
        root=Path(st.enter_context(tempfile.TemporaryDirectory()))
        self.journal=root/"margin-settings.sqlite"
        holds=root/"legacy_hold";holds.touch()
        st.enter_context(patch.multiple(margin.common,ACCOUNT_MUTEX=root/"guard",JOURNAL=root/"old",
                                       IOC_JOURNAL=root/"ioc-state",IOC_DIRECTORY=root))
        st.enter_context(patch.object(margin.live,"HOLDS",(holds,)))
        model=ioc_pilot_checks.PilotChecks("test_frozen_signed_price_plan")
        model.setUp()
        self.slot=model.slot
        self.now=self.slot+2
        account=wallet_identity([{"user_id":"fixture"}])
        b=registration(account,self.slot)
        valid=dict(slot=self.slot,features=model.features,bars=model.bars,received=self.now,digest="a"*64,
                   sides={s:1 if i%2==0 else -1 for i,s in enumerate(margin.SYMBOLS)},
                   books={s:dict(bid=m["bid"],ask=m["ask"]) for s,m in model.markets.items()})
        self.signal=valid
        source=lambda binding,now:deepcopy(self.signal)
        st.enter_context(patch.object(margin,"unpack",source))
        self.view=dict(account=account,environment="india_testnet",asof=self.now,complete=True,available="90.00",
                       daily_loss="0",daily_postings_linked=True,foreign_activity=False,
                       legs={s:dict(attributable=True,entry_state="absent",filled=0,exited=0,position=0,brackets=[])
                             for s in margin.SYMBOLS},
                       markets={s:dict(m,tick=m["tick_size"],taker_fee=m["taker_commission_rate"])
                                for s,m in model.markets.items()})
        self.view["markets"]["ETHUSD"]["leverage"]=1
        self.broker=SimpleNamespace(account=account,binding=b,batch_id=stable_batch_id(b),
             digest="a"*64,signal_sides=valid["sides"].copy(),source=source,permission=(RULE,RULE_HASH),write=True,
             snapshot=lambda seed:deepcopy(self.view),run=lambda callback:asyncio.run(callback(self.call)))
        self.sent=[]
        self.mode="success"
        self.owner="fixture"

    async def call(self,name,args):
        if name=="get_connection_status":
            return dict(environment="india_testnet",account_tools_available=True,trading_tools_available=True)
        if name=="get_wallet_balances":
            return dict(result=[dict(user_id=self.owner,asset_symbol="USD",available_balance=self.view["available"])])
        if name=="get_margined_positions":
            return dict(result=[{"size":3}] if self.mode=="new_position" else [],meta={"after":None})
        if name=="get_open_orders":
            return dict(result=[{"id":"fixture-order"}] if self.mode=="new_order" else [],meta={"after":None})
        pid=args["product_id"]
        s=next(s for s,m in self.view["markets"].items() if m["product_id"]==pid)
        market=self.view["markets"][s]
        if name=="get_product_leverage":
            if self.mode=="expire": self.now+=4
            return dict(result=dict(product_id=pid,leverage=market["leverage"],user_id=self.owner))
        if name=="set_product_leverage":
            self.sent.append((s,dict(args)))
            if self.mode in ("success","applied_timeout"):
                market["leverage"]=int(args["leverage"])
            if self.mode in ("applied_timeout","unknown_timeout"):
                raise TimeoutError("simulated lost acknowledgement")
            return dict(result={})
        self.fail("Unexpected exchange operation: "+name)

    def preview(self):
        return margin.preview(self.broker,lambda:self.now)

    def grant(self):
        review=self.preview()
        self.assertEqual(review["status"],"margin_only_review")
        return dict(review,approved=True,issued_at=self.now,expires_at=review["deadline"])

    def adjust(self,g):
        with margin.account_guard() as lease:
            return margin.adjust_locked(self.broker,self.journal,g,lease,lambda:self.now)

    def test_minimal_eth_and_verified_readback(self):
        g=self.grant()
        self.assertEqual(g["target_levels"],{"ETHUSD":2}); self.assertFalse(self.sent)
        answer=self.adjust(g)
        self.assertEqual(answer,dict(status="settings_verified_new_full_plan_required",verified_symbols=["ETHUSD"],
                                    setting_requests=1,orders_submitted=0))
        self.assertEqual(self.preview()["status"],"current_levels_pass")
        self.assertEqual(self.sent,[("ETHUSD",{"product_id":2,"leverage":"2"})])

    def test_timeout_verified(self):
        g=self.grant();self.mode="applied_timeout"
        self.assertEqual(self.adjust(g)["verified_symbols"],["ETHUSD"]);self.assertEqual(len(self.sent),1)

    def test_unknown_timeout_no_retry(self):
        g=self.grant();self.mode="unknown_timeout"
        self.assertEqual(self.adjust(g)["status"],"setting_outcome_unverified_reconcile_only")
        self.assertEqual(self.adjust(g)["status"],"prior_attempt_reconcile_only");self.assertEqual(len(self.sent),1)

    def test_fixed_grant(self):
        for key,val in (("scope","other"),("slot",self.slot+300),("approved",False),("digest","b"*64),
                        ("account","bad"),("target_levels",{"ETHUSD":5}),("old_levels",{}),("sides",{}),
                        ("expires_at",self.now-1)):
            with self.subTest(key=key):
                g=self.grant();g[key]=val
                with self.assertRaises(ValueError): self.adjust(g)
        self.assertFalse(self.sent)

    def test_other_gate(self):
        for action in [
          lambda: self.view.update(foreign_activity=True),
          lambda: self.view.update(daily_postings_linked=False),
          lambda: self.view["markets"]["SOLUSD"].update(bid_size=0,ask_size=0),
          lambda: self.view["markets"]["BTCUSD"].update(mark=1),
          lambda: self.view["markets"]["ETHUSD"].update(leverage=3),
          lambda: self.view["legs"]["SOLUSD"].update(position=1),
          lambda: self.view["markets"]["ETHUSD"].update(mark_at=self.now-4),
          lambda: self.view["markets"]["BTCUSD"].update(bid="50005",ask="50005.0001"),
        ]:
            saved=deepcopy(self.view);action()
            with self.assertRaises(ValueError):self.preview()
            self.view=saved
        self.view["daily_loss"]=29
        self.assertEqual(self.preview()["status"],"no_eligible_margin_adjustment")
        self.assertFalse(self.sent)

    def test_missing_lease_and_expired_during_read(self):
        g=self.grant()
        with self.assertRaises(ValueError):margin.adjust_locked(self.broker,self.journal,g,object(),lambda:self.now)
        self.mode="expire"
        self.assertEqual(self.adjust(g)["status"],"setting_or_evidence_unverified_reconcile_only")
        self.assertFalse(self.sent)

    def test_wrong_owner(self):
        g=self.grant();self.owner="other"
        self.assertEqual(self.adjust(g)["status"],"setting_or_evidence_unverified_reconcile_only")
        self.assertFalse(self.sent)

    def test_source_changed(self):
        self.signal["digest"]="c"*64
        with self.assertRaises(ValueError):self.preview()
        self.assertFalse(self.sent)

    def test_order_changes_during_confirmation(self):
        g=self.grant();self.mode="new_order"
        self.assertEqual(self.adjust(g)["status"],"setting_or_evidence_unverified_reconcile_only")
        self.assertFalse(self.sent)

    def test_position_changes_during_confirmation(self):
        g=self.grant();self.mode="new_position"
        self.assertEqual(self.adjust(g)["status"],"setting_or_evidence_unverified_reconcile_only")
        self.assertFalse(self.sent)

    def test_multiple_adjustments_recheck_and_record_each_intent(self):
        import sqlite3
        for symbol in ("BTCUSD","SOLUSD"):
            self.view["markets"][symbol]["leverage"]=1
        g=self.grant()
        self.assertEqual(len(g["target_levels"]),3)
        self.assertEqual(len(self.adjust(g)["verified_symbols"]),3)
        with closing(sqlite3.connect(self.journal)) as journal:
            stored=journal.execute("select symbol,target,state from settings").fetchall()
        self.assertTrue(all(state=="verified" for _,_,state in stored))
        self.assertEqual({s:t for s,t,_ in stored},g["target_levels"])

    def test_current_margin_pass_returns_no_setting_review(self):
        self.view["available"]="150"
        self.assertEqual(self.preview()["status"],"current_levels_pass");self.assertFalse(self.sent)


if __name__=="__main__":
    unittest.main()
