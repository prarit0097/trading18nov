"""Offline tests with an injected broker. Run with python -B pilot_lifecycle_checks.py."""
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pilot_lifecycle import Pilot, SYMBOLS, VALUES, opposite, signed


class FakeBroker:
    def __init__(self):
        self.time = 1000
        self.lag = 0
        self.foreign = False
        self.loss = 0
        self.available = 136.8
        self.requests = []
        self.commands = {}
        self.legs = {s:dict(entry_state="absent",filled=0,exited=0,first_fill=None,
                            position=0,attributable=True,brackets=[]) for s in SYMBOLS}
        self.prices = dict(BTCUSD="50000", ETHUSD="1200", SOLUSD="30", XRPUSD="1")
        self.tick = dict(BTCUSD=".1", ETHUSD=".05", SOLUSD=".0001", XRPUSD=".0001")
        self.lose_ack = False
        self.missing_ack = False
        self.rejected = set()
        self.cancel_race = False
        self.partial_close = False

    def snapshot(self, batch):
        markets = {}
        for idx,s in enumerate(SYMBOLS,1):
            p,tick = D(self.prices[s]),D(self.tick[s])
            markets[s] = dict(bid=str(p-tick),ask=str(p+tick),mark=str(p),timestamp=self.time,
                              tick=str(tick),contract_value=str(VALUES[s]),leverage=5,
                              operational=True,linear_usd=True,taker_fee=".0005",product_id=idx)
        return dict(account="demo-fixture",environment="india_testnet",complete=True,
                    asof=self.time-self.lag,foreign_activity=self.foreign,available=self.available,
                    daily_loss=self.loss,markets=markets,legs=deepcopy(self.legs),commands=self.commands.copy())

    def entry(self,s):
        return next(r for r in self.requests if r["kind"]=="entry" and r["symbol"]==s)

    def protect(self,s):
        e,leg=self.entry(s),self.legs[s]
        rem=leg["filled"]-leg["exited"]
        leg["brackets"] = [
            dict(id=e["id"]+kind,parent_client_id=e["id"],product_id=e["product_id"],
                 bracket_order=True,reduce_only=True,side=opposite(e["side"]),state="pending",
                 unfilled_size=rem,stop_trigger_method="mark_price",stop_order_type=kind,stop_price=e[key])
            for kind,key in [("stop_loss_order","bracket_stop_loss_price"),
                             ("take_profit_order","bracket_take_profit_price")] if rem]

    def fill(self,s,n):
        e,leg=self.entry(s),self.legs[s]
        if not leg["filled"]:
            leg["first_fill"]=self.time
        leg["filled"]+=n
        leg["position"]+=signed(e["side"])*n
        if leg["filled"]==3:
            leg["entry_state"]="filled"
            leg["terminal_at"]=self.time
            self.commands[e["id"]]="terminal"
        self.protect(s)

    def dispatch(self,c):
        assert c["id"] not in self.commands and c["account"]=="demo-fixture"
        self.requests.append(c)
        s=c["symbol"];leg=self.legs[s]
        self.commands[c["id"]]="terminal"
        if self.missing_ack:
            self.commands[c["id"]]="unknown"
            self.missing_ack=False
            raise TimeoutError("no authoritative acceptance or absence")
        if c["kind"]=="entry":
            assert self.time<c["dispatch_before"] and c["time_in_force"]=="gtc" and c["post_only"] and not c["reduce_only"]
            leg["entry_state"]="rejected" if s in self.rejected else "open"
            if leg["entry_state"]=="open":
                self.commands[c["id"]]="active"
        elif c["kind"]=="cancel_entry":
            if self.cancel_race:
                self.cancel_race=False
                self.fill(s,1)
            leg["entry_state"]="cancelled"
            leg["terminal_at"]=self.time
            self.commands[c["target_id"]]="terminal"
        elif c["kind"].startswith("cancel_bracket_"):
            leg["brackets"]=[b for b in leg["brackets"] if b["id"]!=c["target_order_id"]]
        else:
            assert c["kind"]=="close" and c["reduce_only"]
            assert (c["side"]=="sell")==(leg["position"]>0) and c["size"] <= abs(leg["position"])
            n=1 if self.partial_close else c["size"]
            self.partial_close=False
            leg["exited"]+=n
            leg["last_exit"]=self.time
            leg["position"]+=signed(c["side"])*n
            self.protect(s)
        if self.lose_ack:
            self.lose_ack=False
            raise TimeoutError("accepted but response lost")


class PilotChecks(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"pilot.sqlite"
        self.b=FakeBroker()
        self.p=Pilot(self.db,self.b,account="demo-fixture",permission=("candidate","v1"),clock=lambda:self.b.time)
        self.q={s:dict(symbol=s,contracts=3,side=("buy" if i%2==0 else "sell"),
                       limit=self.b.prices[s],asof=1000) for i,s in enumerate(SYMBOLS)}

    def start(self):
        return self.p.start("batch","candidate","v1",self.q,1000,expires_at=1060)

    def tick(self,t):
        self.b.time=t
        return self.p.step("batch",t)

    def drain(self,t):
        for _ in range(24):
            state=self.tick(t)
            if state["phase"]=="complete":
                return state
        self.fail("Unfinished rollback")

    def test_admission(self):
        for property,value in [("permission",None),("permission",("candidate","v2"))]:
            setattr(self.p,property,value)
            with self.assertRaises(ValueError):self.start()
        self.p.permission=("candidate","v1")
        for attr,bad in [("available",1),("loss",29.9),("lag",16),("foreign",True)]:
            original=getattr(self.b,attr);setattr(self.b,attr,bad)
            with self.assertRaises(ValueError):self.start()
            setattr(self.b,attr,original)
        self.q["BTCUSD"]["asof"]=980
        with self.assertRaises(ValueError):self.start()
        self.q["BTCUSD"]["asof"]=1000
        self.start()
        with self.assertRaises(ValueError):
            self.p.start("different","candidate","v1",self.q,1000,expires_at=1060)
        self.b.foreign=True
        self.assertEqual(self.tick(1000)["phase"],"complete")
        self.assertFalse(self.b.requests)

    def test_same_second_ticks_and_fractional_clock_regression(self):
        self.start()
        self.b.time=1001.125
        first=self.p.step("batch",1001)
        self.b.time=1001.5
        second=self.p.step("batch",1001)
        self.assertGreater(second["last_step"], first["last_step"])
        self.b.time=1001.625
        self.assertEqual(self.p.step("batch",self.b.time)["last_step"], self.b.time)
        self.b.time=1001.375
        with self.assertRaisesRegex(ValueError,"backwards|stale"):
            self.p.step("batch",1001)
        self.assertEqual(len(self.b.requests),3)

    def test_complete_mixed_basket_and_first_fill_deadline(self):
        self.start()
        for i,s in enumerate(SYMBOLS):
            self.tick(1001+i)
            self.b.fill(s,3)
        self.assertEqual(self.tick(1059)["phase"],"holding")
        self.assertEqual(self.tick(1600)["phase"],"holding")
        self.b.partial_close=True
        self.p=Pilot(self.db,self.b,account="demo-fixture",clock=lambda:self.b.time)  # rollback stays enabled
        state=self.drain(1601)
        self.assertEqual(state["deadline"],1601)
        self.assertEqual(state["hold_timing"],"verified_within_hold")
        exits=[x for x in self.b.requests if x["kind"]=="close"]
        self.assertEqual([x["size"] for x in exits if x["symbol"]=="BTCUSD"],[3,2])
        self.assertTrue(all(l["position"]==0 for l in self.b.legs.values()))
        self.assertEqual(len([x for x in self.b.requests if x["kind"]=="entry"]),4)
        self.assertEqual(self.tick(1610)["phase"],"complete")

    def test_partial_ttl_cancel_fill_race(self):
        self.start()
        for i in range(4):self.tick(1000+i)
        self.b.fill("ETHUSD",1)
        self.assertFalse(any(c["kind"]=="close" for c in self.b.requests))
        self.assertEqual(self.tick(1059)["phase"],"entry")
        self.b.cancel_race=True
        self.drain(1060)
        rows=[(x["symbol"],x["side"],x["size"]) for x in self.b.requests if x["kind"]=="close"]
        self.assertCountEqual(rows,[("ETHUSD","buy",1),("BTCUSD","sell",1)])
        self.assertEqual(sum(x["kind"]=="cancel_entry" for x in self.b.requests),4)

    def test_unknown_receipt_is_never_reissued(self):
        self.start();self.b.lose_ack=True
        with self.assertRaises(TimeoutError):self.tick(1001)
        self.p=Pilot(self.db,self.b,account="demo-fixture",permission=("candidate","v1"),clock=lambda:self.b.time)
        self.tick(1002)
        self.assertEqual([c["symbol"] for c in self.b.requests],["BTCUSD","ETHUSD"])
        self.b.missing_ack=True
        with self.assertRaises(TimeoutError):self.tick(1003)
        self.drain_known_or_wait(1060)
        self.assertEqual(len([c for c in self.b.requests if c["kind"]=="entry"]),3)
        missing=self.b.entry("SOLUSD")["id"]
        self.b.commands[missing]="absent"
        self.assertEqual(self.tick(1060)["phase"],"complete")

    def drain_known_or_wait(self,t):
        for _ in range(10):self.tick(t)
        self.assertNotEqual(self.tick(t)["phase"],"complete")

    def test_rejection_and_foreign_inventory(self):
        self.start();self.b.rejected.add("ETHUSD")
        self.tick(1000);self.b.fill("BTCUSD",1)
        self.tick(1001)
        self.b.legs["BTCUSD"]["position"]=2
        self.b.legs["BTCUSD"]["attributable"]=False
        self.drain_known_or_wait(1002)
        self.assertFalse(any(c["kind"]=="close" for c in self.b.requests))
        self.assertEqual(len([c for c in self.b.requests if c["kind"]=="entry"]),2)
        self.b.legs["BTCUSD"].update(position=1,attributable=True)
        self.drain(1003)
        self.assertEqual(self.b.requests[-1]["size"],1)

    def test_unprotected_fill_aborts_and_reconciles(self):
        self.start();self.tick(1000);self.b.fill("BTCUSD",2)
        self.b.legs["BTCUSD"]["brackets"]=[]
        self.drain(1001)
        self.assertEqual([r["kind"] for r in self.b.requests],["entry","cancel_entry","close"])

    def test_late_supervisor_never_claims_on_time_cancellation(self):
        self.start()
        for i in range(4):self.tick(1000+i)
        state=self.drain(1075)
        self.assertEqual(state["quote_timing"],"late")

    def test_unknown_reduction_ack_and_orphaned_protection(self):
        self.start();self.tick(1000);self.b.fill("BTCUSD",1)
        orphans=deepcopy(self.b.legs["BTCUSD"]["brackets"])
        self.tick(1060)   # cancel outstanding parent
        self.b.lose_ack=True
        with self.assertRaises(TimeoutError):self.tick(1060)
        self.b.legs["BTCUSD"]["brackets"]=orphans
        self.p=Pilot(self.db,self.b,account="demo-fixture",clock=lambda:self.b.time)
        state=self.drain(1061)
        self.assertEqual(state["phase"],"complete")
        self.assertEqual(sum(c["kind"]=="close" for c in self.b.requests),1)
        self.assertEqual(sum(c["kind"].startswith("cancel_bracket_") for c in self.b.requests),2)

    def test_unrelated_bracket_remains_for_operator(self):
        self.start();self.tick(1000);self.b.fill("BTCUSD",1)
        self.tick(1060);self.tick(1060)
        self.b.legs["BTCUSD"]["brackets"]=[dict(id="external",parent_client_id="different",
                                               product_id=1,bracket_order=True,reduce_only=True)]
        self.drain_known_or_wait(1061)
        self.assertFalse(any(c["kind"].startswith("cancel_bracket_") for c in self.b.requests))

    def test_stale_account_snapshot_does_not_emit_command(self):
        self.start();self.tick(1000)
        self.b.lag=20
        with self.assertRaises(ValueError):self.tick(1005)
        self.assertEqual(len(self.b.requests),1)

    def test_late_start_preserves_registered_expiry(self):
        self.b.time=1008
        state=self.p.start("batch","candidate","v1",self.q,1008,expires_at=1060)
        self.assertEqual(state["expiry"],1060)
        self.tick(1009)
        self.assertEqual(self.b.requests[0]["cancel_at"],1060)

    def test_post_fetch_time_and_final_dispatch_cutoff(self):
        self.start()
        self.b.time=1003
        state=self.p.step("batch",1000)
        self.assertEqual(state["last_asof"],1003)
        self.assertEqual(len(self.b.requests),1)
        # Snapshot is freshly observed at 1059; persistence takes the request past expiry.
        self.b.time=1059
        clocks=iter((1059.5,1060.01))
        self.p.clock=lambda:next(clocks)
        state=self.p.step("batch",1059)
        self.assertEqual(state["phase"],"rollback")
        self.assertEqual(len(state["commands"]),1)
        self.assertEqual(len(self.b.requests),1)


if __name__=="__main__":
    unittest.main()
