"""Exercise DOGE dollar multiplier and authenticated receipt failures without a network."""
from copy import deepcopy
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

    def register_doge(self,size=3):
        term=self.b["legs"]["DOGEUSD"]
        pid=term["product_id"]
        term["entry_order"]=10
        term["exit_orders"]=[dict(id=20,kind="close",index=0)]
        _,_,_,history,fills,cash=self.obs
        for oid,kind,state,side,limit,sent in ((10,"entry","closed","buy",".080",3),(20,"close","closed","sell",None,size)):
            history.append(dict(id=oid,product_id=pid,product_symbol="DOGEUSD",user_id=17,state=state,
                 client_order_id=order_id(self.b["id"],kind,"DOGEUSD",0),
                 side=side,reduce_only=kind=="close",size=sent,unfilled_size=sent-size,
                 order_type="limit_order" if kind=="entry" else "market_order",time_in_force="ioc",
                 limit_price=limit,bracket_stop_loss_price=".079",bracket_take_profit_price=".082",
                 bracket_stop_trigger_method="mark_price"))
        for i,(oid,side,price,rem,fee) in enumerate([(10,"buy",".080",size,".015"),(20,"sell",".081",0,".020")]):
            fills.append(dict(id=f"f{i}",order_id=oid,product_id=pid,side=side,size=size,
                price=price,commission=fee,settling_asset_id=3,role="taker",
                created_at=when(NOW+2+i*4),meta_data=dict(new_position=dict(size=rem,realized_funding="-.005"))))
        for i,(kind,amt,ref) in enumerate([("commission","-.015","f0"),("funding","-.005",None),
                                           ("cashflow",f".{size}00",None),("commission","-.020","f1")]):
            cash.append(dict(uuid=f"w{i}",product_id=pid,user_id=17,asset_id=3,transaction_type=kind,
                amount=amt,created_at=when(NOW+3+i*1.125),meta_data={"fill_uuid":ref}))

    def check(self):
        return reconcile(self.b,sha256(blob(self.b)).hexdigest(),self.obs)

    def test_full_leg_uses_100_doge_per_contract(self):
        self.register_doge()
        out=self.check()
        self.assertEqual(out["legs"]["DOGEUSD"]["net_usd"],"0.260")
        self.assertEqual(out["full_round_trips"],1)
        self.assertFalse(out["full_basket_completed"])
        self.assertTrue(out["within_ten_minutes"])

    def test_partial_is_recovered_but_not_full(self):
        self.register_doge(size=1)
        out=self.check()
        self.assertEqual((out["full_round_trips"],out["partial_recoveries"],out["net_usd"]),(0,1,"0.060"))

    def test_unattributed_receipts_do_not_settle(self):
        self.register_doge()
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


if __name__=="__main__":
    unittest.main()
