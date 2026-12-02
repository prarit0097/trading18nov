"""Read-only reproduction of the paired settled catalogue screen used on 3 Dec 2026."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from openpyxl import load_workbook

WORKBOOK = next((Path(__file__).resolve().parents[2]/"outputs").glob("*/stratergies.xlsx"))
SHA = "01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be"
WINDOWS = {"Reference": ("Delta",0), "Later": ("Delta",1),
           "Binance · Reference": ("Binance",0), "Binance · Later": ("Binance",1)}
KEY = ("Catalogue ID","Group","Rule","Market","Exit rule","Archived interval","Order family","Replay interval",
       "Original Pine version","Repair applied")


def screen(path):
    if sha256(path.read_bytes()).hexdigest()!=SHA:
        raise ValueError("Different workbook version")
    book=load_workbook(path,read_only=True,data_only=True)
    pairs={}
    try:
        rows=book["Delta backtests"].values
        header=next(r for r in rows if "Catalogue ID" in r and "Window" in r)
        for raw in rows:
            if not raw:
                continue
            row=dict(zip(header,raw))
            window=WINDOWS.get(row.get("Window"))
            if window is None or row.get("Catalogue ID") is None:
                continue
            family,leg=window
            key=(family,*(row.get(k) for k in KEY))
            p=pairs.setdefault(key,[None,None])
            if p[leg] is not None:
                raise ValueError("Duplicate configuration in same window")
            p[leg]=row
    finally:
        book.close()
    counts=Counter()
    retained=[]
    for key,p in pairs.items():
        if None in p:
            continue
        counts["paired"]+=1
        if any(r["Closed trades / lots"]<30 for r in p):
            continue
        counts["both_30_closes"]+=1
        if any(r["P&L after all costs (quote)"]<=0 for r in p):
            continue
        counts["base_positive"]+=1
        settled=all(r["Unsettled"]==0 for r in p)
        counts["base_positive_zero_unsettled"]+=settled
        legs=[]
        for r in p:
            net=r["P&L after all costs (quote)"]
            stressed=net-.5*(r["Fees (quote)"]+r["Spread & slippage (quote)"])
            n=r["Closed trades / lots"]
            legs.append(dict(window=r["Window"],closes=n,wins=round(n*r["Win rate after all costs"]),
                             unsettled=r["Unsettled"],net=net,stressed=stressed,
                             realized_close_drawdown=r["After-cost max DD (quote)"]))
        if any(r["stressed"]<=0 for r in legs):
            continue
        counts["stressed_positive"]+=1
        if settled:
            retained.append(dict(configuration=dict(zip(("window_family",*KEY),key)),legs=legs))
    return dict(workbook_sha256=SHA,counts=dict(counts),retained=retained)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("workbook",nargs="?",type=Path,default=WORKBOOK)
    print(json.dumps(screen(p.parse_args().workbook),ensure_ascii=False,indent=2))
