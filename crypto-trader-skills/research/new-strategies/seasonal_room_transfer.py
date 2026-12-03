"""Calendar transfer using identical gates, trials and costs to the frozen November test."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sys

from round6_inputs import BASE as ARCHIVE,fetch,rows
from seasonal_room import ASSET_FILES,BASE,DAY,SYMBOLS,collect_venue,read,save,score
from seasonal_room_checks import grid

SPEC="c20420d94a74e4d8ee06545710208f83285b96357fb00fbbea77f29f7eeadee0"
MONTHS=("07","08")
DIRECTORY=Path("F:/Trade-research-scratch/seasonal-room/binance")


def files(month):
    return {s:BASE/f"seasonal_room_{month}_{s}.json.gz" for s in ASSET_FILES}


def data_for_coin(job):
    month,s,train=job
    pair=s+"T";name=f"{pair}-1m-2026-{month}.zip"
    src=fetch((DIRECTORY,f"{ARCHIVE}/monthly/klines/{pair}/1m/{name}"))
    if src["status"]!="verified":return s,src,{}
    collected={}
    for row in rows(DIRECTORY/name):
        t=int(row["open_time"])//1000
        if train[0]<=t<train[-1]+600:
            assert int(row["open_time"])==t*1000 and int(row["close_time"])==(t+60)*1000-1 and t not in collected
            collected[t]=(float(row["open"]),float(row["close"]),float(row["quote_volume"]))
    picked={}
    for t in train:
        obs=[collected.get(m) for m in range(t,t+600,60)]
        if all(r and min(r)>0 for r in obs):
            picked[t]=[obs[0][0],obs[-1][1]]
    return s,src,picked


def capture(month,training,test):
    paths=files(month)
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    if not paths["training"].exists():
        bins={t:{} for t in training};sources=[]
        with ThreadPoolExecutor(4) as pool:
            for s,src,bars in pool.map(data_for_coin,[(month,s,training) for s in SYMBOLS]):
                sources.append(src)
                for t,oc in bars.items():bins[t][s]=oc
        save(paths["training"],dict(sources=sources,data=bins))
    mins={u for t in test for u in range(t-60,t+601,60)}
    features={u for t in test for u in range(t-3900,t,300)}
    for key,v,f,stamps in (("features","demo","5m",features),("demo","demo","1m",mins),("production","production","1m",mins)):
        if paths[key].exists():continue
        src=collect_venue(v,f,stamps)
        if key=="demo":
            flat=defaultdict(list)
            for r in src:flat[r["symbol"]].extend(r["rows"])
            value=dict(sources=[{k:v for k,v in r.items() if k!="rows"} for r in src],series=flat)
        else:value=src
        save(paths[key],value)


def paired(left,right):
    a={r[0]:r[2] for r in left if r[1]=="settled"};b={r[0]:r[2] for r in right if r[1]=="settled"}
    keys=sorted(a.keys()&b.keys())
    return dict(matched=len(keys),candidate=sum(a[t] for t in keys) if keys else None,
                control=sum(b[t] for t in keys) if keys else None)


def daily(result):
    for v,venue in result["venues"].items():
        arms=venue["arms"];days={}
        sub=arms["gated_residual"]["by_clock"]
        for day in sorted({int(t)//DAY for t in result["states"]}):
            key=datetime.fromtimestamp(day*DAY,timezone.utc).date().isoformat()
            entry={}
            for name,arm in arms.items():
                records=[r for r in arm["by_clock"] if r[0]//DAY==day]
                known=[r[2] for r in records if r[1]=="settled"]
                entry[name]=dict(offers=len(records),states=Counter(r[1] for r in records),settled=len(known),
                                 wins=sum(a>0 for a in known),net=sum(known) if known else None)
            days[key]=entry
        venue["daily"]=days
        venue["paired_gated_vs_control"]={k:paired(sub,arms[k]["by_clock"]) for k in ("long","reverse_gated")}
        for name,gated in (("long","gated_long"),("residual","gated_residual")):
            offered=arms[name]["by_clock"];admitted={r[0] for r in arms[gated]["by_clock"]}
            skipped=[r for r in offered if r[0] not in admitted]
            measured=[r[2] for r in skipped if r[1]=="settled"]
            unknown=sum(r[1]=="unknown_exit" for r in skipped)
            venue.setdefault("standalone_filter_difference",{})[name]=dict(removed_offers=len(skipped),
                removed_settled=len(measured),removed_unknown=unknown,matched_priced_change_usd=-sum(measured),
                removed_states=Counter(r[1] for r in skipped),full_schedule_identified=unknown==0)
    return result


if __name__=="__main__":
    assert sha256((BASE/"seasonal_room_transfer_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    for m in MONTHS:
        train=grid(f"2026-{m}-01");test=grid(f"2026-{m}-11")
        if "--capture" in sys.argv:capture(m,train,test)
        r=daily(score(files(m),train,test,SPEC))
        save(BASE/f"seasonal_room_{m}_results.json.gz",r)
        print(m,"passing",sum(v["passed"] for v in r["states"].values()),"residual",sum(v["residual"]=="signal" for v in r["states"].values()),flush=True)
        for label,b in r["venues"].items():
            print(label,b["ceilings"],b["arms"]["gated_residual"]["standalone"],b["paired_gated_vs_control"],flush=True)
