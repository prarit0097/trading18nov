"""Verify production price paths, split original gains into fill credit and price movement."""
from collections import Counter,defaultdict
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
from pathlib import Path
from statistics import median
from math import isclose
import gzip
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parent
QTY={"BTCUSD":D(".003"),"ETHUSD":D(".03"),"SOLUSD":D(3),"XRPUSD":D(3)}


def dec(x):return D(str(x))


def near(a,b):assert isclose(float(a),float(b),abs_tol=1e-8,rel_tol=1e-10),(a,b)


def pnl(start,end,size):
    gross=(end-start)*size;commission=D(".00059")*(end+start)*size;allowance=D(".0003")*size*end
    return gross,commission,allowance,gross-commission-allowance


def verify():
    pack=(ROOT/"peer_public_inputs.json.gz").read_bytes()
    a=json.loads(gzip.decompress(pack))
    out=json.loads((ROOT/"peer_public_results.json").read_bytes());assert hashlib.sha256(pack).hexdigest()==out["input_sha256"]
    original=json.loads((ROOT/"passive_extension.json").read_bytes())
    archive=(ROOT/"delta-r3-extension.json.gz").read_bytes()
    assert hashlib.sha256(archive).hexdigest()==original["source"]["sha256"]
    history={lab:{s:{r["time"]:r for r in bars} for s,bars in v.items()} for lab,v in json.loads(gzip.decompress(archive)).items()}
    tapes=defaultdict(dict)
    for receipt in a["observations"]:
        table=tapes[receipt["symbol"],receipt["resolution"]]
        for q in receipt["rows"]:
            if q[0] in table:assert table[q[0]]==q
            table[q[0]]=q
    counts=Counter();expense=defaultdict(lambda:defaultdict(D));origin=defaultdict(list)
    keys=lambda e:(e["symbol"],e["entry"])
    for lab,v in original["blocks"].items():
        saved={keys(e):e for e in a["events"] if e["block"]==lab and e["original"]=="closed"}
        assert set(saved)==set(map(keys,v["rules"]["peer_dip_bid"]["fills"]))
        unresolved=[e for e in a["events"] if e["block"]==lab and e["original"]=="unresolved"]
        assert len(unresolved)==v["rules"]["peer_dip_bid"]["counters"]["unresolved_exit"]
        for e in unresolved:
            assert any(keys(o)==keys(e) and o["limit"]==e["entry_price"] for o in v["unresolved_exit_observations"])
    for e,r in zip(a["events"],out["events"],strict=True):
        s,t=keys(e);assert (s,t)==keys(r);g=e["block"];u=QTY[s];original_tape=history[g][s]
        assert original_tape[t-120]["close"]==e["reference"] and original_tape[t-120]["volume"]==e["reference_volume"]
        tick=dec(a["products"][s]["tick_size"]);series=tapes[s,"1m"];marks=tapes["MARK:"+s,"1m"]
        m=marks[t-120]
        limit=(dec(e["entry_price"])*dec(m[4])/dec(e["reference"])/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
        near(limit,r["limit"]);q=series.get(t);z=series.get(t+600)
        if not q:status="missing_entry"
        elif q[5]>0 and dec(q[1])<=limit:status="opening_crossed"
        elif q[5]<3:status="insufficient_volume"
        elif dec(q[3])+tick<=limit:status="penetrated"
        else:status="no_tick_through"
        assert r["status"]==status
        for key,beg,end in (("mark",marks.get(t),marks.get(t+600)),("active_move",q,z)):
            if not beg or not end or key=="active_move" and min(beg[5],end[5])<=0:
                assert key not in r;continue
            measure=pnl(dec(beg[1]),dec(end[1]),u)
            for k,b in zip(("gross","fee","drag","net"),measure):near(b,r[key][k])
        if s in ("ETHUSD","BTCUSD"):
            micro=[p for k,p in tapes[s,"5s"].items() if t<=k<t+60];assert len(micro)==r["five_second"]["rows"]
        if status=="penetrated":
            stop=(limit*D(".99")/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
            target=(limit*D("1.02")/tick).to_integral_value(rounding=ROUND_CEILING)*tick
            exitpx=None;time=None
            for stamp in range(t,t+600,60):
                b=series.get(stamp)
                if not b:break
                if not b[5]:continue
                price,hi,lo=map(dec,b[1:4])
                if stamp>t and price<=stop:exitpx,time=price,stamp;break
                if stamp>t and price>=target:exitpx,time=target,stamp;break
                if lo<=stop:exitpx,time=stop,stamp+60;break
                if stamp>t and hi>=target:exitpx,time=target,stamp+60;break
            else:
                if z and z[5]>0:exitpx,time=dec(z[1]),t+600
            if exitpx is None:assert "bracket" not in r
            else:
                assert time==r["exit_time"];near(exitpx,r["exit_price"])
                for key,val in zip(("gross","fee","drag","net"),pnl(limit,exitpx,u)):near(val,r["bracket"][key])
            if q and z and q[5]>0 and z[5]>0:
                near((dec(q[1])-limit)*u,r["discount_gross"])
                near(pnl(limit,dec(z[1]),u)[-1],r["conditional_endpoint"]["net"])
        prefix=e["original"]+"/"
        for group in (prefix+g,prefix+"all"):
            counts[group]+=1
            if "bracket" in r:
                expense[group]["n"]+=1;expense[group]["net"]+=dec(r["bracket"]["net"])
        if e["original"]=="closed":
            lo=dec(e["entry_price"]);start=dec(original_tape[t]["open"]);exitpx=dec(e["exit_price"]);assert start>lo
            gross,fee,drag,net=pnl(lo,exitpx,u)
            for actual,calc in zip((e["gross"],e["fee"],e["drag"]),(gross,fee,drag)):near(actual,calc)
            v=dict(gross_fill_credit=u*(start-lo),gross_future_move=u*(exitpx-start),original_gross=gross,original_net=net,
                   entry_minute_open_net_same_exit=pnl(start,exitpx,u)[-1])
            near(v["gross_fill_credit"]+v["gross_future_move"],gross)
            for bound in (g,"all"):origin[bound].append(v)
    for key,n in counts.items():
        assert n==out["groups"][key]["n"] and expense[key]["n"]==out["groups"][key]["bracket"]["n"]
        if expense[key]["n"]:near(expense[key]["net"],out["groups"][key]["bracket"]["net"])
    out={g:dict(n=len(v),**{k:str(sum(row[k] for row in v)) for k in v[0]}) for g,v in origin.items()}
    path=ROOT/"peer_public_original_attribution.json"
    if "--write" in sys.argv:path.write_text(json.dumps(out,separators=(",",":"))+"\n",encoding="utf8")
    assert json.loads(path.read_bytes())==out
    print(out)


if __name__=="__main__":verify()
