"""Verify public outcomes and count one-window selection independently in the original workbook."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from math import isclose
from pathlib import Path
import sys
from openpyxl import load_workbook

from catalogue_pair_check import WORKBOOK, SHA, WINDOWS, KEY
from seasonal_room_checks import grid
from r6_session_transport_checks import leg as independent_leg
from basket_replay import plan, reserve

HERE = Path(__file__).resolve().parent
def read(name):return json.loads(gzip.decompress((HERE/name).read_bytes()))


def workbook_screen():
    assert sha256(WORKBOOK.read_bytes()).hexdigest()==SHA
    book=load_workbook(WORKBOOK,read_only=True,data_only=True)
    pairs=defaultdict(dict)
    try:
        rows=book["Delta backtests"].values
        headers=next(r for r in rows if "Window" in r and "Catalogue ID" in r)
        for cells in rows:
            row=dict(zip(headers,cells)); win=WINDOWS.get(row.get("Window"))
            if not win or not row.get("Catalogue ID"):continue
            market,index=win;key=(market,*(row.get(k) for k in KEY))
            assert index not in pairs[key]
            n=row["Closed trades / lots"]
            after=row["P&L after all costs (quote)"]-.5*(row["Fees (quote)"]+row["Spread & slippage (quote)"])
            pairs[key][index]=bool(n>=30 and after>0)
    finally:book.close()
    counts=Counter()
    for data in pairs.values():
        if len(data)!=2:continue
        counts["paired"]+=1;counts["reference"]+=data[0];counts["later"]+=data[1];counts["both"]+=all(data.values())
    assert counts["both"]==27
    return dict(counts)


def shortlist_affordability():
    """Only pre-entry/entry capacity at original anchor times common to the two public archives."""
    census=read("openlot_census_results.json.gz")["sources"]
    meta=read("openlot_802_market.json.gz")["products"]["demo"]
    history=defaultdict(dict)
    for n in (1,2):
        for page in read(f"native_reactivation_november_demo_{n}.json.gz"):
            history[page["symbol"]].update((r[0],r) for r in page["rows"])
    coins=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
    out={}
    for family in ("1961","4122","5364"):
        clocks=defaultdict(set)
        for e in census[family]["blocks"]["nov28_dec02"]["events"]:
            if 1795824000<=e["t"]<1796169600:clocks[e["t"]].add(e["side"])
        tallies=Counter()
        for t,sides in sorted(clocks.items()):
            if len(sides)>1:tallies["source_conflict"]+=1;continue
            side=dict.fromkeys(coins,next(iter(sides)))
            prev={s:history[s].get(t-60) for s in coins}
            if not all(r and r[5]>0 for r in prev.values()):tallies["inactive_prior"]+=1;continue
            x=plan({s:[dict(close=r[4],volume=r[5])] for s,r in prev.items()},side,t,meta,D("136.8"),D(0))
            if x is None:tallies["planning_veto"]+=1;continue
            if any(t not in history[s] or history[s][t][5]<3 for s in coins):tallies["thin_entry"]+=1;continue
            capacity=reserve(x[0],{s:D(str(history[s][t][1])) for s in coins},side,meta,D("136.8"),D(0))
            tallies["checks_passed" if capacity is not None else "opening_veto"]+=1
        out[family]=dict(tallies)
    return out


def verify():
    z=read("runner_tranche_results.json.gz"); assert z["orders"]==0
    meta=read("openlot_802_market.json.gz")["products"]
    for month,r in z["blocks"].items():
        for fname,digest in r["archives"].items():assert sha256((HERE/fname).read_bytes()).hexdigest()==digest
        minutes={"demo":defaultdict(dict),"production":defaultdict(dict)}
        for fname in r["archives"]:
            v="demo" if "demo" in fname else "production"
            for p in read(fname):
                minutes[v][p["symbol"]].update((row[0],row) for row in p["rows"])
        times=grid("2026-"+("07" if month=="july" else "08")+"-11")[-504:]
        assert sum(r["counts"].values())==len(times)==504
        detected=defaultdict(set)
        for s,stream in r["lots"].items():
            all_rows=defaultdict(list)
            for entry,key,side,size,ex,kind in stream:all_rows[entry,key,side].append((ex,kind,size))
            for (entry,key,side),group in all_rows.items():
                times_taken=[ex for ex,kind,size in group if kind=="TP1"]
                if not times_taken:continue
                ex=min(times_taken)
                if any(kind!="TP1" for t,kind,_ in group if t==ex):continue
                if any(t is None or t>ex for t,_,_ in group) and ex+1200 in times:detected[ex+1200].add(side)
        events={t:next(iter(side)) for t,side in detected.items() if len(side)==1}
        assert {t:found[0][3] for t,found in r["offers"]}==events
        for venue,table in r["models"].items():
            for arm,stats in table.items():
                for t,state,net,account_state,account_net in stats["outcomes"]:
                    if state!="modeled":continue
                    side=1 if arm=="all_long" else events[t]*(-1 if arm=="reversed" else 1)
                    amounts=[]
                    for s in ("BTCUSD","ETHUSD","SOLUSD","XRPUSD"):
                        kind,leg=independent_leg(minutes[venue],meta[venue][s],s,t,side)
                        assert kind=="modeled"
                        amounts.append(leg)
                    assert isclose(sum(x["net"] for x in amounts),net,abs_tol=1e-9)
                    assert account_state==state and isclose(net,account_net,abs_tol=1e-9)
            for row in r["diagnostics"][venue]:
                if row["status"]!="priced":continue
                s,t=row["s"],row["t"];a,b=[minutes[venue][s][u] for u in (t,t+600)]
                assert a[5]>=3 and b[5]>=3
                scale=3*float(meta[venue][s]["contract_value"])
                gross=scale*(b[1]-a[1])*events[t];cost=scale*(a[1]+b[1])*.00089
                assert isclose(gross-cost,row["net"],abs_tol=1e-10)
    return True


if __name__=="__main__":
    print("Archive and economic verification",verify())
    if "--workbook" in sys.argv:
        print("Single-window workbook screens",workbook_screen())
        print("Native four-coin entry feasibility",shortlist_affordability())
