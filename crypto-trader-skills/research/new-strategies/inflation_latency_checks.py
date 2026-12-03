"""Independent receipt/denominator checks and priced synthetic boundary cases."""
from collections import Counter
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
import unittest
from urllib.parse import urlsplit,parse_qs

from inflation_latency import CONTROL,PACK,RESULT,ROOT,S,economics,price


class LatencyChecks(unittest.TestCase):
    def test_all_received_market_bodies_and_null_comparisons(self):
        inp=json.loads(gzip.decompress(PACK.read_bytes()))
        out=json.loads(RESULT.read_bytes())
        self.assertEqual(sha256(PACK.read_bytes()).hexdigest(),out["pack_sha256"])
        positions=json.loads((ROOT/"inflation_vintage_events.json").read_bytes())["events"]
        event={r["t"]:r["side"] for r in positions if r["side"] in (-1,1)}
        self.assertEqual(len(event),11)
        self.assertEqual(sorted((r["t"],r["side"]) for r in inp["events"]),sorted(event.items()))
        for v,host in (("demo","cdn-ind.testnet.deltaex.org"),("production","api.india.delta.exchange")):
            entries=[r for r in inp["receipts"] if r["venue"]==v];cases={}
            for r in entries:
                url=urlsplit(r["url"]);q=parse_qs(url.query);s=r["symbol"];t=r["start"]
                assert (t,s) not in cases
                self.assertEqual((url.scheme,url.netloc,url.path),("https",host,"/v2/history/candles"))
                self.assertEqual(q,dict(start=[str(t)],end=[str(t+664)],resolution=["5s"],symbol=[s]))
                self.assertEqual(sha256(r["raw"].encode()).hexdigest(),r["sha256"])
                item=json.loads(r["raw"])
                if r["http"]==400:
                    self.assertNotIn(s,("BTCUSD","ETHUSD"))
                    self.assertTrue(any(x["message"]=="5s resolution is supported only for BTCUSD, ETHUSD" for x in item["error"]["context"]["schema_errors"]))
                    cases[t,s]="unsupported";continue
                self.assertTrue(item["success"]);self.assertEqual(r["http"],200)
                seq={p["time"]:p for p in item["result"]}
                self.assertEqual(len(seq),len(item["result"]))
                self.assertTrue(all(k%5==0 and t<=k<=t+660 for k in seq))
                if t==CONTROL:
                    rr=out["control"][v][s]
                    self.assertGreater(len(seq),100)
                    self.assertEqual(rr["bars"],len(seq))
                    self.assertEqual(rr["active3"],sum(z["volume"]>=3 for z in seq.values()))
                    cases[t,s]="positive_control"
                else:
                    self.assertEqual(seq,{})
                    cases[t,s]="empty"
            self.assertEqual(Counter(cases.values()),{"positive_control":2,"unsupported":18,"empty":22})
            self.assertTrue(all(cases[t,s]=="empty" for t in event for s in ("BTCUSD","ETHUSD")))
            all_names=(*S,*("MARK:"+s for s in S))
            for name in all_names:
                if name in ("BTCUSD","ETHUSD"):continue
                self.assertTrue(all(cases[t,name]=="unsupported" for t in inp["probes"]))
            periods=out["venues"][v]["periods"]
            for y,n in (("2025",7),("2026",4)):
                for name in ("trade","mark",*all_names):
                    state=periods[y][name]
                    self.assertEqual((state["scheduled"],state["all_delays_matched"]),(n,0))
                    for dd in ("5","30","60"):
                        for sub in ("all","matched"):
                            for direction in ("cpi","long","reverse"):
                                economics_=state["delays"][dd][sub][direction]
                                self.assertEqual((economics_["n"],economics_["wins"]),(0,0))
                                self.assertTrue(all(economics_[k] is None for k in ("net","gross","fee","drag","stress")))

    def test_row_threshold_fixed_endpoints_and_cross_contract_costs(self):
        t=1741782600
        def candle(z,p,v):return dict(time=z,open=p,close=p,high=p,low=p,volume=v)
        sample=[candle(t+5,100,3),candle(t+30,101,2),candle(t+60,99,3),
                candle(t+605,104,3),candle(t+630,100,3)]
        res=dict(http=200,raw=json.dumps(dict(success=True,result=sample)),symbol="ETHUSD",start=t)
        specs={s:dict(tick_size="0.05",contract_value=q) for s,q in zip(S,(".001",".01","1","1"))}
        self.assertEqual(price(res,t,30,"ETHUSD",specs)["state"],"insufficient_volume")
        self.assertEqual(price(res,t,60,"ETHUSD",specs)["state"],"missing_endpoint_bar")
        result=price(res,t,5,"ETHUSD",specs)
        self.assertEqual((result["entry"],result["exit"]),("100","104"))
        for sd in (1,-1):
            evt=economics({s:result for s in S},sd,specs)
            units=sum(3*D(specs[s]["contract_value"]) for s in S)
            gross=units*sd*4;cost=units*204*D(".00089")
            self.assertAlmostEqual(evt["net"],float(gross-cost))
            self.assertAlmostEqual(evt["stress"],float(gross-D("1.5")*cost))
        self.assertIsNone(economics({"ETHUSD":result,"SOLUSD":dict(state="unsupported")},1,specs))


if __name__=="__main__":unittest.main()

