"""Audit sealed transitions and distinguish a filled, unrelated, and genuinely canceled order."""
from collections import Counter
from hashlib import sha256
import json
from cancel_release import ROOT,WORK,SYMS,common,prepare,broker


def controls(deps):
    plain,observed,worker,_=deps
    start=1600000200
    bars=[dict(openTime=(start+i*1800)*1000,closeTime=(start+(i+1)*1800)*1000,
               open=100,high=101,low=99,close=100,volume=100) for i in range(7)]
    windows={"direct":dict.fromkeys(SYMS,[bars])}
    body='''//@version=5
strategy("Actual and wrong IDs", overlay=true)
if bar_index == 1
    strategy.entry("Far",strategy.long,qty=1,stop=150)
if bar_index == 2
    strategy.cancel("Absent")
if bar_index == 3
    strategy.cancel("Far")
if bar_index == 4
    strategy.entry("Live",strategy.long,qty=1,stop=95)
if bar_index == 5
    strategy.cancel("Live")
'''
    p=WORK/"independent-fixture.json";p.write_text(json.dumps([dict(id=2,code=body)]),encoding="utf8")
    first=broker(windows,plain,worker,p)["direct"];second=broker(windows,observed,worker,p)["direct"]
    for s in SYMS:
        assert first[s]["segments"]==second[s]["segments"]
        rows=second[s]["cancel"]
        assert [(r[1],r[2],r[3],len(r[4])) for r in rows]==[("Absent",1,1,0),("Far",1,0,1),("Live",0,0,0)]
        assert rows[1][4][0][2]==150
        assert first[s]["segments"][0]["open"]==[[(start+5*1800)*1000,100,1]]


def verify():
    z=common.load(ROOT/"cancel_release_results.json.gz")
    assert z["orders"]==0
    assert z["protocol"]==sha256((ROOT/"cancel_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    deps=prepare();assert sha256(deps[0].read_bytes()).hexdigest()==z["plain_engine_sha256"]
    assert sha256(deps[1].read_bytes()).hexdigest()==z["observer_sha256"]
    controls(deps);out={}
    for label,block in z["blocks"].items():
        shared=Counter()
        for filename,h in block["market_dependencies"].items():
            assert "_demo_" in filename and sha256((ROOT/filename).read_bytes()).hexdigest()==h
        for s,o in block["observer"].items():
            calls=o["cancel"];sub=o["submit"]
            for time,ident,num_before,num_after,removed in calls:
                assert ident in ("BBandLE","BBandSE") and time%1800==0
                assert num_before==num_after and not removed
                shared["cancel_calls"]+=1
                if num_before:shared["different_order_present"]+=1
            for at,identifier,stop,d,typ,price in sub:
                assert typ=="stop" and at%1800==0
                assert (identifier=="BBandLE" and d==1 and price>=stop) or (identifier=="BBandSE" and d==-1 and price<=stop)
                shared["marketable"]+=1
        assert shared["cancel_calls"]==block["counts"]["noop_calls"]==block["counts"]["cancel_calls"]
        assert shared["marketable"]==block["counts"]["submitted"]
        assert not block["events"] and not block["models"] and not block["evaluated"]
        assert sum(block["classifications"].values())==336
        out[label]=dict(shared)
    return out


if __name__=="__main__":print(verify())
