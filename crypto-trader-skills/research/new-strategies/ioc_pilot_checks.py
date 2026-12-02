"""The R6 IOC preview is tested only with injected records. No account connectivity."""
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import ioc_pilot as study
from pilot_lifecycle import SYMBOLS, VALUES, opposite
from ioc_pilot_broker import IOCPrivateReader
from pilot_delta_broker import wallet_identity
from pilot_delta_broker_checks import Fixture, when
from round6_live import prefetch, digest
from round6_live_checks import fake_source


class PilotChecks(unittest.TestCase):
    def setUp(self):
        self.slot=study.FIRST
        self.account="delta-demo-fixture"
        self.binding=study.registration(self.account,self.slot)
        self.features={};self.bars={};self.markets={}
        self.wallet=dict(account=self.account,environment="india_testnet",asof=self.slot+2,
            complete=True,flat_and_order_free=True,verified_daily_postings=True,
            legacy_holds=True,day_loss=0,available="136.8")
        for i,s in enumerate(SYMBOLS):
            price=[50_000,1_000,30,1][i]
            sign=1 if i%2==0 else -1
            self.features[s]=[dict(time=self.slot-2400+j*300,received=self.slot+1,close=100*1.005**j,
                oi=100+j,top=1+sign*j*.01,crowd=1-sign*j*.01,buy=60.,volume=100.) for j in range(7)]
            self.bars[s]=[dict(time=t,close=price,volume=3,received=self.slot+1)
                          for t in range(self.slot-7200,self.slot,300)]
            self.markets[s]=dict(symbol=s,product_id=i+1,contract_value=str(VALUES[s]),linear_usd=True,
                operational=True,leverage=5,tick_size=".0001",taker_commission_rate=".0005",
                bid=str(price),ask=str(D(price)+D(".0001")),bid_size=3,ask_size=3,mark=price,
                exchange_at=self.slot+1,received_at=self.slot+1,mark_at=self.slot+1)

    def preview(self):
        return study.plan(self.binding,self.features,self.bars,self.slot+2,self.markets,self.wallet,self.slot+2)

    def test_frozen_signed_price_plan(self):
        out=self.preview()
        self.assertEqual(out["outcome"],"offline_preview")
        for i,t in enumerate(out["terms"].values()):
            self.assertEqual(t["side"],"buy" if i%2==0 else "sell")
            m=self.markets[t["symbol"]]
            px=D(t["cap"])
            if i%2==0:
                self.assertLessEqual(px,D(m["ask"])*D("1.0003"))
            else:
                self.assertGreaterEqual(px,D(m["bid"])*D(".9997"))
        with self.assertRaises(ValueError): study.registration(self.account,self.slot-300)

    def test_unavailable_quote_account_risk_or_signal(self):
        for obj,k,v in [(self.wallet,"available","9"),(self.wallet,"day_loss",29.9),
                (self.binding,"account","delta-demo-else"),(self.wallet,"flat_and_order_free",False),
                (self.markets["ETHUSD"],"bid_size",2),(self.markets["SOLUSD"],"exchange_at",self.slot+3),
                (self.features["BTCUSD"][-1],"received",self.slot+3),(self.bars["SOLUSD"][-1],"volume",0)]:
            with self.subTest(k=k):
                old=obj[k];obj[k]=v
                with self.assertRaises(ValueError):self.preview()
                obj[k]=old

    def receipt(self,s,n,protected=True):
        t=self.preview()["terms"][s]
        o=dict(client_order_id=t["client_order_id"],product_id=t["product_id"],product_symbol=s,
            side=t["side"],size=3,state="closed" if n==3 else "cancelled",id=11,
            unfilled_size=3-n,order_type="limit_order",time_in_force="ioc",reduce_only=False,
            limit_price=t["cap"],bracket_stop_loss_price=t["stop"],bracket_take_profit_price=t["target"],
            meta_data=dict(bracket_stop_trigger_method="mark_price"))
        fills=[dict(id="f1",size=n,product_id=t["product_id"],order_id=11,side=t["side"],
                    price=t["cap"],time=self.slot+3)] if n else []
        legs=[dict(product_id=t["product_id"],bracket_order=True,side=opposite(t["side"]),
             reduce_only=True,stop_order_type=k,stop_trigger_method="mark_price",
             unfilled_size=n,stop_price=t[v],state="pending",parent_client_id=t["client_order_id"])
             for k,v in [("stop_loss_order","stop"),("take_profit_order","target")]] if protected and n else []
        return t,o,fills,n*(1 if t["side"]=="buy" else -1),legs

    def test_partial_signed_ownership_and_price_bound(self):
        data=self.receipt("ETHUSD",1)
        self.assertEqual(study.assess_leg(*data)["outcome"],"partial")
        t,o,f,q,b=deepcopy(data);f[0]["price"]=str(D(t["cap"])-D(".0001"))
        with self.assertRaises(ValueError):study.assess_leg(t,o,f,q,b)
        with self.assertRaises(ValueError):study.assess_leg(*data[:3],1,data[-1])
        wrong=[dict(id="fx",product_id=t["product_id"],side="buy",size=1,verified_parent_client_id="foreign")]
        with self.assertRaises(ValueError):study.assess_leg(*data[:3],0,[],wrong)

    def test_unknown_cancel_partial_and_deadline(self):
        receipts={s:study.assess_leg(*self.receipt(s,3)) for s in SYMBOLS}
        self.assertEqual(study.phase(receipts,self.slot+602),"monitor_protection")
        self.assertIn("reduce_only",study.phase(receipts,self.slot+603))
        receipts["SOLUSD"]=study.assess_leg(*self.receipt("SOLUSD",2))
        self.assertIn("reduce_only",study.phase(receipts,self.slot+20))
        receipts["XRPUSD"]=study.assess_leg(self.preview()["terms"]["XRPUSD"],None,[],0,[])
        self.assertIn("unknown",study.phase(receipts,self.slot+20))
        no=study.assess_leg(*self.receipt("ETHUSD",0))
        self.assertEqual(no["outcome"],"unfilled")
        t,o,f,q,b=self.receipt("ETHUSD",0);o["state"]="rejected"
        self.assertEqual(study.assess_leg(t,o,f,q,b)["outcome"],"rejected")

    def test_shared_passive_mutex_and_single_enrollment(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);new=root/"ioc.sqlite"
            with patch.multiple(study,ACCOUNT_MUTEX=root/"execution-account",PASSIVE_JOURNAL=root/"other",IOC_JOURNAL=new):
                with patch.object(study,"previous",return_value={"account":self.account,"phase":"holding"}):
                    with self.assertRaises(ValueError):
                        with study.single_enrollment(self.account):pass
                with study.single_enrollment(self.account):self.assertTrue((root/"execution-account.lock").exists())
                new.touch()
                with self.assertRaises(ValueError):
                    with study.single_enrollment(self.account):pass

    def public(self):
        slot=self.slot
        def source(kind,s,first,count):
            raw=fake_source(kind,s,first,count)
            if SYMBOLS.index(s)%2 and kind in ("top","crowd"):
                for j,r in enumerate(raw["rows"]):
                    r["longShortRatio"]=str(2+(-1 if kind=="top" else 1)*j*.01)
            q=dict(symbol=s+"T",startTime=first*1000,endTime=(slot-300)*1000-1,limit=7)
            q["interval" if kind=="kline" else "period"]="5m"
            raw.update(url=study.BINANCE+study.PATHS[kind]+"?"+urlencode(q),requested_at=slot-15,
                       received_at=slot-15,rows_sha256=digest(raw["rows"]))
            return raw
        ext=prefetch(slot,source,lambda:slot-15)
        hist={s:[dict(r,open=r["close"],low=r["close"],high=r["close"]) for r in self.bars[s]] for s in SYMBOLS}
        books={s:dict(fresh=True,received_at=slot+2,exchange_at=slot+1,bid=100,ask=101,
                      bid_contracts=3,ask_contracts=3) for s in SYMBOLS}
        row=dict(slot=slot,started=slot+1,observed_at=slot+2,reasons=[],revisions=[],errors={},
                 external=ext,history=hist,products={},books=books,
                 findings={study.RULE:dict(status="prior_diagnostic_hold_window",
                     sides={s:1 if i%2==0 else -1 for i,s in enumerate(SYMBOLS)})},
                 market_input_sha256=digest([ext["features"],hist,{},books]))
        return row

    def test_recompute_public_source_and_verify_exact_symbol_query(self):
        row=self.public()
        a,b=study.observed_signal(row,self.binding,self.slot+2)
        self.assertEqual((len(a["BTCUSD"]),len(b["BTCUSD"])),(7,24))
        raw=row["external"]["receipts"]["BTCUSD/kline"]
        raw["url"]=raw["url"].replace("BTCUSDT","ETHUSDT")
        with self.assertRaisesRegex(ValueError,"receipt mismatch"): study.observed_signal(row,self.binding,self.slot+2)

    def test_injected_private_snapshot_signed_partial_terminal_and_unknown(self):
        fx=Fixture();fx.now=self.slot+2
        binding=study.registration(wallet_identity(fx.wallet),self.slot)
        row=self.public();dig=row["market_input_sha256"]
        original=fx.call
        async def calls(name,args):
            if name=="get_orderbook":
                s=args["symbol"];px=fx.prices[SYMBOLS.index(s)]
                return dict(result=dict(symbol=s,last_updated_at=fx.now*10**6,
                    buy=[dict(price=px,size=4)],sell=[dict(price=str(D(px)+D(".01")),size=8)]))
            return await original(name,args)
        fx.call=calls
        s="ETHUSD";pid=2
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"receipts.sqlite"
            reader=IOCPrivateReader(path,binding=binding,digest=dig,public_receipt=row,transport=fx,clock=lambda:fx.now)
            b=dict(id=study.stable_batch_id(binding),candidate=study.RULE,version=study.RULE_HASH,
                binding=binding,market_input_sha256=dig,account=binding["account"],start=self.slot,commands=[],terms={})
            self.assertTrue(reader.snapshot(b)["complete"])
            t=self.preview()["terms"][s]
            c=dict(id=study.order_id(b["id"],"entry",s,0),product_id=pid,symbol=s,side="sell",size=3,
                kind="entry",post_only=False,time_in_force="ioc",limit=t["cap"],bracket_stop_loss_price=t["stop"],
                bracket_take_profit_price=t["target"])
            b["commands"].append(c);b["terms"][s]=dict(side="sell",stop=t["stop"],target=t["target"])
            self.assertEqual(reader.snapshot(b)["legs"][s]["entry_state"],"unknown")
            o=self.receipt(s,1)[1]
            o.update(client_order_id=c["id"],user_id=17,state="closed",unfilled_size=2,
                     created_at=when(fx.now),updated_at=when(fx.now))
            fx.closed.append(o)
            fx.fills.append(dict(order_id=o["id"],id=881,product_id=pid,size=1,side="sell",price=t["cap"],
                                 role="taker",created_at=when(fx.now),commission="0",settling_asset_id=3))
            fx.pos.append(dict(id=21,product_id=pid,size=-1,user_id=17))
            receipt=reader.snapshot(b)["legs"][s]
            self.assertEqual((receipt["entry_state"],receipt["filled"],receipt["position"]),("cancelled",1,-1))
            self.assertTrue(receipt["attributable"])
            wrong=deepcopy(b);wrong["commands"][0]["side"]="buy"
            with self.assertRaisesRegex(ValueError,"substituted"):reader.snapshot(wrong)
            with self.assertRaisesRegex(ValueError,"Read-only"):reader.dispatch(c)
            self.assertFalse(fx.writes)


if __name__=="__main__":
    unittest.main()
