"""No-network regression checks for a flexible roster containing DOGE."""
from copy import deepcopy
from decimal import Decimal as D
from hashlib import sha256
import unittest

from flexible_demo_preflight import checked_preflight
from roster_books import blob


class FlexiblePreflight(unittest.TestCase):
    now=1000.2

    def setUp(self):
        specs={
            "DOGEUSD":(101555,".000001","100",".08"),
            "ETHUSD":(1699,".05",".01","1800"),
            "SOLUSD":(92572,".0001","1","70"),
            "XRPUSD":(93723,".0001","1","1.1"),
        }
        markets={}
        legs={}
        for s,(product,tick,quantity,value) in specs.items():
            ask=D(value)+D(tick)
            projected=ask*D("1.015") if s in ("ETHUSD","SOLUSD") else ask
            terms=dict(id=product,tick_size=tick,contract_value=quantity,taker_commission_rate=".0005",
                       initial_margin="1",initial_margin_scaling_factor="0")
            legs[s]=dict(product=terms,limit=str(ask),native_pairs=[[value,str(ask)]],
                         native_marks=[value],projected_exits=[str(projected)])
            markets[s]=dict(product_id=product,tick=tick,contract_value=quantity,taker_fee=".0005",
                            operational=True,linear_usd=True,leverage=5,bid=value,ask=str(ask),mark=value,
                            exchange_at=1000,received_at=1000,mark_at=1000,bid_size=5,ask_size=5)
        self.proposal=dict(slot=1000,deadline=1003,contracts=3,witnessed=True,native_asof=1000,
                           sealed=992,roster=sorted(specs),sides=dict.fromkeys(specs,1),legs=legs)
        self.private=dict(environment="india_testnet",complete=True,daily_postings_linked=True,
                          flat_and_order_free=True,foreign_activity=False,asof=1000,
                          available="136.8",daily_loss=0,markets=markets)
        self.pin=sha256(blob(self.proposal)).hexdigest()

    def preview(self):
        return checked_preflight(self.proposal,self.pin,self.private,self.now)

    def test_dynamic_roster(self):
        result=self.preview()
        self.assertEqual(result["roster"],tuple(self.proposal["roster"]))
        self.assertEqual(result["scope_sha256"],self.pin)
        self.assertEqual(result["orders"],0)
        self.assertGreater(D(result["stressed_room"]),0)

    def test_binding_and_environment_vetoes(self):
        for change in (
            lambda p,a:p["sides"].update(DOGEUSD=-1),
            lambda p,a:a.update(environment="india_prod"),
            lambda p,a:a.update(foreign_activity=True),
            lambda p,a:a["markets"]["DOGEUSD"].update(product_id=84),
            lambda p,a:a["markets"]["DOGEUSD"].update(contract_value="1"),
            lambda p,a:a["markets"]["DOGEUSD"].update(ask=".081"),
            lambda p,a:a["markets"]["DOGEUSD"].update(mark=".09"),
            lambda p,a:a["markets"]["DOGEUSD"].update(exchange_at=990),
            lambda p,a:a.update(available="1"),
            lambda p,a:a.update(daily_loss="29.90"),
        ):
            base_p,base_a=deepcopy(self.proposal),deepcopy(self.private)
            try:
                change(self.proposal,self.private)
                with self.assertRaises(ValueError):
                    self.preview()
            finally:
                self.proposal,self.private=base_p,base_a

    def test_cost_veto_after_new_valid_receipt_digest(self):
        for leg in self.proposal["legs"].values():
            leg["projected_exits"]=[leg["limit"]]
        self.pin=sha256(blob(self.proposal)).hexdigest()
        with self.assertRaises(ValueError):
            self.preview()


if __name__=="__main__":
    unittest.main()
