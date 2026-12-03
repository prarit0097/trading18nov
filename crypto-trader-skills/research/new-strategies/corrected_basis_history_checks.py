"""Recheck local candle SHA-256, time coordinates and economic gates using exact rational arithmetic."""
from fractions import Fraction as F
from decimal import Decimal as D
from statistics import median
from collections import Counter
from math import ceil,floor
import sys

from corrected_basis_history import PIN,ROOT,source_files,META,read
from native_reactivation_checks import Q,SYMS,key,verify_pages
from native_reactivation import day0


def verdict(t,rows,meta):
    def price(s,ts):
        a=rows[s].get(ts);m=rows["MARK:"+s].get(ts)
        if a is None or m is None or a[5]<3:return None
        return (F(str(a[4])),F(str(m[4]))) if min(a[4],m[4])>0 else None
    h={s:[p for i in range(5,17) if (p:=price(s,t-60*i))] for s in SYMS}
    old={s:price(s,t-180) for s in SYMS};new={s:price(s,t-120) for s in SYMS}
    if any(len(h[s])<3 or not old[s] or not new[s] for s in SYMS):return "missing_active_inputs",None
    ratios={s:median([p/m for p,m in h[s]]) for s in SYMS};ds={}
    for s in SYMS:
        earlier=ratios[s]*old[s][1]-old[s][0]
        current=ratios[s]*new[s][1]-new[s][0]
        if earlier*current<=0:return "inconsistent_or_flat_direction",None
        ds[s]=1 if current>0 else -1
    book=sum(Q[s]*ds[s]*(new[s][0]-old[s][0]) for s in SYMS)
    mark=sum(Q[s]*abs(ratios[s]*(new[s][1]-old[s][1])) for s in SYMS)
    narrow=book-sum(Q[s]*ds[s]*ratios[s]*(new[s][1]-old[s][1]) for s in SYMS)
    if min(book,narrow)<=0 or book<=mark:return "no_trade_led_narrowing",None
    room=F(0);bracket_fail=[]
    for s in SYMS:
        p,m=new[s];d=ds[s];tick=F(meta[s]["tick_size"])
        if (p/tick).denominator!=1:return "decision_cap_risk_or_cost",None
        scale=p*(1+d*F(3,10000))/tick
        cap=tick*(floor(scale) if d>0 else ceil(scale));target=m*ratios[s]
        stop=tick*(ceil if d<0 else floor)(cap*(1-d*F(1,100))/tick)
        take=tick*(ceil if d>0 else floor)(cap*(1+d*F(2,100))/tick)
        if not min(stop,take)<m<max(stop,take):bracket_fail.append(s+"/bracket")
        room+=Q[s]*(d*(target-cap)-F(1335,1000000)*(target+cap))
    if room<=0:return "decision_cap_risk_or_cost",(room,bracket_fail)
    raise AssertionError("Positive-price hypotheses require independent full bracket, reserve and exit reconciliation before publication")


def check(raw):
    summary=read(ROOT/"corrected_basis_history_results.json.gz");meta=read(META)["demo_products"]
    assert summary["protocol"]==PIN
    for k,record in summary["blocks"].items():
        files=source_files(k);start=day0(k)
        tape=verify_pages(files,"demo",set(range(start,start+864000,60)),raw)
        assert record["sources"]=={p.name:key(p) for p in files}
        assert list(range(start+2100,start+864000,3600))==[r["t"] for r in record["rows"]]
        counts=Counter();differences=[]
        for row in record["rows"]:
            label,room=verdict(row["t"],tape,meta);counts[label]+=1
            if row["status"]!=label:differences.append((row["t"],row["status"],label))
            if room is not None:
                money,bad=room
                assert abs(F(row["decision_room"])-money)<F(1,10**18)
                assert sorted(x for x in row["decision_issues"] if x.endswith("/bracket"))==sorted(bad)
        assert not differences,differences
        assert counts==record["counts"]
        for arm in ("candidate","long","reverse"):
            assert record["standalone"][arm]["n"]==0 and record["standalone"][arm]["base_net"] is None
            assert D(record["accounts"][arm]["terminal_net"])==0
        print(k,len(record["rows"]),"rational decisions matched")


if __name__=="__main__":check("--raw" in sys.argv)
