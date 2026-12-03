"""Independently rebuild the two-venue signal, mark catch-up and costed basket exits."""
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json

ROOT=Path(__file__).resolve().parent
ALTS=("ETHUSD","SOLUSD","XRPUSD","DOGEUSD")


def near(x,y):assert isclose(x,y,rel_tol=1e-8,abs_tol=1e-7),(x,y)


def verify():
    data=(ROOT/"alt_anchor_inputs.json.gz").read_bytes();study=json.loads(gzip.decompress(data));result=json.loads((ROOT/"alt_anchor_results.json").read_bytes())
    assert result["data_sha256"]==sha256(data).hexdigest()
    prod=json.loads((ROOT/"rotation_five_receipts.json").read_bytes())["current_products"]
    units={s:3*D(prod[s]["contract_value"]) for s in (*ALTS,"BTCUSD")}
    assert [units[s] for s in ALTS]==[D(".03"),D(3),D(3),D(300)]
    totals=Counter()
    for nm,dep in study["periods"].items():
        r=result["blocks"][nm];ev={x["t"]:x for x in r["events"]}
        count=Counter();tapes={}
        for raw in dep["delta"]:
            arr=tapes.setdefault(raw["symbol"],{})
            for q in raw["rows"]:
                if q[0] in arr:assert q==arr[q[0]]
                arr[q[0]]=q
        for t in dep["clocks"]:
            count["clocks"]+=1;ret={}
            for v,ext in dep["external"].items():
                frames=[ext.get(str(t+n)) for n in (-1200,-900,-600)]
                if all(frames) and min(q[2] for q in frames)>0:ret[v]=(frames[-1][1]-frames[0][0])/frames[0][0]
            if len(ret)!=2:count["external_unavailable"]+=1;continue
            if (ret["spot"]>0)!=(ret["perp"]>0) or 0 in ret.values():count["external_disagreement"]+=1;continue
            weak=min(abs(y) for y in ret.values())
            if weak<=.00267:count["external_below_stress"]+=1;continue
            count["confirmed"]+=1
            d=1 if ret["spot"]>0 else -1;gross=cost=0
            for s in ALTS:
                seg=[tapes["MARK:"+s].get(u) for u in range(t-1200,t-300,60)]
                if not all(seg):break
                start=seg[0][1];end=seg[-1][4];value=float(units[s])*end
                gross+=value*(weak-d*((end-start)/start));cost+=value*.00267
            else:
                if gross<=cost:count["catchup_below_stress"]+=1;continue
                count["signal"]+=1;record=ev[t]
                assert record["catch_up"]["side"]==d;near(gross,record["catch_up"]["expected"]);near(cost,record["catch_up"]["cost"])
                if record["margin_comparison"] is not None:
                    for name,names in (("alt",ALTS),("btc",("BTCUSD","ETHUSD","SOLUSD","XRPUSD"))):
                        funding=D(0)
                        for s in names:
                            p=D(str(tapes["MARK:"+s][t-60][4]));tick=D(prod[s]["tick_size"])
                            stop=(p*(1-D(".01")*d)/tick).to_integral_value(rounding=ROUND_CEILING if d<0 else ROUND_FLOOR)*tick
                            take=(p*(1+D(".02")*d)/tick).to_integral_value(rounding=ROUND_CEILING if d>0 else ROUND_FLOOR)*tick
                            fee=max(D(".001"),D(prod[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
                            funding+=units[s]*(p/5+fee*(p+max(stop,take)))
                        near(float(funding),record["margin_comparison"][name]["margin"])
                        assert (funding<=D("109.44"))==record["margin_comparison"][name]["within_margin"]
                for v,sd in (("candidate",d),("long",1),("mirror",-d)):
                    endprice=0
                    for s in ALTS:
                        start=tapes["MARK:"+s].get(t);end=tapes["MARK:"+s].get(t+600)
                        if not start or not end:endprice=None;break
                        p,q=start[1],end[1];endprice+=float(units[s])*(sd*(q-p)-.00089*(q+p))
                    if endprice is None:assert record["mark"][v] is None
                    else:near(endprice,record["mark"][v])
                    for mode in ("account","standalone"):
                        if "models" not in record[mode]:continue
                        m=record[mode]["models"][v];g=f=x=0;complete=True
                        for s in ALTS:
                            l=m["legs"][s];o=tapes[s][t];assert o[5]>=3
                            tick=D(prod[s]["tick_size"]);p=D(str(o[1]))
                            stop=(p*(1-D(".01")*sd)/tick).to_integral_value(rounding=ROUND_CEILING if sd<0 else ROUND_FLOOR)*tick
                            target=(p*(1+D(".02")*sd)/tick).to_integral_value(rounding=ROUND_CEILING if sd>0 else ROUND_FLOOR)*tick
                            when=t+600;why="deadline"
                            for u in range(t,t+600,60):
                                mark=tapes["MARK:"+s].get(u)
                                if mark is None:why="missing_trigger_minute";break
                                a,hi,lo=(D(str(n)) for n in mark[1:4])
                                sl=lo<=stop if sd>0 else hi>=stop
                                tp=hi>=target if sd>0 else lo<=target
                                if sl or tp:
                                    when=u+60
                                    why="stop" if sd*(a-stop)<=0 else ("target" if sd*(a-target)>=0 else ("stop" if sl else "target"))
                                    break
                            dest=tapes[s].get(when)
                            if why=="missing_trigger_minute" or dest is None or dest[5]<3:
                                assert l["status"]!="modeled";complete=False;continue
                            assert l["status"]=="modeled" and l["exit_evidence_clock"]==when and why==l["reason"]
                            q=D(str(dest[1]))
                            if why=="target":q=min(target,q) if sd>0 else max(target,q)
                            mvg=units[s]*sd*(q-p);turn=units[s]*(q+p)
                            near(float(mvg),l["gross"]);near(float(turn*D(".00059")),l["fee"]);near(float(turn*D(".0003")),l["drag"])
                            g+=float(mvg);f+=float(turn*D(".00059"));x+=float(turn*D(".0003"));totals["leg_calculations"]+=1
                        if complete:near(g-f-x,m["net"]);near(g-1.5*(f+x),m["stress"])
                        else:assert m["net"] is None
                continue
            count["missing_alt_mark_window"]+=1
        assert count==r["counts"] and len(ev)==count["signal"]
        for key in ("account","standalone"):
            closed=[e[key]["models"]["candidate"] for e in ev.values() if e[key]["status"]=="modeled"]
            assert len(closed)==r[key]["modeled"] and sum(m["net"]>0 for m in closed)==r[key]["wins"]
            if closed:near(sum(m["net"] for m in closed),r[key]["totals"]["net"])
        totals.update(clocks=count["clocks"],confirmed=count["confirmed"],signals=count["signal"])
    print(totals)


if __name__=="__main__":verify()
