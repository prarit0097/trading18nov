"""Audit archived mark extrema, gap counts, crossed levels and quote-delay fixtures."""
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
import sys

from vol_queue_path import ROOT,after_trigger,audit,jsonzip,touched


def fixtures():
    s="BTCUSD"
    assert touched({"price":"101"},D("99"),D("102"),1) is None
    assert touched({"price":"99"},D("99"),D("102"),1)=="stop"
    assert touched({"price":"98"},D("101"),D("98"),-1)=="target"
    bounds=lambda host:(Fraction(100),Fraction(100))
    mark=dict(received_ms=100000)
    q=dict(received_ms=100950,observation_seq=7,publish_us=101000000,exchange_us=100900000,
           bid="99.8",ask="100.1",bid_contracts="3",ask_contracts="4")
    ack=dict(event="subscribed",received_ms=90000,channels=[dict(name="ob_l1",symbols=[s])])
    controls=[dict(event="connection_open",received_ms=89999),ack]
    assert after_trigger(s,mark,[q],controls,bounds,200,1)==[D("99.8")]
    assert after_trigger(s,mark,[q],controls,bounds,200,-1)==[D("100.1")]
    assert after_trigger(s,mark,[dict(q,bid_contracts="2")],controls,bounds,200,1) is None
    assert after_trigger(s,mark,[dict(q,exchange_us=95000000)],controls,bounds,200,1) is None
    assert after_trigger(s,mark,[q],controls,bounds,101,1) is None


def check(slot):
    import json
    fixtures()
    d=jsonzip(ROOT/f"vol_queue_path_{slot}_results.json.gz")
    assert d==json.loads(json.dumps(audit(slot,False)))
    name=ROOT/d["mark_file"]
    assert d["marks_sha256"]==sha256(name.read_bytes()).hexdigest()
    allmarks=jsonzip(name)["marks"]
    for s,r in d.get("legs",{}).items():
        if "initial" not in r or "final" not in r:
            assert r["state"]=="path_incomplete" and "no_certain_prior_mark" in r["issues"]
            continue
        marks=[q for q in allmarks if q["symbol"]==s and r["initial"][0]<=q["observation_seq"]<=r["final"][-1]]
        values=[D(q["price"]) for q in marks];assert len(values)==r["parts"]
        assert min(values)==D(r["lowest"]) and max(values)==D(r["highest"])
        assert all(a["observation_seq"]<b["observation_seq"] and a["received_ms"]<=b["received_ms"] for a,b in zip(marks,marks[1:]))
        gaps=[(b["received_ms"]-a["received_ms"]+1,(b["publish_us"]-a["publish_us"])/1000) for a,b in zip(marks,marks[1:])]
        assert max((t for t,_ in gaps),default=None)==r["max_callback_gap_ms"] and max((t for _,t in gaps),default=None)==r["max_pub_gap_ms"]
        if r["crossing_frames"]==0:
            for val in r["levels"].values():
                low,hi=sorted(map(D,val))
                assert low<min(values)<=max(values)<hi
        if r["issues"]:assert r["state"]=="path_incomplete" and r["trigger_quote_net"] is None
    assert d["account_pnl"] is None and d["orders"]==0
    print(slot,d["role"],"mark thresholds and coverage verified")


if __name__=="__main__":
    for a in sys.argv[1:]:check(int(a))
