"""No-network checks of the future study scope, market guards, private lifecycle and recovery."""
from contextlib import ExitStack,redirect_stdout
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import frontier_ioc_guard as g
import frontier_ioc_operator as op
from frontier_ioc_evidence import SLOT,REG_SHA,lineage,native_terms,registration
from ioc_live_checks import Venue
from ioc_pilot import price_cap
from pilot_lifecycle import SYMBOLS,VALUES


class Market(Venue):
    code="LLSL"
    adjustment=D(".006")
    async def call(self,name,args):
        response=await super().call(name,args)
        if name=="get_ticker":
            i=SYMBOLS.index(args["symbol"]);side=1 if self.code[i]=="L" else -1
            response["result"]["mark_price"]=str(D(self.prices[i])*(1+side*self.adjustment))
        return response


class Checks(unittest.TestCase):
    def setUp(self):
        closer=ExitStack();self.addCleanup(closer.close)
        self.fx=Market()
        self.fx.now=SLOT+38
        self.root=Path(closer.enter_context(TemporaryDirectory()))
        self.output=closer.enter_context(redirect_stdout(StringIO()))
        private=self.root/"frontier";r6=self.root/"r6";passive=self.root/"passive";flag=self.root/"hold";flag.touch()
        closer.enter_context(patch.object(g,"PRIVATE",private))
        closer.enter_context(patch.object(g,"HOLDS",(flag,)))
        closer.enter_context(patch.multiple(op.common,PRIVATE=self.root,DIRECTORY=passive,JOURNAL=passive/"lifecycle.sqlite",IOC_DIRECTORY=r6,
                                           IOC_JOURNAL=r6/"lifecycle.sqlite",ACCOUNT_MUTEX=self.root/"account-share",HOLDS=(flag,)))
        self.fx.run=lambda action:action(self.fx.call)
        original=op.common.supervise;self.steps=0
        def wait(n):
            self.steps+=1
            if self.steps>45:raise AssertionError("Synthetic run stuck: "+self.output.getvalue())
            if self.fx.first and sum(not q["reduce_only"] for _,q in self.fx.calls_made)==4 and self.fx.now<self.fx.first+600:
                self.fx.now=self.fx.first+600
            else:self.fx.now+=1
        def supervise(pilot,state,*,allow_entries,clock):
            return original(pilot,state,allow_entries=allow_entries,clock=clock,sleep=wait)
        closer.enter_context(patch.object(op.common,"supervise",supervise))
        self.allow=lambda now:True
        self.revise=False

    def source(self,now):
        current={};nm={}
        for i,(s,c) in enumerate(zip(SYMBOLS,self.fx.code)):
            side=1 if c=="L" else -1;p=D(self.fx.prices[i]);tick=D(self.fx.ticks[i])
            px=price_cap(side,p,p+tick,tick)
            current[s]=dict(side="buy" if side==1 else "sell",cap=str(px))
            nm[s]=dict(marks=[dict(price=str(p*(1+side*self.fx.adjustment)))])
        digest="a"*64 if not self.revise or not self.fx.calls_made else "b"*64
        return dict(code=self.fx.code,digest=digest,fresh_epoch=int(now),phase_time=SLOT+35,host_deadline=min(SLOT+60,now+2),
                    caps=current,current=current,markets=nm,bracket_marks={s:[nm[s]["marks"][0]["price"]] for s in SYMBOLS},
                    marketable_at={s:[(str(self.fx.prices[i]),str(D(self.fx.prices[i])+D(self.fx.ticks[i])))] for i,s in enumerate(SYMBOLS)},
                    product_specs={s:dict(id=i+1,tick_size=self.fx.ticks[i],contract_value=str(VALUES[s])) for i,s in enumerate(SYMBOLS)})

    def go(self,mode):
        return op.execute(self.fx,mode,clock=lambda:self.fx.now,source=self.source,permission=self.allow)

    def test_previously_public_window_not_enrollable(self):
        r=registration()
        self.assertEqual(r["contracts"],3)
        with self.assertRaises(ValueError):lineage(1796311500,{"slot":1796311500}, {})
        self.fx.now=SLOT-1
        with self.assertRaises(ValueError):self.go("arm")
        self.assertFalse(self.fx.calls_made)

    def test_preview_scope_and_full_trade_then_idempotent_settlement(self):
        self.assertEqual(self.go("preview")["status"],"private_preview_passed")
        self.assertFalse(self.fx.calls_made)
        out=self.go("arm")
        self.assertEqual((out["verified_roundtrips"],D(out["net_usd"])),(4,D("-.08")))
        sent=self.fx.calls_made
        self.assertEqual([q["side"] for t,q in sent[:4]],["buy","buy","sell","buy"])
        self.assertTrue(all(q["size"]==3 and q["time_in_force"]=="ioc" and q["bracket_stop_trigger_method"]=="mark_price" for t,q in sent[:4]))
        self.assertTrue(all(q["reduce_only"] and t>=self.fx.first+600 for t,q in sent[4:]))
        self.assertEqual(self.go("recover"),out)
        self.assertEqual(len(sent),8)

    def test_unknown_ack_recovery_has_no_duplicate(self):
        self.fx.instructions["BTCUSD"]="lost_ack"
        out=self.go("arm")
        self.assertEqual(out["verified_roundtrips"],1)
        self.assertEqual([(q["reduce_only"],q["side"]) for t,q in self.fx.calls_made],[(False,"buy"),(True,"sell")])

    def test_partial_second_leg_unwinds_its_actual_size(self):
        self.fx.instructions["ETHUSD"]="partial"
        out=self.go("arm")
        self.assertEqual(out["verified_roundtrips"],2)
        self.assertEqual([(q["size"],q["reduce_only"]) for t,q in self.fx.calls_made],[(3,False),(3,False),(3,True),(1,True)])

    def test_quota_or_owner_stop_after_first_closes_only_owned(self):
        self.allow=lambda now:not self.fx.calls_made
        out=self.go("arm")
        self.assertEqual(out["verified_roundtrips"],1)
        self.assertEqual([q["reduce_only"] for t,q in self.fx.calls_made],[False,True])

    def test_source_hash_substitution_blocks_remaining_legs(self):
        self.revise=True
        self.assertEqual(self.go("arm")["verified_roundtrips"],1)
        self.assertEqual(len(self.fx.calls_made),2)

    def test_insufficient_margin_and_nonpositive_cap_return(self):
        self.fx.wallet[0]["available_balance"]="4"
        with self.assertRaises(ValueError):self.go("preview")
        self.fx.wallet[0]["available_balance"]="136.80";self.fx.adjustment=D(".0027")
        with self.assertRaisesRegex(ValueError,"stress hurdle"):self.go("preview")
        self.assertFalse(self.fx.calls_made)

    def test_private_mark_beyond_target_strictness(self):
        self.fx.adjustment=D(".04")
        with self.assertRaisesRegex(ValueError,"protective"):self.go("preview")
        self.assertFalse(self.fx.calls_made)


if __name__=="__main__":unittest.main()
