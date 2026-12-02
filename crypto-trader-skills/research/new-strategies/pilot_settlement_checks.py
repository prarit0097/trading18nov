"""Offline first-cohort accounting checks. All account and exchange evidence is synthetic."""
import asyncio
import json
import unittest

from pilot_delta_broker_checks import Fixture, NOW, when
from pilot_lifecycle import SYMBOLS, order_id
from pilot_settlement import RULE, VERSION, evidence, report, wallet_identity


class SettlementChecks(unittest.TestCase):
    def setUp(self):
        self.fx=Fixture()
        slot=NOW-64
        self.b=dict(id=f"peer-dip-v1-{slot}-0123456789abcdef",account=wallet_identity(self.fx.wallet),
                    candidate=RULE,version=VERSION,phase="complete",start=NOW,last_step=NOW+20,
                    registered_expiry=slot+120,commands=[],terms={},quotes={},seen={})
        for pid,s in enumerate(SYMBOLS,1):
            self.b["quotes"][s]=dict(scheduled_slot=slot,side="buy",contracts=3)
            self.b["terms"][s]=dict(product_id=pid,symbol=s,side="buy",size=3,limit="50000",
                                     stop="49500",target="51000")
            self.b["seen"][s]=dict(filled=0,exited=0)
        self.attempts={}
        self.children={}

    def add_order(self, symbol, kind, oid, state, unfilled):
        pid=self.b["terms"][symbol]["product_id"]
        side="buy" if kind=="entry" else "sell"
        cid=order_id(self.b["id"],kind,symbol,0)
        intent=dict(id=cid,kind=kind,symbol=symbol,batch=self.b["id"],account=self.b["account"],
                    environment="india_testnet",product_id=pid,size=3,side=side)
        self.b["commands"].append(intent)
        self.attempts[cid]=dict(client_order_id=cid,side=side,size=3,product_id=pid,post_only=kind=="entry")
        self.fx.closed.append(dict(id=oid,client_order_id=cid,user_id=17,product_id=pid,
                                   product_symbol=symbol,side=side,size=3,state=state,unfilled_size=unfilled,
                                   order_type="limit_order" if kind=="entry" else "market_order",
                                   reduce_only=kind=="close",limit_price="50000"))

    def trade(self):
        self.add_order("BTCUSD","entry",10,"closed",0)
        self.add_order("BTCUSD","close",20,"closed",0)
        self.b["seen"]["BTCUSD"]=dict(filled=3,exited=3)
        for i,(oid,side,price,rem,fee) in enumerate([(10,"buy","50000",3,".015"),(20,"sell","50200",0,".020")]):
            self.fx.fills.append(dict(id=f"f{i}",order_id=oid,product_id=1,side=side,size=3,
                price=price,commission=fee,settling_asset_id=3,role="maker" if i==0 else "taker",
                created_at=when(NOW+2+i*4),meta_data=dict(new_position=dict(size=rem,realized_funding="-.005"))))
        for i,(kind,amt,ref) in enumerate([("commission","-.015","f0"),("funding","-.005",None),
                                           ("cashflow",".600",None),("commission","-.020","f1")]):
            self.fx.cash.append(dict(uuid=f"w{i}",product_id=1,user_id=17,asset_id=3,transaction_type=kind,
                                     amount=amt,created_at=when(NOW+3+i*1.125),meta_data={"fill_uuid":ref}))

    def audit(self):
        data=asyncio.run(evidence(self.fx.call,self.b))
        self.assertFalse(self.fx.writes)
        return report(self.b,self.attempts,self.children,data)

    def test_paid_roundtrip_and_mixed_nontrades(self):
        self.trade()
        self.add_order("ETHUSD","entry",30,"cancelled",3)
        self.add_order("SOLUSD","entry",40,"rejected",3)
        out=self.audit()
        self.assertEqual(out["status"],"verified")
        self.assertEqual(out["legs"]["BTCUSD"],dict(status="settled",filled_contracts=3,
            gross_usd="0.600",fees_usd="0.035",funding_usd="-0.005",net_usd="0.560"))
        self.assertEqual([out["legs"][s]["status"] for s in SYMBOLS[1:]],
                         ["accepted_unfilled","rejected_by_exchange","never_submitted"])
        self.assertTrue(all(out["legs"][s]["net_usd"] is None for s in SYMBOLS[1:]))
        self.assertEqual((out["verified_roundtrips"],out["net_usd"]),(1,"0.560"))
        for private in ("f0","w0","demo-","order_id","user_id","balance",self.b["id"]):
            self.assertNotIn(private,json.dumps(out))

    def test_no_fill_has_no_net(self):
        self.add_order("BTCUSD","entry",10,"cancelled",3)
        out=self.audit()
        self.assertEqual((out["status"],out["verified_roundtrips"],out["net_usd"]),("verified",0,None))

    def test_verified_losing_trade(self):
        self.trade()
        self.fx.fills[-1]["price"]="49800"
        self.fx.cash[2]["amount"]="-.600"
        self.assertEqual(self.audit()["net_usd"],"-0.640")

    def test_never_submitted_with_unexplained_cash_is_unverified(self):
        self.fx.cash.append(dict(uuid="w1",product_id=3,user_id=17,asset_id=3,
            transaction_type="funding",amount=".04",created_at=when(NOW+2)))
        self.assertEqual(self.audit()["legs"]["SOLUSD"]["status"],"unverified")

    def test_missing_fee_or_funding_or_foreign_exit_never_credited(self):
        self.trade()
        for change in ["fee","funding","foreign","mismatch"]:
            with self.subTest(change=change):
                if change=="fee": obj,key,val=self.fx.cash[0]["meta_data"],"fill_uuid","unknown"
                elif change=="funding": obj,key,val=self.fx.cash[1],"amount","-.006"
                elif change=="foreign": obj,key,val=self.fx.fills[-1],"order_id",9999
                else: obj,key,val=self.b["seen"]["BTCUSD"],"exited",2
                before=obj[key]
                obj[key]=val
                out=self.audit()
                self.assertEqual((out["status"],out["verified_roundtrips"],out["net_usd"]),
                                 ("reconciliation_pending",0,None))
                obj[key]=before

    def test_attempt_with_missing_ack_is_unknown(self):
        self.add_order("BTCUSD","entry",10,"cancelled",3)
        self.fx.closed.clear()
        self.assertEqual(self.audit()["legs"]["BTCUSD"]["status"],"unverified")

    def test_linked_exit_bracket_without_manual_close(self):
        self.trade()
        cmd=self.b["commands"].pop()
        self.attempts.pop(cmd["id"])
        o=self.fx.closed[-1]
        o.update(client_order_id=None,bracket_order=True,stop_order_type="take_profit_order",
                 stop_price="51000",stop_trigger_method="mark_price",meta_data=dict(parent_type="position",parent_id=123))
        self.assertEqual(self.audit()["status"],"reconciliation_pending")
        self.children["20"]=(self.b["commands"][0]["id"],1)
        self.assertEqual(self.audit()["status"],"verified")


if __name__=="__main__":
    unittest.main()
