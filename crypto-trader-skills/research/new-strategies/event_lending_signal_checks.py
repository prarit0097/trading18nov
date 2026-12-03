"""Independent event-clock enrollment and edge cases for historical Delta entry minutes."""
from collections import defaultdict
import json

from event_lending_signals import ROOT, enroll, run
from seasonal_room import read


def reference(events,start,end):
    groups=defaultdict(list)
    for row in events:
        groups[row["confirmed"]].append(row)
    found=[]
    for u,group in sorted(groups.items()):
        before=sum(r["debt"] for r in events if u-900<r["confirmed"]<u)
        delta=sum(r["debt"] for r in group)
        t=u+61
        while t%60:
            t+=1
        if start<=t<end and before<100_000_000_000<=before+delta:
            found.append((u,t,before,delta,before+delta))
    times=sorted({r[1] for r in found})
    funding=[t for t in times if (t-1)//3600!=(t+600)//3600]
    return found,funding,[t for t in times if t not in funding]


def events(cases):
    return [dict(confirmed=t,block=i,index=0,block_hash=str(i),debt=amount*10**6,asset="USDC")
            for i,(t,amount) in enumerate(cases,1)]


def compare(rows,start,end,target):
    actual=enroll(rows,start,end)
    fields=("confirmed","entry","prior_units_e6","added_units_e6","total_units_e6")
    got=[tuple(item[k] for k in fields) for item in actual["all_triggers"]]
    expected,veto,entries=reference(rows,start,end)
    assert (got,actual["funding_veto"],actual["tradable"])==(expected,veto,entries)
    if target is not None:
        assert [w[1] for w in got]==target
    return actual


def check():
    # Same-block splitting, expiry at exactly 900s, and an unbroken above-threshold episode.
    compare(events([(1800,70000),(1800,30000),(1801,50000),(2700,50000)]),0,5000,[1920,2820])
    # A confirmation exactly on the minute has to wait for the strict order delay.
    # The interval ending on a funding hour and the new hour itself both veto.
    assert compare(events([(2880,100000),(6480,100000)]),0,8000,[3000,6600])["tradable"]==[]
    assert compare(events([(35900,100000)]),36000,40000,[36000])["funding_veto"]==[36000]
    assert compare(events([(35900,100000)]),35000,36000,[])["tradable"]==[]
    assert compare(events([(1900,99999)]),0,5000,[])["all_triggers"]==[]
    source=read(ROOT/"event_lending_chain.json.gz")
    out=run()
    for name,g in source["blocks"].items():
        independently=compare(g["events"],g["period_start"],g["period_end"],None)
        assert independently==out["blocks"][name]
        print(name,len(independently["tradable"]),"admissible decision times before market/risk checks")


if __name__=="__main__":
    check()
