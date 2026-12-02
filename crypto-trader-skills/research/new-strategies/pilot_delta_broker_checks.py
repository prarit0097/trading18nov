"""Injected tests. No network, credentials, exchange orders or market inputs."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pilot_delta_broker import DeltaPilotBroker, day_loss, pages, wallet_identity
from pilot_lifecycle import SYMBOLS, VALUES, Pilot, order_id
import asyncio


NOW=1796240404
def when(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat()


class Fixture:
    def __init__(self):
        self.now=NOW;self.open=[];self.closed=[];self.fills=[];self.pos=[];self.cash=[]
        self.wallet=[dict(user_id=17,asset_id=3,asset_symbol="USD",balance="1000",available_balance="1000")]
        self.prices=(50000,1200,30,1)
        self.ticks=(".1",".05",".0001",".0001")
        self.calls=[];self.writes=[];self.lose=False;self.drift=False

    async def run(self, action):
        return await action(self.call)

    async def call(self,name,args):
        self.calls.append(name)
        if name=="get_connection_status":
            return dict(environment="india_testnet",account_tools_available=True,trading_tools_available=True)
        if name=="get_wallet_balances":
            value=deepcopy(self.wallet)
            if self.drift and self.calls.count(name)%2==0:value[0]["balance"]="900"
        elif name=="get_margined_positions":value=self.pos
        elif name in ("get_open_orders","get_order_history","get_fills","get_wallet_transactions"):
            value={"get_open_orders":self.open,"get_order_history":self.closed,
                   "get_fills":self.fills,"get_wallet_transactions":self.cash}[name]
            return dict(result=deepcopy(value),meta=dict(after=None))
        elif name=="get_order_by_id":
            row=next((r for r in self.open+self.closed if r.get("client_order_id")==args.get("client_order_id")),None)
            if row is None:raise RuntimeError("Not found")
            value=row
        elif name=="get_product_leverage":value=dict(leverage=5)
        elif name in ("get_product","get_ticker"):
            s=args["symbol"];i=SYMBOLS.index(s);p=self.prices[i]
            if name=="get_product":
                value=dict(symbol=s,id=i+1,tick_size=self.ticks[i],contract_value=str(VALUES[s]),
                    underlying_asset=dict(symbol=s[:-3]),contract_unit_currency=s[:-3],quoting_asset=dict(symbol="USD"),
                    settling_asset=dict(symbol="USD"),is_quanto=False,contract_type="perpetual_futures",
                    notional_type="vanilla",state="live",trading_status="operational",taker_commission_rate=".0005")
            else:
                tick=float(self.ticks[i])
                value=dict(symbol=s,product_id=i+1,mark_price=str(p),timestamp=self.now*1000000,
                           quotes=dict(best_bid=str(p-tick),best_ask=str(p+tick)))
        elif name=="place_order":
            self.writes.append((name,dict(args))); s=SYMBOLS[args["product_id"]-1]
            value=dict(args,product_symbol=s,id=1+len(self.open)+len(self.closed),state="open",
                unfilled_size=args["size"],created_at=when(self.now),updated_at=when(self.now),user_id=17,
                meta_data={"bracket_stop_trigger_method":"mark_price"})
            self.open.append(value)
            if self.lose:raise TimeoutError("lost receipt")
        elif name=="cancel_order":
            self.writes.append((name,dict(args)));o=self.open.pop(0);o.update(state="cancelled",updated_at=when(self.now))
            self.closed.append(o);value=o
        else:raise AssertionError(name)
        return dict(result=deepcopy(value))


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.f=Fixture();self.account=wallet_identity(self.f.wallet);self.root=Path(self.temp.name)
        self.owner=dict(account=self.account,permission=("frozen","v1"),batch_id="slot",transport=self.f,clock=lambda:self.f.now)
        self.b=DeltaPilotBroker(self.root/"receipts.sqlite",write=True,**self.owner)
        self.p=Pilot(self.root/"journal.sqlite",self.b,account=self.account,permission=("frozen","v1"),clock=lambda:self.f.now)
        self.quotes={s:dict(symbol=s,side="sell" if i%2 else "buy",contracts=3,limit=str(self.f.prices[i]),asof=NOW)
                     for i,s in enumerate(SYMBOLS)}
        self.state=self.p.start("slot","frozen","v1",self.quotes,NOW,expires_at=NOW+60)

    def test_default_readonly(self):
        self.b.write=False
        with self.assertRaises(ValueError):self.p.step("slot",NOW)
        self.assertEqual(self.f.writes,[])

    def test_wrong_slot_rejected(self):
        self.b.batch_id="other"
        with self.assertRaises(ValueError):self.p.step("slot",NOW)
        self.assertEqual(self.f.writes,[])

    def test_roundtrip_both_sides_and_cancel(self):
        for _ in SYMBOLS:self.p.step("slot",NOW)
        self.assertEqual([q[1]["side"] for q in self.f.writes],["buy","sell","buy","sell"])
        self.assertTrue(all(q[1]["post_only"] and q[1]["time_in_force"]=="gtc" and
                            q[1]["bracket_stop_trigger_method"]=="mark_price" for q in self.f.writes))
        self.f.now=NOW+60
        for _ in range(5):s=self.p.step("slot",self.f.now)
        self.assertEqual(s["phase"],"complete")
        self.assertTrue(all(set(q[1])=={"product_id","client_order_id"} for q in self.f.writes[4:]))

    def test_timeout_recovered_only_by_read(self):
        self.f.lose=True
        with self.assertRaises(TimeoutError):self.p.step("slot",NOW)
        self.f.lose=False
        self.p.step("slot",NOW)
        names=[q[1]["client_order_id"] for q in self.f.writes]
        self.assertEqual(len(set(names)),2)

    def test_pretransmission_veto_leaves_provably_unsubmitted_batch(self):
        async def refuse(*args):
            raise ValueError("Recheck veto")
        self.b.prepare_entry=refuse
        with self.assertRaises(ValueError): self.p.step("slot",NOW)
        state=self.p.step("slot",NOW)
        self.assertEqual((state["phase"],self.f.writes),("complete",[]))

    def test_missing_terminal_is_unknown(self):
        s=self.p.step("slot",NOW)
        self.f.open.clear()
        q=self.b.snapshot(s)
        self.assertEqual(q["commands"][s["commands"][0]["id"]],"unknown")
        self.assertEqual(q["legs"]["BTCUSD"]["entry_state"],"unknown")

    def test_account_drift_and_foreign_inventory(self):
        self.f.calls=[];self.f.drift=True
        with self.assertRaises(ValueError):self.b.snapshot(self.state)
        self.f.drift=False;self.f.pos=[dict(product_id=999,size=1)]
        self.assertTrue(self.b.snapshot(self.state)["foreign_activity"])

    def test_actual_fill_requires_maker_role(self):
        state=self.p.step("slot",NOW);o=self.f.open[0];o["unfilled_size"]=2
        self.f.fills=[dict(id="f",product_id=1,order_id=o["id"],created_at=when(NOW),side="buy",
            price="50000",size=1,role="taker",commission="0",settling_asset_id=3,
            meta_data=dict(new_position=dict(size=1)))]
        self.f.pos=[dict(product_id=1,size=1,id=5566)]
        with self.assertRaises(ValueError):self.b.snapshot(state)
        self.f.fills[0]["role"]="maker"
        self.assertEqual(self.b.snapshot(state)["legs"]["BTCUSD"]["filled"],1)
        self.f.pos[0]["size"]=2
        self.assertFalse(self.b.snapshot(state)["legs"]["BTCUSD"]["attributable"])

    def test_parented_child_and_partial_reduce_only_exit(self):
        state=self.p.step("slot",NOW);o=self.f.open[0];o["unfilled_size"]=0;o["state"]="closed"
        self.f.closed=[o];self.f.open=[]
        self.f.pos=[dict(product_id=1,size=3,id=5566)]
        self.f.fills=[dict(id="f",product_id=1,order_id=o["id"],created_at=when(NOW),side="buy",
            price="50000",size=3,role="maker",commission="0",settling_asset_id=3,meta_data=dict(new_position=dict(size=3)))]
        term=state["terms"]["BTCUSD"]
        def child(i,kind,price,parent):
            return dict(id=i,product_id=1,product_symbol="BTCUSD",user_id=17,state="pending",size=3,unfilled_size=3,
                    side="sell",stop_order_type=kind,stop_price=price,reduce_only=True,bracket_order=True,
                    stop_trigger_method="mark_price",meta_data=dict(parent_type="position",parent_id=parent),
                    created_at=when(NOW),updated_at=when(NOW))
        self.f.open=[child(2,"stop_loss_order",term["stop"],5566),child(3,"take_profit_order",term["target"],5566)]
        q=self.b.snapshot(state);l=q["legs"]["BTCUSD"]
        self.assertTrue(Pilot.protected(state,"BTCUSD",term,l))
        self.assertTrue(all(x["parent_client_id"]==state["commands"][0]["id"] for x in l["brackets"]))
        self.f.open.append(child(4,"stop_loss_order",term["stop"],5567))
        q=self.b.snapshot(state);self.assertTrue(q["foreign_activity"])
        self.assertEqual({b["id"] for b in q["legs"]["BTCUSD"]["brackets"]},{2,3})
        state=self.p.step("slot",NOW)
        self.assertTrue(self.f.writes[-1][1]["reduce_only"])
        self.assertEqual(self.f.writes[-1][1]["side"],"sell")

    def test_pagination_proofs(self):
        async def missing(n,a):return {"result":[]}
        async def repeated(n,a):return {"result":[],"meta":{"after":"loop"}}
        for call in (missing,repeated):
            with self.assertRaises(ValueError):asyncio.run(pages(call,"get_fills",{},"id"))

    def test_loss_posts_must_cover_reductions(self):
        fills=[dict(id="a",side="sell",size=1,product_id=1,price="100",settling_asset_id=3,
                    created_at=when(NOW),commission="0",meta_data=dict(new_position=dict(size=0)))]
        self.assertEqual(day_loss([],fills,3,0),("30",False))
        ledger=[dict(transaction_type="cashflow",asset_id=3,product_id=1,amount="-2.5",
                     meta_data=dict(position_size=1,exit_price="100"))]
        self.assertEqual(day_loss(ledger,fills,3,0),("2.5",True))


if __name__=="__main__":
    unittest.main()
