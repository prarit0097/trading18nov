"""Offline controls for fixed-clock quote outcomes, plus known gaps in the frozen readout."""
from copy import deepcopy
from decimal import Decimal
import json
import unittest

import abstention_books as observer
import abstention_verified as canonical
from residual_forward import tasks


T=1_800_000_000
PRICES=dict(zip(observer.SYMBOLS,(60000,1700,70,0.94)))


def phase(due,multiplier=1.0,lag=0.5,prices=None):
    quotes={}
    for s,mid in (prices or PRICES).items():
        price=mid*multiplier
        quotes[s]=dict(symbol=s,requested=due,received=due+lag,updated_at=due-0.25,
                       bid=price*0.99999,ask=price*1.00001,bid_size=3,ask_size=3,
                       url=canonical.residual.BASE+"/l2orderbook/"+s+"?depth=1",body_sha256="a"*64)
    return dict(due=due,at=due+lag,packets=quotes,errors={},valid=list(quotes))


class ObserverChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products=json.loads(observer.PRODUCTS.read_bytes())["products"]

    def test_registration_and_phase_separation(self):
        grid=observer.enroll()
        self.assertEqual(len(grid),132)
        self.assertEqual(len(set(grid)),132)
        self.assertTrue(all(a+633<b+30 for a,b in zip(grid,grid[1:])))

    def test_main_signal_and_abstention_schedule(self):
        status={(T,"decision"):dict(status="signal",finished=T+7)}
        steps={s[3]:s for s in tasks([T],status)}
        self.assertEqual(steps["entry"],(T+7,T+55,T,"entry",None))
        status[T,"entry"]=dict(status="observed",finished=T+9)
        self.assertEqual(next(s for s in tasks([T],status) if s[3]=="exit")[:2],(T+609,T+614))
        status[T,"decision"]=dict(status="no_signal",finished=T+7)
        del status[T,"entry"]
        self.assertEqual(next(s for s in tasks([T],status) if s[3]=="entry")[4],"no_on_time_signal")
        self.assertNotEqual(T+609,T+630)

    def test_freshness_and_three_second_exact_boundary(self):
        s="BTCUSD";q=phase(T)["packets"][s]
        q.update(requested=T,updated_at=T,received=T+3)
        self.assertTrue(observer.usable(q,s,T,T+3))
        for change,at in (({"requested":T-0.01},T+3),({"received":T-1},T+3),
                ({"received":T+3.1},T+3),({"updated_at":T-0.01},T+3),
                ({"updated_at":T+3.01},T+3),({},T+3.01),
                ({"symbol":"ETHUSD"},T+3),({"ask_size":2.999},T+3),({"bid_size":2.999},T+3),
                ({"bid":q["ask"]},T+3),({"bid":-1},T+3),({"ask":float("inf")},T+3),
                ({"bid_size":float("nan")},T+3)):
            with self.subTest(change=change,at=at):
                self.assertFalse(observer.usable(dict(q,**change),s,T,at))

    def test_directional_oracle_and_costs(self):
        a,b=phase(T+30),phase(T+630,1.01)
        results=observer.score(a,b,self.products)
        self.assertEqual(len(results),16)
        self.assertEqual(max(results,key=lambda k:Decimal(results[k][0])),"LLLL")
        self.assertLess(Decimal(results["SSSS"][0]),0)
        self.assertGreater(Decimal(results["LLLL"][0]),0)
        for side in ("LLLL","LSLS","SSSS"):
            gross=cost=Decimal(0)
            for s,z in zip(observer.SYMBOLS,side):
                i=Decimal(str(a["packets"][s]["ask" if z=="L" else "bid"]))
                o=Decimal(str(b["packets"][s]["bid" if z=="L" else "ask"]))
                size=observer.UNITS[s]
                gross+=(1 if z=="L" else -1)*(o-i)*size
                cost+=(o+i)*size*Decimal(".00089")
            self.assertEqual(list(map(Decimal,results[side])),[gross-cost,gross-Decimal("1.5")*cost])
        falling=observer.score(a,phase(T+630,0.99),self.products)
        self.assertEqual(max(falling,key=lambda k:Decimal(falling[k][0])),"SSSS")
        flat=observer.score(a,phase(T+630),self.products)
        self.assertTrue(all(Decimal(net)<0 and Decimal(stress)<Decimal(net) for net,stress in flat.values()))

    def test_margin_and_risk_reserve(self):
        # Changes to public prices tighten the fixed-capital reserve before endpoint scoring.
        for prices in (dict(PRICES,BTCUSD=115000),dict(PRICES,BTCUSD=1_000_000)):
            a,b=phase(T+30,prices=prices),phase(T+630,prices=prices)
            self.assertEqual(observer.score(a,b,self.products),{})

    def test_incomplete_books_fail_closed(self):
        a,b=phase(T+30),phase(T+630)
        del b["packets"]["ETHUSD"];b["valid"].remove("ETHUSD")
        inputs=[dict(t=T,decision="no_signal",entry=a,exit=b),
                dict(t=T+900,decision=None,entry=dict(due=T+930,status="missed",valid=[])),
                dict(t=T+1800,decision=None)]
        result=observer.readout(inputs)
        self.assertEqual([r["net_by_direction"] for r in result["rows"]],[None]*3)
        self.assertEqual([r["exit_legs"] for r in result["rows"]],[3,None,None])
        b["valid"].append("ETHUSD")
        with self.assertRaises(AssertionError):observer.readout(inputs)

    def test_abstention_label_still_accepts_both_observations(self):
        a,b=phase(T+30),phase(T+630)
        out=observer.readout([dict(t=T,decision="no_signal",entry=a,exit=b)])
        self.assertEqual(len(out["rows"][0]["net_by_direction"]),16)
        self.assertIsNone(out["account_net"])
        self.assertEqual(out["orders"],0)

    def test_filesystem_time_does_not_override_transport_receipt_time(self):
        raw=phase(T+630,lag=.27)
        ref=canonical.wrapper(canonical.encoded(raw),raw["at"]-.0034)
        state,_=canonical.bound_phase(T,"exit",ref,T+700)
        self.assertEqual(state["state"],"usable")
        with self.assertRaises(ValueError):
            canonical.bound_phase(T,"exit",ref,raw["at"]-.001)

    def test_canonical_rejects_reused_phase(self):
        a=phase(T+30)
        with self.assertRaises(ValueError):
            canonical.bound_phase(T,"exit",canonical.wrapper(canonical.encoded(a),T+32),T+640)

    def test_canonical_rejects_valid_without_clock(self):
        a,b=phase(T+30),phase(T+630)
        del b["at"]
        with self.assertRaises(ValueError):
            canonical.bound_phase(T,"exit",canonical.wrapper(canonical.encoded(b),T+632),T+640)

    def test_canonical_grid_missing_states_and_cash(self):
        t=canonical.grid()[0]
        cutoff=t+640
        data=dict(schema=1,abstention_spec=canonical.CONTROL_REG,residual_spec=canonical.RESIDUAL_REG,
                  cutoff=cutoff,rows=[dict(t=t,decision=None,entry=None,exit=None)])
        self.assertEqual(canonical.evaluate(data)["rows"][0]["exit"]["state"],"missing_receipt")
        data["rows"][0]["entry"]=canonical.wrapper(canonical.encoded(phase(t+30)),t+31)
        data["rows"][0]["exit"]=canonical.wrapper(canonical.encoded(phase(t+630,1.01)),t+631)
        out=canonical.evaluate(data)
        self.assertEqual(out["rows"][0]["comparison"]["retrospective_oracle"]["direction"],"LLLL")
        self.assertGreater(out["rows"][0]["comparison"]["all_short"]["planned_loss"],0)
        self.assertTrue(all(out[k] is None for k in ("actual_fills","account_net","funding","protective_path")))
        data["rows"].append(deepcopy(data["rows"][0]))
        with self.assertRaises(ValueError):canonical.evaluate(data)
        data["rows"]=[]
        with self.assertRaises(ValueError):canonical.evaluate(data)

    def test_oracle_excludes_risk_or_margin_rejections(self):
        p=dict(PRICES,BTCUSD=1_000_000)
        out=canonical.compare(phase(T+30,prices=p),phase(T+630,prices=p),self.products)
        self.assertEqual(out["feasible"],0)
        self.assertIsNone(out["retrospective_oracle"])

    def test_canonical_integrity_chronology_and_error_form(self):
        raw=phase(T+30); s="ETHUSD"
        def rejected(v):
            with self.assertRaises(ValueError):
                canonical.bound_phase(T,"entry",v,T+40)
        bad=canonical.wrapper(canonical.encoded(raw),T+31);bad["sha256"]="f"*64;rejected(bad)
        for patch in ({"requested":T+29},{"received":T+32},{"url":"https://example.com"},{"body_sha256":"z"*64}):
            q=deepcopy(raw);q["packets"][s].update(patch)
            rejected(canonical.wrapper(canonical.encoded(q),T+31))
        missing=deepcopy(raw); del missing["packets"][s];missing["valid"].remove(s)
        rejected(canonical.wrapper(canonical.encoded(missing),T+31))
        missing["errors"][s]="TimeoutError"
        observed,_=canonical.bound_phase(T,"entry",canonical.wrapper(canonical.encoded(missing),T+31),T+40)
        self.assertEqual(observed["state"],"incomplete")
        missed=dict(due=T+30,status="missed",valid=[])
        rejected(canonical.wrapper(canonical.encoded(missed),T+31))
        outcome,_=canonical.bound_phase(T,"entry",canonical.wrapper(canonical.encoded(missed),T+34),T+40)
        self.assertEqual(outcome["state"],"missed")

    def test_canonical_residual_label_replay(self):
        responses={}
        for s in canonical.residual.STREAMS:
            from urllib.parse import urlencode
            url=canonical.residual.BASE+"/history/candles?"+urlencode(dict(symbol=s,resolution="5m",start=T-3900,end=T-1))
            responses[s]=dict(requested=T+1,received=T+1.5,body_sha256="a"*64,url=url,bars=[])
        decision=dict(status="missing_history",finished=T+2,errors={},receipts=responses)
        ref=canonical.wrapper(canonical.encoded(decision))
        self.assertEqual(canonical.decision(T,ref,T+4,self.products)["status"],"missing_history")
        decision["status"]="below_cost"
        with self.assertRaises(ValueError):
            canonical.decision(T,canonical.wrapper(canonical.encoded(decision)),T+4,self.products)


if __name__=="__main__":
    unittest.main()
