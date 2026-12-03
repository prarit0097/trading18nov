"""Apply native IOC caps and protective brackets to all original sign-consistent seconds."""
from collections import Counter
from decimal import Decimal as D
from itertools import product
import sys

from aligned_pair import CASH,ORDERS,reserve
from gap_attribution import load_tape
from ioc_pilot import levels,price_cap
from mark_convergence import ROOT,STRESS,SYMBOLS,filehash
from mark_frontier import HISTORICAL,enterable
from mark_frontier_forward import SLOTS
from seasonal_room import save

PIN="af862dfbfa2fa20a29ca02de894cea29a0e28fb3a9cd740a0f1307d75ee804e8"


def screen(tape, t, end):
    row,book=tape.second(t)
    out=dict(t=t,room=row["room"],joint=bool(row["books"] and row["marks"]),code=row["code"],horizon=enterable(t,end))
    if not row["code"]:
        return out
    _,_,_,marks=tape.evidence(t)
    caps={};sides={};issues=[];room=D(0);details={}
    for s,c in zip(SYMBOLS,row["code"]):
        sides[s]=d=1 if c=="L" else -1
        options=[];delta=[];local=set()
        meta=tape.meta[s];tick=D(str(meta["tick_size"]))
        for ix,m in product(book["symbols"][s]["sequences"],marks[s]):
            q=tape.by_id[ix]
            bid,ask,mark=D(q["bid"]),D(q["ask"]),D(str(m["price"]))
            cap=price_cap(d,bid,ask,tick)
            sl,tp=levels(cap,tick,d)
            if ask-bid>D(".003")*bid:local.add("spread")
            if not min(sl,tp)<mark<max(sl,tp):local.add("bracket")
            target=mark-d*(ask-bid)/2
            delta.append(3*D(str(meta["contract_value"]))*(d*(target-cap)-STRESS*(target+cap)))
            options.append(cap)
        caps[s]=sorted(set(options))
        room+=min(delta)
        if local:issues.extend(s+"/"+r for r in sorted(local))
        details[s]=str(min(delta))
    risk=all(reserve(ORDERS,dict(zip(SYMBOLS,prices)),sides,tape.meta,CASH,D(0)) is not None
             for prices in product(*(caps[s] for s in SYMBOLS)))
    if not risk:issues.append("combined_reserve")
    return dict(out,issues=issues,cap_room=str(room),cap_contributions=details)


def run(slot):
    assert filehash(ROOT/"frontier_cap_screen_protocol.md")==PIN
    tape,src=load_tape(slot)
    end=slot+(645 if slot==HISTORICAL[0] else 655)
    rows=[screen(tape,t,end) for t in range(slot+25,slot+646)]
    signed=[r for r in rows if r["code"]]
    positive=[r for r in signed if D(r["room"])>0]
    compatible=[r for r in signed if not r["issues"]]
    eligible=[r for r in compatible if D(r["cap_room"])>0]
    stats=dict(seconds=len(rows),joint=sum(r["joint"] for r in rows),signed=len(signed),positive=len(positive),
               compatible=len(compatible),positive_compatible=sum(not r["issues"] for r in positive),
               capped_positive=len(eligible),with_horizon=sum(r["horizon"] for r in eligible),
               positive_exclusions=Counter(reason for r in positive for reason in r["issues"]),
               best_compatible_room=max((D(r["cap_room"]) for r in compatible),default=None))
    if stats["best_compatible_room"] is not None:stats["best_compatible_room"]=str(stats["best_compatible_room"])
    assert all(D(r["cap_room"])<=D(r["room"]) for r in signed)
    first=next((r for r in positive if r["horizon"]),None)
    save(ROOT/f"frontier_cap_screen_{slot}.json.gz",dict(protocol=PIN,slot=slot,source=src,rows=rows,
                                                        summary=stats,first_original=first,orders=0))
    print(slot,stats,flush=True)


if __name__=="__main__":
    for arg in sys.argv[1:]:
        slot=int(arg)
        assert slot in HISTORICAL+tuple(SLOTS)
        run(slot)
