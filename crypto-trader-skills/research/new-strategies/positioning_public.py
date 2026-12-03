"""Replay sealed divergence proposals on contemporaneous public production five-minute paths."""
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen

import basket_replay as engine
from positioning_public_register import ROOT,REG,digest
from replay import day,summarize,valid

REG_HASH="e9fd475996c9b955d468f5dff551dc82e45a505df671ff966149519430881a1f"
CACHE=Path("F:/Trade-research-scratch/positioning_public")
PACK=ROOT/"positioning_public_evidence.json.gz"
REPORT=ROOT/"positioning_public_results.json"
BASE="https://api.india.delta.exchange/v2"
MODELS=("candidate","reversed","all_long")


def get(job):
    name,url=job
    file=CACHE/(name+".json")
    if not file.exists():
        for i in range(4):
            try:
                with urlopen(Request(url,headers={"User-Agent":"PublicResearch/1.0"}),timeout=40) as r:raw=r.read()
                data=json.loads(raw)
                if data.get("success") is not True: raise ValueError(f"Public endpoint returned error for {name}")
                file.write_bytes(raw)
                break
            except OSError:
                if i==3: raise
                time.sleep(2**i)
    raw=file.read_bytes()
    return name,dict(url=url,raw=raw.decode(),sha256=sha256(raw).hexdigest())


def requests(reg):
    jobs={f"product_{s}":BASE+"/products/"+s for s in engine.SYMBOLS}
    for label,series in reg["blocks"].items():
        for a in range(series["first"]-7200,series["end"],5*86400):
            b=min(a+5*86400,series["end"])
            for s in engine.SYMBOLS:
                query=urlencode(dict(resolution="5m",symbol=s,start=a,end=b-1))
                jobs[f"{label}_{s}_{a}_{b}"]=BASE+"/history/candles?"+query
    return jobs


def inputs(reg):
    expected=requests(reg)
    if not PACK.exists():
        CACHE.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(max_workers=3) as pool: raw=dict(pool.map(get,expected.items()))
        with PACK.open("xb") as f:
            f.write(gzip.compress(json.dumps(raw,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    data=json.loads(gzip.decompress(PACK.read_bytes()))
    specs={};index={k:{s:{} for s in engine.SYMBOLS} for k in reg["blocks"]}
    assert set(data)==set(expected)
    for name,p in data.items():
        assert p["url"]==expected[name] and sha256(p["raw"].encode()).hexdigest()==p["sha256"]
        reply=json.loads(p["raw"]);assert reply.get("success") is True
        values=reply["result"]
        if name.startswith("product_"):
            s=name.split("_")[1];assert values["symbol"]==s
            specs[s]={k:values[k] for k in ("symbol","contract_value","tick_size")}
            continue
        label,s,a,b=name.split("_");a,b=int(a),int(b)
        for c in values:
            t=c["time"]
            assert t%300==0 and a<=t<b and t not in index[label][s]
            row=dict(time=t,**{k:float(c[k]) for k in ("open","high","low","close","volume")})
            assert valid(row)
            index[label][s][t]=row
    return specs,index


def simulate(series,tapes,products,mode):
    cash=engine.CASH;available=series["first"];daily=defaultdict(D);out=[];baskets=[]
    for event in series["events"]:
        t=event["t"]
        sides={s:(1 if mode=="all_long" else v if mode=="candidate" else -v) for s,v in event["sides"].items()}
        row=dict(t=t,sides=sides)
        out.append(row)
        if available>t:
            row["status"]="busy_or_suspended";continue
        history={s:[tapes[s].get(u) for u in range(t-7200,t,300)] for s in engine.SYMBOLS}
        if any(None in h or h[-1]["volume"]<=0 for h in history.values()):
            row["status"]="unavailable_production_history";continue
        loss=max(D(0),-daily[day(t+19800)])
        planned=engine.plan(history,sides,t,products,cash,loss)
        if not planned:
            row["status"]="planning_veto";continue
        orders,pre=planned
        status,result=engine.close_basket(tapes,t,orders,sides,products,cash,loss)
        row.update(status=status,outcome=result)
        if status=="exit_unobservable":available=series["end"]
        if status!="settled":continue
        result.update(pretrade_reserve=pre,cash_before=float(cash),daily_loss_before=float(loss))
        for leg in result["legs"]:
            net=D(str(leg["gross"]))-D(str(leg["fee"]))-D(str(leg["drag"]))
            cash+=net;daily[day(leg["exit"]+19800)]+=net
        available=result["exit"];result["cash_after"]=float(cash)
        baskets.append(result)
    metrics=summarize(baskets,series["first"],series["end"],attempts=18)
    assert abs(metrics["net_usd"]-float(cash-engine.CASH))<1e-8
    statuses=Counter(e["status"] for e in out)
    metrics["fully_observed_admitted_exits"]=not statuses["exit_unobservable"]
    passes=(metrics["trades"]>=30 and metrics["trading_days"]>=10 and metrics["net_usd"]>0 and
            metrics["stress_net_usd"]>0 and (metrics["lower_day_bootstrap_mean_usd"] or 0)>0 and not
            (statuses["entry_unobservable"] or statuses["exit_unobservable"]))
    return dict(metrics=metrics,statuses=dict(statuses),events=out,passes=passes)


def paired(series,models):
    pairs={};rows=[]
    for j,original in enumerate(series["events"]):
        values={}
        for model in MODELS:
            evt=models[model]["events"][j];assert evt["t"]==original["t"]
            if evt["status"]=="settled":
                v=evt["outcome"];values[model]=v["gross"]-v["fee"]-v["drag"]
        if original["original_settled_net"] is not None:values["testnet_original"]=original["original_settled_net"]
        rows.append(values)
    for comparison in ("testnet_original","reversed","all_long"):
        shared=[r for r in rows if comparison in r and "candidate" in r]
        pairs[comparison]=dict(overlapping_closes=len(shared),
            candidate_net=sum(r["candidate"] for r in shared) if shared else None,
            reference_net=sum(r[comparison] for r in shared) if shared else None)
    return pairs


if __name__=="__main__":
    reg=json.loads(REG.read_bytes());assert digest(REG)==REG_HASH
    for f,expected in reg["files"].items():assert digest(ROOT/f)==expected
    products=json.loads(engine.PRODUCTS.read_bytes())["products"]
    specs,series=inputs(reg)
    compatibility={s:{k:D(str(specs[s][k]))==D(str(products[s][k])) for k in ("contract_value","tick_size")} for s in engine.SYMBOLS}
    assert digest(ROOT/"positioning_public_tick_note.md")=="9e1bf54d0ba1687aee2b2b4872c5599eef28c1195b0cda485b1dfc36a662d06c"
    assert all(v["contract_value"] for v in compatibility.values())
    assert {s for s,v in compatibility.items() if not v["tick_size"]}=={"BTCUSD"}
    public_specs={s:dict(products[s],tick_size=specs[s]["tick_size"]) for s in engine.SYMBOLS}
    out=dict(registration_sha256=REG_HASH,evidence_sha256=sha256(PACK.read_bytes()).hexdigest(),
             public_product_spec_matches=compatibility,blocks={},orders=0,account_pnl=None)
    for label,block in reg["blocks"].items():
        models={m:simulate(block,series[label],products,m) for m in MODELS}
        sensitivity={m:simulate(block,series[label],public_specs,m) for m in MODELS}
        tick=D(str(public_specs["BTCUSD"]["tick_size"]))
        off_grid=sum(D(str(bar[k]))%tick!=0 for bar in series[label]["BTCUSD"].values() for k in ("open","high","low","close"))
        out["blocks"][label]=dict(models=models,paired=paired(block,models),
                    production_tick_models=sensitivity,production_tick_paired=paired(block,sensitivity),
                    historical_btc_ohlc_values_off_current_production_grid=off_grid,
                    coverage={s:len(v) for s,v in series[label].items()},expected_candles_per_symbol=(block["end"]-block["first"]+7200)//300)
        print(label,{k:(v["statuses"],v["metrics"]["net_usd"],v["metrics"]["stress_net_usd"]) for k,v in models.items()})
    if "--publish" in sys.argv:REPORT.write_text(json.dumps(out,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    else:assert json.loads(REPORT.read_bytes())==out
