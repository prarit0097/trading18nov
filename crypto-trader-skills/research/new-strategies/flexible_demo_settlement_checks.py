"""Exercise DOGE dollar multiplier and authenticated receipt failures without a network."""
from copy import deepcopy
from decimal import Decimal as D
from hashlib import sha256
import unittest

from flexible_demo_settlement import reconcile
from pilot_delta_broker_checks import Fixture, NOW, when
from pilot_lifecycle import order_id
from pilot_settlement import wallet_identity
from roster_books import blob


class Settlement(unittest.TestCase):
    def setUp(self):
        self.fx=Fixture()
        roster=["DOGEUSD","ETHUSD","SOLUSD","XRPUSD"]
        ids=[101555,1699,92572,93723]
        self.b=dict(id="flexible-fixture",environment="india_testnet",phase="complete",
                    account=wallet_identity(self.fx.wallet),roster=roster,legs={},start=NOW,settled_at=NOW+700)
        for s,p in zip(roster,ids):
            self.b["legs"][s]=dict(product_id=p,side="buy",contract_value="100" if s=="DOGEUSD" else "1",
                                   stop=".079",target=".082",limit=".080",entry_order=None,exit_orders=[])
        self.obs=(self.fx.wallet,[],[],[],[],[])

    def register_leg(self,symbol="DOGEUSD",size=3,side="buy"):
        term=self.b["legs"][symbol]
        pid=term["product_id"]
        prefix=self.b["roster"].index(symbol)
        entry,exit_=prefix*100+10,prefix*100+20
        direction=1 if side=="buy" else -1
        opposite="sell" if direction==1 else "buy"
        entry_px=D(".080")
        exit_px=entry_px+direction*D(".001")
        term.update(side=side,stop=str(entry_px-direction*D(".001")),
                    target=str(entry_px+direction*D(".002")),entry_order=entry,
                    exit_orders=[dict(id=exit_,kind="close",index=0)])
        _,_,_,history,fills,cash=self.obs
        for oid,kind,order_side,limit,sent in ((entry,"entry",side,str(entry_px),3),(exit_,"close",opposite,None,size)):
            history.append(dict(id=oid,product_id=pid,product_symbol=symbol,user_id=17,state="closed",
                 client_order_id=order_id(self.b["id"],kind,symbol,0),
                 side=order_side,reduce_only=kind=="close",size=sent,unfilled_size=sent-size,
                 order_type="limit_order" if kind=="entry" else "market_order",time_in_force="ioc",
                 limit_price=limit,bracket_stop_loss_price=term["stop"],bracket_take_profit_price=term["target"],
                 bracket_stop_trigger_method="mark_price"))
        for i,(oid,fill_side,price,remaining,fee) in enumerate(
                [(entry,side,entry_px,direction*size,".015"),(exit_,opposite,exit_px,0,".020")]):
            fills.append(dict(id=f"f{prefix}-{i}",order_id=oid,product_id=pid,side=fill_side,size=size,
                price=str(price),commission=fee,settling_asset_id=3,role="taker",
                created_at=when(NOW+2+i*4),meta_data=dict(new_position=dict(size=remaining,realized_funding="-.005"))))
        gross=str(D(".001")*size*D(term["contract_value"]))
        for i,(kind,amt,ref) in enumerate([("commission","-.015",f"f{prefix}-0"),("funding","-.005",None),
                                           ("cashflow",gross,None),("commission","-.020",f"f{prefix}-1")]):
            cash.append(dict(uuid=f"w{prefix}-{i}",product_id=pid,user_id=17,asset_id=3,transaction_type=kind,
                amount=amt,created_at=when(NOW+3+i*1.125),meta_data={"fill_uuid":ref}))

    def check(self):
        return reconcile(self.b,sha256(blob(self.b)).hexdigest(),self.obs)

    def test_full_leg_uses_100_doge_per_contract(self):
        self.register_leg()
        out=self.check()
        self.assertEqual(out["legs"]["DOGEUSD"]["net_usd"],"0.260")
        self.assertEqual(out["full_round_trips"],1)
        self.assertFalse(out["full_basket_completed"])
        self.assertTrue(out["within_ten_minutes"])

    def test_partial_is_recovered_but_not_full(self):
        self.register_leg(size=1)
        out=self.check()
        self.assertEqual((out["full_round_trips"],out["partial_recoveries"],out["net_usd"]),(0,1,"0.060"))

    def test_unattributed_receipts_do_not_settle(self):
        self.register_leg()
        tests=(
            lambda obs:obs[3][-1].update(reduce_only=False),
            lambda obs:obs[4][-1].update(order_id=777),
            lambda obs:obs[4][0].update(price=".081"),
            lambda obs:obs[5][0]["meta_data"].update(fill_uuid="wrong"),
            lambda obs:obs[5][1].update(amount="-.006"),
            lambda obs:obs[1].append(dict(product_id=101555,size=3)),
        )
        for mutate in tests:
            separate=deepcopy(self.obs)
            mutate(separate)
            with self.assertRaises(ValueError):
                reconcile(self.b,sha256(blob(self.b)).hexdigest(),separate)

    def test_complete_mixed_direction_basket_settles_once(self):
        for symbol, side in zip(self.b["roster"], ("buy","sell","sell","buy")):
            self.register_leg(symbol,side=side)
        out=self.check()
        self.assertEqual(D(out["net_usd"]),D(".149"))
        self.assertTrue(out["full_basket_completed"])
        self.assertEqual(out["full_round_trips"],4)

    def test_one_identity_cannot_settle_two_products(self):
        for symbol in self.b["roster"]:
            self.register_leg(symbol)
        for kind in ("order","fill","wallet"):
            cohort, obs=deepcopy(self.b),deepcopy(self.obs)
            if kind=="order":
                obs[3][2]["id"]=obs[3][0]["id"]
                obs[4][2]["order_id"]=obs[3][0]["id"]
                cohort["legs"]["ETHUSD"]["entry_order"]=obs[3][0]["id"]
            elif kind=="fill":
                obs[4][2]["id"]=obs[4][0]["id"]
                obs[5][4]["meta_data"]["fill_uuid"]=obs[4][0]["id"]
            else:
                obs[5][4]["uuid"]=obs[5][0]["uuid"]
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,"Repeated exchange receipt"):
                reconcile(cohort,sha256(blob(cohort)).hexdigest(),obs)


if __name__=="__main__":
    unittest.main()
