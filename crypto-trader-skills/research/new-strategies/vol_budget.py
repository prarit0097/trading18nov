"""Evaluate the frozen ten-minute cost gate offline against public Delta India candles."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "positioning_public_evidence.json.gz"
REG = "7eea2db2fa458c7f0ed86e9a08b192f3daf60fb9bc4e789165b2417f151f0cc0"
SOURCE = "f2216e884567d6e37a120c956101baf196a78ae31badaa7debe7a3155be94017"
BLOCKS = {"july":(1784160000,1785456000), "august":(1786838400,1788134400)}
SYMS = ("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
R = D(".00089")
MODELS = ("perfect_direction","common_direction","last_direction","always_long")


def load_prices():
    assert sha256((ROOT/"vol_budget_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==REG
    packed=DATA.read_bytes()
    assert sha256(packed).hexdigest()==SOURCE
    products={}
    blocks={k:{s:{} for s in SYMS} for k in BLOCKS}
    for key,rec in json.loads(gzip.decompress(packed)).items():
        raw=rec["raw"].encode()
        assert sha256(raw).hexdigest()==rec["sha256"] and rec["url"].startswith("https://api.india.delta.exchange/v2/")
        obj=json.loads(raw,parse_float=D)
        assert obj["success"] is True
        if key.startswith("product_"):
            spec=obj["result"]
            products[spec["symbol"]]=3*D(spec["contract_value"])
            continue
        label,s,a,b=key.split("_")
        for bar in obj["result"]:
            t,p,v=bar["time"],D(bar["open"]),D(bar["volume"])
            assert int(a)<=t<int(b) and t%300==0 and t not in blocks[label][s]
            assert p>0 and v>=0 and v==int(v)
            blocks[label][s][t]=(p,v)
    assert [products[s] for s in SYMS]==list(map(D,(".003",".03","3","3")))
    return products,blocks


def priced(series, clock):
    row=series.get(clock)
    return row[0] if row and row[1]>=3 else None


def observation(t,series,units):
    legs=[]
    for s in SYMS:
        previous=[priced(series[s],u) for u in range(t-3900,t,300)]
        if None in previous:
            return dict(t=t,gate="unknown_history")
        legs.append((units[s],previous[::2],priced(series[s],t),priced(series[s],t+600)))
    history_room=sum(q*(abs(b-a)-R*(a+b)) for q,h,_,_ in legs for a,b in zip(h,h[1:]))
    row=dict(t=t,gate="selected" if history_room>0 else "rejected",trailing_six_net=history_room)
    if any(a is None or b is None for _,_,a,b in legs):
        return row
    moves=[q*(b-a) for q,_,a,b in legs]
    fee_and_drag=R*sum(q*(a+b) for q,_,a,b in legs)
    trend=[(h[-1]>h[-2])-(h[-1]<h[-2]) for _,h,_,_ in legs]
    gross=dict(perfect_direction=sum(map(abs,moves)),common_direction=abs(sum(moves)),
               always_long=sum(moves),last_direction=sum(d*x for d,x in zip(trend,moves)) if all(trend) else None)
    return dict(row,cost=fee_and_drag,gross=gross)


def metrics(sample,model):
    observed=[r for r in sample if "gross" in r and r["gross"][model] is not None]
    net=[r["gross"][model]-r["cost"] for r in observed]
    stressed=[r["gross"][model]-D("1.5")*r["cost"] for r in observed]
    return dict(observed=len(observed),positive=sum(v>0 for v in net),stress_positive=sum(v>0 for v in stressed),
                net_usd=float(sum(net)),mean_net_usd=float(mean(net)) if net else None,
                stress_mean_usd=float(mean(stressed)) if stressed else None)


def summarize(rows):
    counts=Counter(r["gate"] for r in rows)
    report=dict(scheduled=len(rows),counts=dict(counts),cohorts={})
    for k in ("selected","rejected"):
        sample=[r for r in rows if r["gate"]==k]
        report["cohorts"][k]={m:metrics(sample,m) for m in MODELS}
    selected_day_net=defaultdict(D)
    for r in rows:
        if r["gate"]=="selected" and "gross" in r:
            selected_day_net[r["t"]//86400]+=r["gross"]["perfect_direction"]-r["cost"]
    if selected_day_net:
        peak=max(selected_day_net,key=selected_day_net.get)
        report["selected_ceiling_best_utc_date"]={
            "date":datetime.fromtimestamp(peak*86400,timezone.utc).date().isoformat(),
            "net_usd":float(selected_day_net[peak]),
            "all_other_dates_total_net_usd":float(sum(selected_day_net.values())-selected_day_net[peak])}
    dates=defaultdict(lambda:defaultdict(list))
    for r in rows:
        if "gross" in r:
            dates[r["t"]//86400][r["gate"]].append(r["gross"]["perfect_direction"]>r["cost"])
    paired={}
    for d,cohorts in sorted(dates.items()):
        if not cohorts["selected"] or not cohorts["rejected"]:
            continue
        date=datetime.fromtimestamp(d*86400,timezone.utc).date().isoformat()
        paired[date]=mean(cohorts["selected"])-mean(cohorts["rejected"])
    report["paired_utc_day_ceiling_win_rate_differences"]=paired
    selected=report["cohorts"]["selected"]["perfect_direction"]["positive"]
    rejected=report["cohorts"]["rejected"]["perfect_direction"]["positive"]
    report["positive_ceiling_retained"]=[selected,selected+rejected]
    return report


def study():
    volumes,blocks=load_prices()
    by_time={}
    for k,(start,end) in BLOCKS.items():
        by_time[k]=[observation(t,blocks[k],volumes) for t in range(start,end,300) if t%3600 in (300,1200,2100)]
    return dict(protocol_sha256=REG,source_sha256=SOURCE,blocks={k:summarize(rows) for k,rows in by_time.items()}),by_time


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    result,_=study()
    path=ROOT/"vol_budget_results.json"
    if args.write:
        path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    assert json.loads(path.read_bytes())==result
    for k,v in result["blocks"].items():
        print(k,v["counts"],v["positive_ceiling_retained"],[(g,s["perfect_direction"],s["last_direction"]) for g,s in v["cohorts"].items()])
