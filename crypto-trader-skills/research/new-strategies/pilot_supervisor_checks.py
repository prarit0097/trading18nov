"""Regression tests covering the user-facing demo pilot command. All private calls are injected."""
from contextlib import ExitStack, closing, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import pilot_supervisor as runner
from pilot_delta_broker_checks import Fixture, NOW
from pilot_lifecycle import SYMBOLS


class TestRunner(TestCase):
    def setUp(self):
        import asyncio
        ctx=ExitStack()
        self.addCleanup(ctx.close)
        root=Path(ctx.enter_context(TemporaryDirectory()))
        self.fx=Fixture()
        self.fx.request=lambda action:asyncio.run(action(self.fx.call))
        self.slot=NOW-64
        self.digest="ab"*32
        self.report=dict(status="ready_for_review",family=runner.RULE,slot=self.slot,
            decision_and_placement_digest=self.digest,expiry_utc_epoch=self.slot+120,
            checked_at_utc=datetime.fromtimestamp(NOW,timezone.utc).isoformat(),review_expires_at=NOW+2,
            legs={s:dict(side="buy",contracts=3,post_only=True,limit=str(p))
                  for s,p in zip(SYMBOLS,self.fx.prices)},reasons=[])
        ctx.enter_context(patch.multiple(runner,DIRECTORY=root,JOURNAL=root/"journal.sqlite",
            RECEIPTS=root/"receipts.sqlite",ACCOUNT_MUTEX=root/"mutex",IOC_JOURNAL=root/"ioc.sqlite",HOLDS=(root/"old_hold",)))
        (root/"old_hold").touch()
        ctx.enter_context(patch.object(runner,"newest",return_value=({"slot":self.slot},{},self.digest)))
        ctx.enter_context(patch.object(runner,"original",return_value=None))
        async def review(call,ledger): return self.report
        ctx.enter_context(patch.object(runner,"passive_preflight",review))
        self.out=ctx.enter_context(redirect_stdout(StringIO()))
        from functools import partial
        clock=lambda:self.fx.now
        ctx.enter_context(patch.object(runner,"Pilot",partial(runner.Pilot,clock=clock)))
        ctx.enter_context(patch.object(runner,"DeltaPilotBroker",partial(runner.DeltaPilotBroker,clock=clock)))
        ctx.enter_context(patch.object(runner.time,"time",clock))
        def sleep(_):
            self.fx.now+=2 if len(self.fx.writes)<4 else 60
        ctx.enter_context(patch.object(runner,"supervise",partial(runner.supervise,clock=clock,sleep=sleep)))

    def test_preview_never_creates_a_trial(self):
        runner.run(self.fx,"preview",None)
        self.assertFalse(runner.JOURNAL.exists())
        self.assertFalse(self.fx.writes)

    def test_normal_path_and_second_arm_after_completion(self):
        runner.run(self.fx,"arm",self.slot)
        self.assertEqual([name for name,_ in self.fx.writes],["place_order"]*4+["cancel_order"]*4)
        self.assertEqual(runner.previous(runner.JOURNAL)["phase"],"complete")
        runner.run(self.fx,"arm",self.slot)
        runner.run(self.fx,"recover",None)
        self.assertEqual(len(self.fx.writes),8)

    def test_stale_receipt_and_wrong_slot(self):
        self.report["review_expires_at"]=NOW
        with self.assertRaises(ValueError): runner.run(self.fx,"arm",self.slot)
        with self.assertRaises(ValueError): runner.run(self.fx,"arm",self.slot+300)
        self.assertFalse(self.fx.writes)

    def test_foreign_study_journal_blocks_new_cohort(self):
        import sqlite3, json
        with closing(sqlite3.connect(runner.IOC_JOURNAL)) as db, db:
            db.execute("CREATE TABLE batches (state TEXT)")
            db.execute("INSERT INTO batches VALUES(?)",(json.dumps(dict(phase="rollback")),))
        with self.assertRaisesRegex(ValueError,"Other registered study"):
            runner.run(self.fx,"arm",self.slot)
        self.assertFalse(self.fx.writes)

    def test_empty_recover_and_missing_hold(self):
        runner.run(self.fx,"recover",None)
        runner.HOLDS[0].unlink()
        with self.assertRaises(ValueError): runner.run(self.fx,"arm",self.slot)
        self.assertFalse(self.fx.writes)


if __name__=="__main__":
    main()
