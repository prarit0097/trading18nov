"""Describe win frequency on the fixed 45-day passive extension using paired UTC-day blocks."""
import json
import random
from pathlib import Path

from collect import utc


def compare(source):
    names=("peer_dip_bid","wick_supply_offer","volume_node_recoil")
    periods=[]
    for b in source["blocks"].values():
        days=[[ [0,0,0.] for _ in names] for _ in range(15)]
        for i,n in enumerate(names):
            for r in b["rules"][n]["fills"]:
                j=(r["entry"]-utc(b["first_utc"]))//86400
                net=r["gross"]-r["fee"]-r["drag"]
                days[j][i][0]+=1
                days[j][i][1]+=net>0
                days[j][i][2]+=net
        periods.append(days)
    # Pair market exposure across rules, keep periods separate and include idle days.
    blocks=[]
    for days in periods:
        blocks.append([[[sum(days[d][i][k] for d in range(j,j+3)) for k in range(3)]
                         for i in range(len(names))] for j in range(0,len(days),3)])
    def totals(chosen):
        return [[sum(b[i][k] for b in chosen) for k in range(3)] for i in range(len(names))]
    base=totals([block for period in blocks for block in period])
    bands=[[] for _ in names]
    rng=random.Random(20261203)
    for _ in range(10000):
        draws=[b for p in blocks for b in rng.choices(p,k=len(p))]
        for i,(n,w,pnl) in enumerate(totals(draws)):
            if n:
                bands[i].append((w/n,pnl/n))
    report={}
    for i,name in enumerate(names):
        n,w,pnl=base[i]
        ci=[]
        for k in range(2):
            v=sorted(pair[k] for pair in bands[i])
            ci.append([v[int(len(v)*.025)],v[int(len(v)*.975)]])
        report[name]=dict(resolved=n,wins=w,observed_win_rate=w/n,net_usd=pnl,net_per_resolution=pnl/n,
                          resamples_with_resolutions=len(bands[i]),win_rate_interval=ci[0],net_per_resolution_interval=ci[1])
    return dict(block_days=3,calendar_days=45,draws=10000,seed=20261203,
                caveat="Descriptive 95% paired non-overlapping three-day-block bootstrap within each period. "
                       "Intervals condition on resolved hypothetical fills, exclude uncertain exits, and are not "
                       "adjusted for selecting strategies. Future profitability requires independent fills.",rules=report)


if __name__=="__main__":
    out=compare(json.loads(Path("passive_extension.json").read_bytes()))
    Path("win-uncertainty.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    for name, r in out["rules"].items():
        print(name,r["wins"],r["resolved"],r["win_rate_interval"],r["net_per_resolution_interval"])
