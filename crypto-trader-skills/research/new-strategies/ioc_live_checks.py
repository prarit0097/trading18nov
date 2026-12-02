"""Full IOC CLI path under a synthetic Delta venue; every exchange call is injected."""
import asyncio
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ioc_live_study as live
import ioc_pilot as study
from pilot_delta_broker_checks import Fixture, when
from pilot_lifecycle import SYMBOLS, opposite, signed


class Venue(Fixture):
    def __init__(self):
        super().__init__();self.now=study.FIRST+2;self.next_id=100
        self.instructions={};self.first=None;self.calls_made=[]
        self.wallet[0]["available_balance"]="136.80"

    def new_id(self):
        self.next_id+=1
        return self.next_id

    def request(self,action,timeout=None):
        return asyncio.run(action(self.call))

    def book(self,s):
        i=SYMBOLS.index(s);price=D(self.prices[i]);tick=D(self.ticks[i])
        return dict(symbol=s,last_updated_at=int(self.now*1e6),buy=[dict(price=str(price),size=40)],
                    sell=[dict(price=str(price+tick),size=40)])

    def cashflow(self,pid,kind,amount,meta):
        self.cash.append(dict(uuid=str(self.new_id()),user_id=17,asset_id=3,product_id=pid,
            amount=str(amount),transaction_type=kind,meta_data=meta,created_at=when(self.now)))

    def placed(self,o,n):
        pid=o["product_id"];s=o["product_symbol"];side=o["side"];reduction=o["reduce_only"]
        if not n:return
        old=next((p for p in self.pos if p["product_id"]==pid),None)
        if reduction:
            assert old and old["size"]==-signed(side)*n
            self.pos.remove(old);position_size=0
            entry=next(z for z in self.closed if z["product_id"]==pid and not z.get("bracket_order") and not z["reduce_only"])
            px=entry["average_fill_price"]
            for child in list(self.open):
                if child["product_id"]==pid:
                    self.open.remove(child);child.update(state="cancelled",updated_at=when(self.now));self.closed.append(child)
            self.cashflow(pid,"cashflow",0,dict(exit_price=px,position_size=n))
        else:
            assert not old
            position_size=signed(side)*n
            self.pos.append(dict(id=self.new_id(),user_id=17,product_id=pid,size=position_size))
            px=o["limit_price"]
            if self.first is None:self.first=self.now
            for kind,price in (("stop_loss_order",o["bracket_stop_loss_price"]),("take_profit_order",o["bracket_take_profit_price"])):
                self.open.append(dict(id=self.new_id(),user_id=17,product_id=pid,product_symbol=s,side=opposite(side),
                    state="pending",bracket_order=True,reduce_only=True,size=n,unfilled_size=n,stop_order_type=kind,
                    stop_trigger_method="mark_price",stop_price=price,created_at=when(self.now),updated_at=when(self.now),
                    meta_data=dict(parent_type="order",parent_id=o["id"])))
        fid=str(self.new_id())
        o["average_fill_price"]=px
        self.fills.append(dict(id=fid,order_id=o["id"],product_id=pid,side=side,size=n,price=px,commission=".01",
            settling_asset_id=3,role="taker",created_at=when(self.now),meta_data=dict(new_position=dict(size=position_size,realized_funding="0"))))
        self.cashflow(pid,"commission","-.01",dict(fill_uuid=fid))

    async def call(self,name,args):
        if name=="get_orderbook":return dict(result=self.book(args["symbol"]))
        if name!="place_order":return await super().call(name,args)
        self.calls_made.append((self.now,deepcopy(args)))
        s=SYMBOLS[args["product_id"]-1];exit_=args["reduce_only"]
        instr=None if exit_ else self.instructions.get(s)
        n=args["size"] if instr not in ("partial","reject","unfilled") else 1 if instr=="partial" else 0
        o=dict(args,id=self.new_id(),product_symbol=s,user_id=17,created_at=when(self.now),updated_at=when(self.now),
               state="rejected" if instr=="reject" else "cancelled" if n<args["size"] else "closed",
               unfilled_size=args["size"]-n,meta_data=dict(bracket_stop_trigger_method="mark_price"))
        self.closed.append(o);self.placed(o,n)
        if instr=="lost_ack":raise TimeoutError("injected lost ACK")
        return dict(result=deepcopy(o))


class EndToEnd(unittest.TestCase):
    def setUp(self):
        stack=ExitStack();self.addCleanup(stack.close)
        root=Path(stack.enter_context(TemporaryDirectory()))
        self.fx=Venue();self.slot=study.FIRST
        self.out=stack.enter_context(redirect_stdout(StringIO()))
        old=root/"legacy-hold";old.touch();passive=root/"passive";ioc=root/"ioc"
        stack.enter_context(patch.multiple(live.common,DIRECTORY=passive,JOURNAL=passive/"lifecycle.sqlite",
            ACCOUNT_MUTEX=root/"execution-account",IOC_DIRECTORY=ioc,IOC_JOURNAL=ioc/"lifecycle.sqlite",HOLDS=(old,)))
        stack.enter_context(patch.multiple(live,HOLDS=(old,),RECEIPTS=ioc/"receipts.sqlite"))
        self.step_count=0
        supervisor=live.common.supervise
        def wait(_):
            self.step_count+=1
            if self.step_count>28:
                raise AssertionError("Unresolved fixture: "+self.out.getvalue()[-450:])
            all_four=sum(not r["reduce_only"] for _,r in self.fx.calls_made)==4
            if all_four and self.fx.first and self.fx.now<self.fx.first+600:
                self.fx.now=self.fx.first+600
            else:self.fx.now+=1.05
        def supervise(pilot,state,*,allow_entries,clock):
            return supervisor(pilot,state,allow_entries=allow_entries,clock=clock,sleep=wait)
        stack.enter_context(patch.object(live.common,"supervise",supervise))
        self.fx.run=lambda action:action(self.fx.call)
        self.digest="a"*64

    def source(self,binding,now):
        features={};bars={};books={};sides={}
        for i,s in enumerate(SYMBOLS):
            b=self.fx.book(s);p=self.fx.prices[i];sign=1 if i%2==0 else -1
            sides[s]=sign;books[s]=dict(bid=b["buy"][0]["price"],ask=b["sell"][0]["price"])
            features[s]=[dict(time=self.slot-2400+j*300,received=self.slot-10,close=100*1.005**j,
                oi=100+j,top=1+sign*j*.01,crowd=1-sign*j*.01,buy=60.,volume=100.) for j in range(7)]
            bars[s]=[dict(time=t,close=p,volume=3,received=self.slot+1)
                     for t in range(self.slot-7200,self.slot,300)]
        return dict(features=features,bars=bars,books=books,sides=sides,digest=self.digest,received=self.slot+2)

    def execute(self,mode="arm"):
        return live.execute(self.fx,self.slot,mode,clock=lambda:self.fx.now,source=self.source)

    def test_mixed_fully_filled_basket_and_deadline_settlement(self):
        result=self.execute()
        self.assertEqual(result["verified_roundtrips"],4)
        self.assertEqual(D(result["net_usd"]),D("-.08"))
        sent=self.fx.calls_made
        self.assertEqual([r["side"] for _,r in sent[:4]],["buy","sell","buy","sell"])
        self.assertTrue(all(r["time_in_force"]=="ioc" and r["post_only"] is False for _,r in sent[:4]))
        self.assertTrue(all(r["reduce_only"] and t>=self.fx.first+600 for t,r in sent[4:]))
        self.assertEqual(len(sent),8)
        self.assertFalse(self.fx.pos or self.fx.open)
        self.assertEqual(self.execute("recover"),result)
        self.assertEqual(len(sent),8)

    def test_partial_short_aborts_remaining_entries_and_recovers_owned_quantity(self):
        self.fx.instructions["ETHUSD"]="partial"
        result=self.execute()
        self.assertEqual(result["verified_roundtrips"],2)
        self.assertEqual(result["legs"]["ETHUSD"]["filled_contracts"],1)
        self.assertEqual(D(result["net_usd"]),D("-.04"))
        self.assertEqual([(r["side"],r["size"]) for _,r in self.fx.calls_made],
                         [("buy",3),("sell",3),("sell",3),("buy",1)])
        self.assertFalse(self.fx.pos or self.fx.open)

    def test_rejected_first_attempt_is_not_a_zero_return_trade(self):
        self.fx.instructions["BTCUSD"]="reject"
        result=self.execute()
        self.assertEqual(result["legs"]["BTCUSD"]["status"],"rejected_by_exchange")
        self.assertIsNone(result["net_usd"])
        self.assertEqual(len(self.fx.calls_made),1)

    def test_lost_post_acceptance_ack_is_not_resent(self):
        self.fx.instructions["BTCUSD"]="lost_ack"
        result=self.execute()
        self.assertEqual(result["verified_roundtrips"],1)
        self.assertEqual([(r["side"],r["reduce_only"]) for _,r in self.fx.calls_made],[("buy",False),("sell",True)])

    def test_readonly_preview_and_price_guard(self):
        self.assertEqual(self.execute("preview")["status"],"private_preview_passed")
        self.assertFalse(self.fx.calls_made)
        m=dict(tick=".01",exchange_at=self.slot,received_at=self.slot,mark_at=self.slot,bid_size=3,ask_size=3)
        self.assertFalse(live.RegisteredIOC.eligible_price("sell",D("99"),D("100"),D("100.01"),m,self.slot))

    def test_changed_public_digest_cannot_reach_venue(self):
        source=self.source;calls=[]
        def revised(binding,now):
            payload=source(binding,now)
            calls.append(now)
            if len(calls)>1:payload["digest"]="b"*64
            return payload
        self.source=revised
        out=self.execute()
        self.assertEqual(out["status"],"verified")
        self.assertEqual(out["verified_roundtrips"],0)
        self.assertTrue(all(r["status"]=="never_submitted" for r in out["legs"].values()))
        self.assertIsNone(out["net_usd"])
        self.assertFalse(self.fx.calls_made)

    def test_wrong_execution_role_and_sell_price_are_refused(self):
        entry=dict(limit_price="100",side="sell")
        f=dict(size=2,role="taker",product_id=2,side="sell",price="100.01")
        live.ArmedIOC.validate_entry_fill(f,entry,2)
        with self.assertRaises(ValueError):live.ArmedIOC.validate_entry_fill(dict(f,role="maker"),entry,2)
        with self.assertRaises(ValueError):live.ArmedIOC.validate_entry_fill(dict(f,price="99.99"),entry,2)


if __name__=="__main__":
    unittest.main()
