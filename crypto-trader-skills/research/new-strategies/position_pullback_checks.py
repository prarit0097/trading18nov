"""Check pullbacks as signed portfolio values at three lagged dates; audit both venue models."""
from collections import Counter
import csv
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from datetime import datetime,timezone
from fractions import Fraction as F
import gzip
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from basket_replay import SYMBOLS,PRODUCTS,plan,reserve
from btc_print_check_replay import match
from positioning_public import inputs,REG,REG_HASH

ROOT=Path(__file__).resolve().parent
UNITS=dict(zip(SYMBOLS,map(F,(".003",".03","3","3"))))
SOURCES=Path("F:/codex-temp/round6-public")


def read(name):
    raw=(ROOT/name).read_bytes()
    return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)


def raw_early(record,label,offers):
    targets={t-off for t,_ in offers for off in (2400,1200,600)};found={}
    month="2026-07" if label=="july" else "2026-08"
    for s in SYMBOLS:
        name=f"{s}T-5m-{month}.zip";file=SOURCES/name
        r=next(v for v in record if v["url"].endswith("/"+name));assert r["status"]=="verified"
        assert sha256(file.read_bytes()).hexdigest()==r["sha256"]==(SOURCES/(name+".CHECKSUM")).read_text().split()[0]
        with ZipFile(file) as archive:
            assert archive.namelist()==[name[:-4]+".csv"]
            with archive.open(archive.namelist()[0]) as stream:
                for line in csv.DictReader(TextIOWrapper(stream,"utf8")):
                    t=int(line["open_time"])//1000
                    if t in targets:
                        assert int(line["close_time"])==(t+300)*1000-1 and (t,s) not in found
                        found[t,s]=F(line["close"])
    return found


def check_signal(row,actual):
    if row["closes"] is None:
        assert actual["state"]=="unknown";return
    signed=[];total=[]
    for j in (0,1,2):
        individual={s:F(str(row["closes"][s][j]))*UNITS[s] for s in SYMBOLS}
        signed.append(sum(row["sides"][s]*prod for s,prod in individual.items()))
        total.append(sum(individual.values()))
    rise=signed[1]-signed[0];dip=signed[2]-signed[1];cost=F(89,100000)*(total[1]+total[2])
    assert F(actual["first_usd"])==rise and F(actual["last_usd"])==dip and F(actual["last_cost"])==cost
    assert actual["state"]==("selected" if signed[1]>signed[0] and signed[2]+cost<signed[1] else "rejected")


def legacy(t,sides,books,meta):
    prev={s:[books[s].get(u) for u in range(t-7200,t,300)] for s in SYMBOLS};cash=D("136.80")
    if any(None in v or v[-1]["volume"]<=0 for v in prev.values()):return {"status":"unavailable_production_history"}
    orders=plan(prev,sides,t,meta,cash,D(0))
    if not orders:return {"status":"planning_veto"}
    if any(t not in books[s] or books[s][t]["volume"]<=0 for s in SYMBOLS):return {"status":"entry_unobservable"}
    px={s:D(str(books[s][t]["open"])) for s in SYMBOLS}
    if reserve(orders[0],px,sides,meta,cash,D(0)) is None:return {"status":"opening_budget_veto"}
    vals=Counter()
    for s,side in sides.items():
        start=px[s];tick=D(meta[s]["tick_size"]);unit=3*D(meta[s]["contract_value"])
        def level(price,up):return (price/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
        stop=level(start*(1-side*D(".01")),side<0);target=level(start*(1+side*D(".02")),side>0)
        closing=None
        for u in (t,t+300):
            if u not in books[s]:return {"status":"exit_unobservable"}
            row=books[s][u]
            if row["volume"]<=0:continue
            o,h,l=(D(str(row[k])) for k in ("open","high","low"))
            if side*(o-stop)<=0:closing=o
            elif side*(o-target)>=0:closing=target
            elif (l<=stop if side>0 else h>=stop):closing=stop
            elif (h>=target if side>0 else l<=target):closing=target
            if closing is not None:break
        if closing is None:
            final=books[s].get(t+600)
            if final is None or final["volume"]<=0:return {"status":"exit_unobservable"}
            closing=D(str(final["open"]))
        turnover=(start+closing)*unit;vals["gross"]+=(closing-start)*side*unit
        vals["fee"]+=turnover*D(".00059");vals["drag"]+=turnover*D(".00030")
    vals["net"]=vals["gross"]-vals["fee"]-vals["drag"]
    vals["stress"]=vals["gross"]-D("1.5")*(vals["fee"]+vals["drag"])
    return dict(status="settled",**{k:float(v) for k,v in vals.items()})


def main(raw=True):
    specs=json.loads(PRODUCTS.read_bytes())["products"];reg=json.loads(REG.read_bytes())
    assert sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==REG_HASH
    prod_meta,prod=inputs(reg);testnet=read("round6-delta.json.gz")
    feature=read("position_pullback_features.json.gz");result=read("position_pullback_results.json.gz")
    late=read("r6_session_transport_results.json.gz");positions=read("r6_clock_history_inputs.json.gz")
    assert feature["recent_pack"]==sha256((ROOT/"r6_clock_history_inputs.json.gz").read_bytes()).hexdigest()
    assert result["features_sha256"]==sha256((ROOT/"position_pullback_features.json.gz").read_bytes()).hexdigest()
    assert result["november_transport_sha256"]==sha256((ROOT/"r6_session_transport_results.json.gz").read_bytes()).hexdigest()
    for key,events in feature["blocks"].items():
        b=result["blocks"][key];assert len(b["rows"])==len(events)
        registry=late["signals"] if key=="november" else reg["blocks"][key]["events"]
        ticks=[(e["t"],e["sides"]) for e in registry]
        assert ticks==[(e["t"],e["sides"]) for e in events]==[(e["t"],e["sides"]) for e in b["rows"]]
        original=None
        if key=="november":original={(r["time"],s):F(str(r["close"])) for d in positions["dates"].values() for s,rs in d["binance"].items() for r in rs}
        elif raw:original=raw_early(feature["early_manifest"],key,ticks)
        for row,obs in zip(events,b["rows"]):
            if original is not None:
                t=row["t"]
                missing=any((t-offset,s) not in original for s in SYMBOLS for offset in (2400,1200,600))
                if missing:assert row["closes"] is None
                else:
                    for s in SYMBOLS:assert [original[t-v,s] for v in (2400,1200,600)]==list(map(lambda x:F(str(x)),row["closes"][s]))
            check_signal(row,obs)
        assert Counter(row["state"] for row in b["rows"])==b["counts"]
        for venue,v in b["venues"].items():
            per={}
            if key!="november":
                books=prod[key] if venue=="production" else {s:{r["time"]:r for r in testnet[key][s]} for s in SYMBOLS}
                meta=specs if venue=="demo" else {s:dict(specs[s],tick_size=prod_meta[s]["tick_size"]) for s in SYMBOLS}
            for model in ("candidate","long","reverse"):
                confirmed=[]
                for i,((t,side),observed) in enumerate(zip(ticks,v["observations"][model],strict=True)):
                    if key=="november":
                        archived=late["venues"][venue]["policies"][model]["standalone"][i]
                        values=dict(status=archived["status"])
                        if values["status"]=="settled":values.update({k:archived["model"][k] for k in ("gross","fee","drag","net","stress")})
                    else:
                        ds={s:1 if model=="long" else (-x if model=="reverse" else x) for s,x in side.items()};values=legacy(t,ds,books,meta)
                    assert values["status"]==observed["status"]
                    for field,val in values.items():
                        if field!="status":match(observed[field],val)
                    confirmed.append(values)
                per[model]=confirmed
            for status,group in v["cohorts"].items():
                ix=[i for i,r in enumerate(b["rows"]) if r["state"]==status]
                assert sorted({datetime.fromtimestamp(ticks[i][0],timezone.utc).date().isoformat() for i in ix})==group["dates"]
                assert sum(s>0 for i in ix for s in ticks[i][1].values())==group["long_legs"]
                assert sum(s<0 for i in ix for s in ticks[i][1].values())==group["short_legs"]
                for model,known in per.items():
                    q=group["models"][model];settled=[known[i] for i in ix if known[i]["status"]=="settled"]
                    assert Counter(known[i]["status"] for i in ix)==q["statuses"] and len(settled)==q["priced"] and q["wins"]==sum(j["net"]>0 for j in settled)
                    for field in ("gross","fee","drag","net","stress"):match(q[field],sum(j[field] for j in settled) if settled else None)
                for model in ("long","reverse"):
                    pair=group["paired"][model];matches=[i for i in ix if all(per[m][i]["status"]=="settled" for m in ("candidate",model))]
                    assert pair["n"]==len(matches)
                    for field,m in (("candidate","candidate"),("reference",model)):
                        match(pair[field],sum(per[m][i]["net"] for i in matches) if matches else None)
        print(key,b["counts"],{v:b["venues"][v]["cohorts"]["selected"]["models"]["candidate"]["net"] for v in b["venues"]})


if __name__=="__main__":main("--portable" not in sys.argv)
