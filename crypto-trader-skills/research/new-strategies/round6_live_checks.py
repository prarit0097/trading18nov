"""Offline timing, cross-market readiness, source identity and causal regression checks."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from round6_live import ROOT, SYMBOLS, capture, decode, prefetch

SLOT = 3600*10000+900


def fake_source(kind,sym,first,count):
    rows=[]
    for i in range(count):
        t=(first+300*i)*1000
        if kind=="kline":
            rows.append([t,"100","120","99",str(100*1.008**i),"100",t+299999,"900",30,"67","600","0"])
        else:
            value= 100+i if kind=="oi" else (2+.01*i if kind=="top" else 2-.01*i)
            rows.append(dict(timestamp=t,symbol=sym+"T",sumOpenInterest=str(value),longShortRatio=str(value)))
    return dict(rows=rows)


def delta(path,**params):
    if path=="/history/candles":
        return [dict(time=t,open=100,high=101,low=99,close=100,volume=100)
                for t in range(SLOT-7200,SLOT,300)]
    if path.startswith("/l2orderbook/"):
        return dict(symbol=path.split("/")[-1],last_updated_at=(SLOT+1)*1000000,
                    buy=[dict(price=99,size=10)],sell=[dict(price=101,size=10)])
    raise AssertionError("Unexpected public test request")


class ForwardChecks(unittest.TestCase):
    def test_exact_grid_and_source_identity(self):
        x=fake_source("kline","BTCUSD",SLOT-2400,7)
        self.assertEqual(max(decode("kline","BTCUSD",x,SLOT-2400,7)),SLOT-600)
        x["rows"][0][6]+=1
        with self.assertRaises(ValueError):decode("kline","BTCUSD",x,SLOT-2400,7)
        y=fake_source("oi","ETHUSD",SLOT-2400,7)
        with self.assertRaises(ValueError):decode("oi","BTCUSD",y,SLOT-2400,7)
        y["rows"].pop()
        with self.assertRaises(ValueError):decode("oi","ETHUSD",y,SLOT-2400,7)

    def test_evidence_veto_keeps_raw_suggestion(self):
        ext=prefetch(SLOT,fake_source,lambda:SLOT-15)
        with patch("round6_live.product",return_value={}),patch("round6_live.check_budget",return_value={"status":"illustrative_budget_pass"}):
            capture_data=lambda external,prior,now,**kw:capture(SLOT,external,prior,delta,lambda:now,**kw)
            good=capture_data(ext,{},SLOT+2)
            self.assertFalse(good["reasons"])
            self.assertEqual(good["findings"]["position_build"]["status"],"illustrative_budget_pass")
            self.assertEqual(capture_data(ext,{},SLOT+2,reserved={"position_build":SLOT+30})["findings"]["position_build"]["status"],"prior_diagnostic_hold_window")
            late=deepcopy(ext)
            late["finished"]=SLOT+.25
            bad=capture_data(late,{next(iter(ext["fingerprints"])):"older"},SLOT+10)
            self.assertIn("previously_observed_input_revised",bad["reasons"])
            self.assertIn("external_inputs_not_observed_in_prior_minute",bad["reasons"])
            self.assertIn("incomplete_or_stale_delta_books",bad["reasons"])
            self.assertEqual(bad["findings"]["position_build"],dict(sides=dict.fromkeys(SYMBOLS,1),status="evidence_veto"))

    def test_archive_alignment(self):
        data=json.loads((ROOT/"round6_live-calibration.json").read_bytes())
        self.assertTrue(data["alignment_verified"])
        for s in SYMBOLS:
            checks=data["markets"][s]["checks"]
            self.assertEqual((checks["kline"]["exact"],checks["oi"]["exact"]),(7,7))
            self.assertTrue(all(checks[k]["same_stamp_best"] for k in ("oi","top","crowd")))


if __name__=="__main__":
    unittest.main()
