"""Additional public witness, financial boundary, usage and orphan ledger regressions."""
from contextlib import ExitStack,closing
from copy import deepcopy
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gzip
import json
import sqlite3
import unittest

import frontier_ioc_capture as capture
import frontier_ioc_evidence as source
import frontier_ioc_guard as guard
import frontier_ioc_operator as op
from frontier_ioc_checks import Checks
from mark_frontier import Tape
from pilot_lifecycle import SYMBOLS


class Scope(unittest.TestCase):
    def test_expired_enrollment_and_public_comparison(self):
        past=1796311500
        pack=json.loads(gzip.decompress((source.ROOT/f"mark_frontier_forward_{past}_public.json.gz").read_bytes()))
        tape=Tape(pack["data"],pack["marks"])
        def options(t):
            row,books=tape.second(t,True)
            _,_,_,marks=tape.evidence(t,True)
            self.assertEqual(row["code"],"LLSL")
            self.assertGreater(D(row["room"]),0)
            return {s:dict(books=[tape.by_id[k] for k in books["symbols"][s]["sequences"]],marks=marks[s]) for s in SYMBOLS}
        original,again=options(past+25),options(past+35)
        terms,reasons,room=source.native_terms(original,again,"LLSL",tape.meta)
        mark=D(again["BTCUSD"]["marks"][0]["price"])
        self.assertEqual(mark-D(terms["BTCUSD"]["target"]),D("270.03666433"))
        self.assertEqual(set(reasons["BTCUSD"]),{"mark_outside_protection","spread_over_30bp_or_crossed"})
        self.assertGreater(room,0)
        with self.assertRaises(ValueError):source.lineage(past,{"slot":past},{})

    def test_exact_and_negative_cap_room_and_margin(self):
        with ExitStack() as sx:
            row={"code":"LLLL","room":"1"}
            caps={s:dict(cap=str(10+i)) for i,s in enumerate(SYMBOLS)}
            sx.enter_context(patch.object(source,"evidence",return_value=(row,{},{},{})))
            sx.enter_context(patch.object(source,"risk",return_value=True))
            endpoint=sx.enter_context(patch.object(source,"native_terms"))
            budget=sx.enter_context(patch.object(source,"reserve",return_value={"margin":10}))
            for room in (D(0),D("-.00001"),D(".00001")):
                endpoint.return_value=(caps,{},room)
                out=source.choose([],{},source.SLOT+25,source.SLOT+35)
                self.assertEqual(out["status"],"cap_reprices_stress_room_to_zero_or_loss" if room<=0 else "public_review_only")
            budget.return_value=None
            out=source.choose([],{},source.SLOT+25,source.SLOT+35)
            self.assertEqual(out["status"],"public_budget_veto")
            self.assertEqual(budget.call_args.args[1],{s:D(caps[s]["cap"]) for s in SYMBOLS})

    def test_boundary_mark_and_moving_advantage(self):
        one={s:dict(books=[dict(bid="100",ask="100.10",bid_contracts="3",ask_contracts="3")],marks=[dict(price="101")]) for s in SYMBOLS}
        meta={s:dict(tick_size=".01",contract_value=".01") for s in SYMBOLS}
        terms,issues,_=source.native_terms(one,one,"LLLL",meta)
        self.assertEqual(issues,{})
        for key in ("stop","target"):
            two=deepcopy(one);two["BTCUSD"]["marks"][0]["price"]=terms["BTCUSD"][key]
            self.assertIn("mark_outside_protection",source.native_terms(one,two,"LLLL",meta)[1]["BTCUSD"])
        two=deepcopy(one);two["XRPUSD"]["books"][0].update(bid="101",ask="101.1")
        self.assertIn("cannot_cross_all_feasible_quotes_at_cap",source.native_terms(one,two,"LLLL",meta)[1]["XRPUSD"])

    def test_witness_prefix_deadline_and_sequence(self):
        t=source.SLOT+25
        anchor=(t-60)*10**9
        run={"start":[anchor,80*10**9]}
        # UTC minus callback host time in [50,100] ms. The latest admissible
        # callback is t*1000-50. It takes a strictly later packet to prove coverage.
        rows=[dict(received_ms=t*1000-100,k=1),dict(received_ms=t*1000-49,k=2)]
        with TemporaryDirectory() as folder,ExitStack() as sx:
            sx.enter_context(patch.object(capture,"FOLDER",Path(folder)))
            sx.enter_context(patch.object(capture,"split",return_value=({},[])))
            oracle=sx.enter_context(patch.object(capture,"Oracle"));oracle.return_value.clock.return_value=(None,(Fraction(50),Fraction(100)))
            sx.enter_context(patch.object(capture,"evidence",return_value=({"room":"1"},None,None,None)))
            def save(n=2,elapsed=2,monodelta=0):
                began=[(t+1)*10**9,141*10**9];late=[(t+elapsed)*10**9,(140+elapsed)*10**9+monodelta]
                p=capture.checkpoint_name("decision",t)
                data=dict(t=t,slot=source.SLOT,phase="decision",study_registration=source.REG_SHA,run_start=run["start"],
                          seq=n,last_ms=rows[n-1]["received_ms"],prefix_sha256=source.prefix_sha(rows[:n]),began=began,payload={"row":{"room":"1"}})
                p.write_text(json.dumps(data));capture.checkpoint_name("decision-saved",t).write_text(json.dumps(
                    dict(t=t,study_registration=source.REG_SHA,sha256=source.file_hash(p),saved=late)))
            save();self.assertEqual(capture.verify_one(t,"decision",rows,run,t+10),{"row":{"room":"1"}})
            with self.assertRaises(ValueError):capture.verify_one(t,"decision",[dict(rows[0],k=0),rows[1]],run,t+10)
            save(1)
            with self.assertRaisesRegex(ValueError,"cutoff"):capture.verify_one(t,"decision",rows,run,t+10)
            save(elapsed=10)
            with self.assertRaisesRegex(ValueError,"Late"):capture.verify_one(t,"decision",rows,run,t+10)
            save(monodelta=12_000_000)
            with self.assertRaisesRegex(ValueError,"Late"):capture.verify_one(t,"decision",rows,run,t+10)
            save();capture.checkpoint_name("decision",t).write_text("{}")
            with self.assertRaises((ValueError,KeyError)):capture.verify_one(t,"decision",rows,run,t+10)
            capture.checkpoint_name("decision",t).unlink()
            with self.assertRaises(FileNotFoundError):capture.observed_candidate(rows,run)

    def test_quota_boundaries_and_owner_pause(self):
        with TemporaryDirectory() as folder,ExitStack() as sx:
            root=Path(folder);flag=root/"legacy_hold";flag.touch();sx.enter_context(patch.object(guard,"PRIVATE",root))
            sx.enter_context(patch.object(guard,"HOLDS",(flag,)));sx.enter_context(patch.multiple(guard.common,DIRECTORY=root,IOC_DIRECTORY=root))
            now=source.SLOT+40
            def put(weekly,hour=None,ago=0):
                b=dict(primary=dict(windowDurationMins=10080,usedPercent=weekly),secondary=None)
                if hour is not None:b["secondary"]=dict(windowDurationMins=300,usedPercent=hour)
                (root/"lead-attendance.json").write_text(json.dumps(dict(study=source.STUDY,registration=source.REG_SHA,slot=source.SLOT,checked_at=now-ago,usage=dict(ordinaryUsageAllowed=True,rateLimitsByLimitId={"codex":b}))))
            put(84);self.assertTrue(guard.quota_and_holds(now))
            for weekly,hour,ago in ((85,None,0),(50,85,0),(84,84,61),(float("nan"),None,0)):
                put(weekly,hour,ago)
                with self.assertRaises(ValueError):guard.quota_and_holds(now)
            put(30);(root/"ENTRY_HOLD").touch()
            with self.assertRaises(ValueError):guard.quota_and_holds(now)

    def test_orphan_blocks_start_and_wrong_account(self):
        with TemporaryDirectory() as folder:
            root=Path(folder);p=root/"receipts.sqlite";journal=root/"lifecycle.sqlite"
            with closing(sqlite3.connect(p)) as conn:
                for stmt in ("CREATE TABLE owner(account)", "CREATE TABLE attempts(id,request)","CREATE TABLE children(id,parent,product)",
                             "INSERT INTO owner VALUES ('delta-demo-a')"):
                    conn.execute(stmt)
                conn.commit()
                op.orphan_guard(journal,p,"delta-demo-a")
                with self.assertRaises(ValueError):op.orphan_guard(journal,p,"delta-demo-b")
                conn.execute("INSERT INTO attempts VALUES ('example','{}')");conn.commit()
                with self.assertRaisesRegex(ValueError,"Orphan"):op.orphan_guard(journal,p,"delta-demo-a")

    def test_foreign_prior_batch_or_unsettled_hold(self):
        with TemporaryDirectory() as folder,ExitStack() as sx:
            root=Path(folder);prior=root/"passive";prior.mkdir();other=root/"r6";old={"account":"delta-demo-a","phase":"complete","candidate":"x","commands":[]}
            journal=prior/"lifecycle.sqlite";settled=prior/"settlement.json"
            sx.enter_context(patch.multiple(op.common,PRIVATE=root,DIRECTORY=prior,IOC_DIRECTORY=other,JOURNAL=journal,IOC_JOURNAL=other/"lifecycle.sqlite"))
            sx.enter_context(patch.object(op.common,"previous",side_effect=lambda p:old if p==journal else None))
            sx.enter_context(patch.object(op,"read_receipts",return_value=({},{})))
            with self.assertRaisesRegex(ValueError,"audited recovery"):op.previous_studies("delta-demo-a")
            legs={s:{"status":"never_submitted","net_usd":None} for s in SYMBOLS}
            result=dict(status="verified",family="x",legs=legs,verified_roundtrips=0,net_usd=None)
            settled.write_text(json.dumps(result))
            op.previous_studies("delta-demo-a")
            with self.assertRaisesRegex(ValueError,"audited recovery"):op.previous_studies("delta-demo-other")
            result["verified_roundtrips"]=1;settled.write_text(json.dumps(result))
            with self.assertRaisesRegex(ValueError,"round trips"):op.previous_studies("delta-demo-a")

    def test_private_product_and_all_earlier_marks(self):
        for mutate in ("tick","mark"):
            f=Checks("test_private_mark_beyond_target_strictness")
            try:
                f.setUp()
                original=f.source
                def changed(now):
                    d=original(now)
                    if mutate=="tick":d["product_specs"]["BTCUSD"]["tick_size"]="0.05"
                    else:d["bracket_marks"]["BTCUSD"].append("100000")
                    return d
                f.source=changed
                with self.assertRaisesRegex(ValueError,"product mismatch" if mutate=="tick" else "Native mark"):f.go("preview")
                self.assertFalse(f.fx.calls_made)
            finally:f.doCleanups()


if __name__=="__main__":unittest.main(defaultTest="Scope")
