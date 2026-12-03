"""Synthetic clock and quote fixtures. Nothing subscribes or executes an order."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import auction_reopen_delta as scorer
from auction_reopen_capture import PRODUCTS_URL
from auction_reopen_spot import canonical, decision
from auction_reopen_spot_checks import fixture, sample_probe
import vol_queue_path


class ProtectedDelta(unittest.TestCase):
    def setUp(self):
        self.t = int(datetime(2026,12,5,18,57,50,tzinfo=timezone.utc).timestamp())
        self.e, self.x = self.t+120, self.t+720
        self.handoff = dict(version=1,event_id="1561zfr44xdp",protocol_sha256=scorer.PIN,
                            T=self.t,D=self.t+118,E=self.e,X=self.x,
                            receipt_utc_ns=[(self.t-1)*10**9,self.t*10**9-10])
        self.raw = json.dumps(self.handoff).encode()
        self.spot = dict(self.handoff,status="qualified",direction=1,handoff_sha256=sha256(self.raw).hexdigest())
        self.reference = [1,2]
        self.probes = {str(u):{"finish":[(u-5)*10**9,(u-5)*10**9]}
                       for u in (self.t+118,*range(self.e,self.x+1,60))}
        self.products = {}
        for i,(symbol,tick,value) in enumerate(zip(scorer.COINS,(".1",".05",".001",".0001"),
                                                   (".001",".01","1","1")),1):
            self.products[symbol] = dict(id=i, state="live", trading_status="operational",
                notional_type="vanilla",initial_margin="1",initial_margin_scaling_factor="0",
                contract_value=value,tick_size=tick,taker_commission_rate=".0005",
                product_specs=dict(rate_exchange_interval=28800))
        for mod in (scorer,vol_queue_path):
            patcher = patch.object(mod,"provider_bounds",return_value=(0,0))
            patcher.start()
            self.addCleanup(patcher.stop)
            patcher = patch.object(mod,"lower_at_host",return_value=lambda _: (0,0))
            patcher.start()
            self.addCleanup(patcher.stop)

    def wire(self, *, gap=False, shallow=False, stop=False):
        rows = []

        def put(at, kind, msg):
            rows.append(dict(ms=at,mono_us=at*1000,e="delta",kind=kind,msg=msg))

        put((self.e-12)*1000,"open",{})
        put((self.e-11)*1000,"message",dict(type="subscriptions",channels=[
            dict(name="ob_l1",symbols=list(scorer.COINS)),
            dict(name="mark_price",symbols=["MARK:"+s for s in scorer.COINS]),
        ]))
        for s, price, tick in zip(scorer.COINS,("52000","1600","40",".55"),(".1",".05",".001",".0001")):
            px, increment = scorer.D(price), scorer.D(tick)
            for u in range(self.e,self.x+1):
                if gap and s=="BTCUSD" and self.e+12<=u<self.e+18:
                    continue
                marked = px*scorer.D(".987") if stop and s=="SOLUSD" and u>=self.e+300 else px
                put(u*1000-100,"message",dict(type="mark_price",sy="MARK:"+s,ts=u*10**6-200_000,p=str(marked)))
            ticks = [(self.e,px),(self.x,px+increment)]
            if stop and s=="SOLUSD":
                ticks.insert(1,(self.e+301,scorer.D("39.5")))
            for u, mid in ticks:
                put(u*1000-200,"message",dict(type="ob_l1",sy=s,ts=u*10**6-300_000,lts=u*10**6-350_000,
                    bp=str(mid-increment),ap=str(mid+increment),
                    bs="2" if shallow and s=="XRPUSD" and u==self.x else "4",as_="4"))
        put((self.x+1)*1000,"close",{})
        for i,row in enumerate(sorted(rows,key=lambda q:q["ms"])):
            row["seq"] = i
            msg = row["msg"]
            if "as_" in msg:
                msg["as"] = msg.pop("as_")
            yield json.dumps(row).encode()+b"\n"

    def score(self, **case):
        return scorer.score_delta(self.raw,self.spot,b"".join(self.wire(**case)),
                                  self.reference,self.probes,self.products)

    def test_complete_path_checks_both_sides_on_same_quotes(self):
        result = self.score()
        self.assertEqual(result["orders"],0)
        self.assertEqual(result["arms"]["candidate"],result["arms"]["all_long"])
        self.assertTrue(all(arm["status"]=="priced_public_path" for arm in result["arms"].values()))
        self.assertTrue(all(leg=="no_published_touch_with_coverage"
                            for leg in result["arms"]["candidate"]["legs"].values()))
        self.assertLess(scorer.D(result["arms"]["candidate"]["net"]["base"][0]),0)

    def test_missing_mark_gap_or_close_depth_stays_unpriced(self):
        self.assertEqual(self.score(gap=True)["arms"]["candidate"]["legs"]["BTCUSD"],"path_incomplete")
        self.assertIsNone(self.score(shallow=True)["arms"]["candidate"]["net"])
        self.assertIsNotNone(self.score(shallow=True)["arms"]["reversed"]["net"])

    def test_stop_requires_a_market_quote_after_the_trigger(self):
        arm = self.score(stop=True)["arms"]["candidate"]
        self.assertEqual(arm["legs"]["SOLUSD"],"observed_stop")
        self.assertLess(scorer.D(arm["per_leg_net"]["SOLUSD"]["base"][0]),0)

    def test_bad_binding_funding_and_minute_proof(self):
        self.spot["handoff_sha256"] = "changed"
        with self.assertRaises(ValueError):
            self.score()
        self.spot["handoff_sha256"] = sha256(self.raw).hexdigest()
        products = deepcopy(self.products)
        self.products["BTCUSD"]["product_specs"]["rate_exchange_interval"] = 60
        self.assertEqual(self.score()["status"],"funding_boundary")
        self.products = products
        del self.probes[str(self.e+60)]
        self.assertEqual(self.score()["status"],"missing_causal_clock")


class SavedEvidence(unittest.TestCase):
    def test_linked_spot_and_delta_replay_and_tamper_rejection(self):
        raw, rows, spot_inputs, receipt, d, e, x = fixture()
        h = json.loads(raw)
        ref = spot_inputs()["reference"]
        delta_fixture = ProtectedDelta()
        delta_fixture.e,delta_fixture.x = e,x
        rows += [json.loads(line) for line in delta_fixture.wire()]
        rows.sort(key=lambda q:q["ms"])
        first = rows[0]["msg"]
        first["endpoints"] = {"delta":"wss://socket-ind-pub.testnet.deltaex.org"}
        first["requests"]["delta"] = dict(payload={"channels":[
            dict(name="ob_l1",symbols=list(scorer.COINS)),
            dict(name="mark_price",symbols=["MARK:"+s for s in scorer.COINS]),
        ]})
        rows.append(dict(ms=(x+2)*1000,e="all",kind="terminal",msg={"reason":"deadline"}))
        line_bytes = b"".join(canonical(row|{"seq":i,"mono_us":(row["ms"]*10**6-ref[0]+ref[1])//1000})+b"\n"
                              for i,row in enumerate(rows))
        checked_probes = {str(t):sample_probe(t-5,ref) for t in (d,*range(e,x+1,60))}
        evidence = dict(reference=ref,wire=line_bytes,probes=list(checked_probes.values()))
        quote = canonical(decision(raw,evidence))
        self.assertEqual(json.loads(quote)["status"],"qualified")
        terms = {}
        for i,(s,tick,value) in enumerate(zip(scorer.COINS,(".1",".05",".001",".0001"),
                                              (".001",".01","1","1")),1):
            terms[s] = dict(symbol=s,id=i,state="live",trading_status="operational",initial_margin="1",
                initial_margin_scaling_factor="0",notional_type="vanilla",contract_value=value,
                tick_size=tick,taker_commission_rate=".0005",product_specs=dict(rate_exchange_interval=28800))
        catalog = canonical(dict(success=True,meta=dict(after=None,total_count=4),result=[
            dict(terms[s],quoting_asset=dict(symbol="USD"),settling_asset=dict(symbol="USD"),
                 underlying_asset=dict(symbol=s[:-3]),contract_type="perpetual_futures")
            for s in scorer.COINS
        ]))
        terminal = canonical(dict(reason="deadline",sha256=sha256(line_bytes).hexdigest(),
                                  bytes=len(line_bytes),records=len(rows)))
        archive = Path("F:/Trade-research-scratch")
        with TemporaryDirectory(dir=archive if archive.is_dir() else None) as folder:
            base=Path(folder);capture=base/"capture";capture.mkdir()
            detector=base/"detector";detector.mkdir()
            (detector/"handoff.json").write_bytes(raw)
            (capture/"wire.jsonl").write_bytes(line_bytes)
            (capture/"socket-end.json").write_bytes(terminal)
            (capture/"end.json").write_bytes(canonical(dict(status="tape_sealed",child_code=0,
                        socket_end_sha256=sha256(terminal).hexdigest())))
            reg = {k:h[k] for k in ("event_id","protocol_sha256","T","D","E","X")}
            reg.update(reference=ref,handoff_sha256=sha256(raw).hexdigest())
            (capture/"registration.json").write_bytes(canonical(reg))
            for t,p in checked_probes.items():
                (capture/f"probe-{t}.json").write_bytes(canonical(p))
            (capture/"products.raw").write_bytes(catalog)
            (capture/"products.json").write_bytes(canonical(dict(url=PRODUCTS_URL,
                begin=ref,finish=[n+10**9 for n in ref],sha256=sha256(catalog).hexdigest(),products=terms)))
            (capture/"spot-witness.json").write_bytes(quote)
            (capture/"spot-witness-receipt.json").write_bytes(canonical(receipt(quote)))
            with patch("auction_reopen_detector.verify_handoff",return_value=h):
                out = scorer.score_saved(base)
                self.assertEqual(out["orders"],0)
                self.assertEqual(out["status"],"negative_stressed_return",out["delta"])
                self.assertEqual(out["spot"]["arms"]["candidate"]["status"],"modeled_quote_bounds")
                self.assertEqual(out["delta"]["arms"]["candidate"]["status"],"priced_public_path")
                (capture/"wire.jsonl").write_bytes(line_bytes+b" ")
                with self.assertRaisesRegex(ValueError,"terminal receipt"):
                    scorer.score_saved(base)


if __name__ == "__main__":
    unittest.main()
