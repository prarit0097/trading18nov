"""Compose two frozen historical rules without changing either account model."""
from collections import Counter
from hashlib import sha256
from decimal import Decimal as D
import gzip
import json

import positioning_public as public
from vol_budget import load_prices,observation,ROOT,SYMS

SPEC="67e7bf33ad264418b6a8cebd53bc4205ed5c3d3f8cd74d1ab3b4f204fe39705c"
RESULT=ROOT/"positioning_vol_results.json.gz"


def source():
    assert public.digest(ROOT/"positioning_vol_protocol.md")==SPEC
    assert public.digest(public.REG)==public.REG_HASH
    reg=json.loads(public.REG.read_bytes()); products=json.loads(public.engine.PRODUCTS.read_bytes())["products"]
    assert all(public.digest(ROOT/name)==h for name,h in reg["files"].items())
    native=(ROOT/"round6-delta.json.gz").read_bytes()
    assert sha256(native).hexdigest()==reg["original_delta"]
    native_raw=json.loads(gzip.decompress(native))
    _,prod=public.inputs(reg);units,prices=load_prices()
    native={l:{s:{b["time"]:b for b in rows} for s,rows in native_raw[l].items()} for l in reg["blocks"]}
    return reg,products,units,prices,dict(demo=native,production=prod)


def gate(t,tape,units):
    # The original measurement helper does auxiliary future direction analysis only
    # when endpoint data exists. Supply exclusively the lagged source universe.
    rows={s:{u:tape[s][u] for u in range(t-3900,t,300) if u in tape[s]} for s in SYMS}
    info=observation(t,rows,units)
    assert "gross" not in info
    return dict(t=t,state=info["gate"],trailing_six_net=str(info["trailing_six_net"]) if "trailing_six_net" in info else None)


def net(r):
    p=r["outcome"];return p["gross"]-p["fee"]-p["drag"]


def matching(model,other):
    a={r["t"]:net(r) for r in model["events"] if r["status"]=="settled"}
    b={r["t"]:net(r) for r in other["events"] if r["status"]=="settled"}
    paired=sorted(a.keys()&b.keys());only_a=sorted(a.keys()-b.keys());only_b=sorted(b.keys()-a.keys())
    return dict(overlap=len(paired),filtered_net=sum(a[t] for t in paired) if paired else None,
                reference_net=sum(b[t] for t in paired) if paired else None,
                filtered_only=len(only_a),filtered_only_net=sum(a[t] for t in only_a) if only_a else None,
                reference_only=len(only_b),reference_only_net=sum(b[t] for t in only_b) if only_b else None)


def run():
    reg,products,units,prices,venues=source()
    original=json.loads((ROOT/"round6-results.json").read_bytes())["blocks"]
    baseline=json.loads(public.REPORT.read_bytes())["blocks"]
    out=dict(protocol=SPEC,registration=public.REG_HASH,original_testnet=reg["original_delta"],
             production_input=sha256(public.PACK.read_bytes()).hexdigest(),orders=0,account_fills=None,blocks={})
    for label,block in reg["blocks"].items():
        classified=[gate(e["t"],prices[label],units) for e in block["events"]]
        kept=[e for e,r in zip(block["events"],classified) if r["state"]=="selected"]
        selected=dict(block,events=kept)
        result=dict(states=Counter(r["state"] for r in classified),all_gates=classified,
                    outside_vol_grid=sum(r["t"]%3600 not in (300,1200,2100) for r in classified))
        for venue,tapes in venues.items():
            models={}
            for k,times,sign in (("original",block,"candidate"),("filtered",selected,"candidate"),
                                 ("all_long",selected,"all_long"),("reversed",selected,"reversed")):
                model=public.simulate(times,tapes[label],products,sign)
                m=model["metrics"];known=m["fully_observed_admitted_exits"]
                model["terminal_net"]=m["net_usd"] if known else None
                model["terminal_dd"]=m["closed_drawdown_usd"] if known else None
                model["observed_net"]=m["net_usd"] if m["trades"] else None
                models[k]=model
            ref=models["original"]
            if venue=="production":
                assert ref["events"]==baseline[label]["models"]["candidate"]["events"]
                assert ref["metrics"]==baseline[label]["models"]["candidate"]["metrics"]
            else:
                old=original[label]["rules"]["large_trader_divergence"]
                assert all(ref["metrics"][k]==v for k,v in old["basket_summary"].items())
                assert old["baskets"]==[r["outcome"] for r in ref["events"] if r["status"]=="settled"]
            pairs={k:matching(models["filtered"],models[k]) for k in ("original","all_long","reversed")}
            result[venue]=dict(models=models,paired=pairs)
        out["blocks"][label]=result
    return out


if __name__=="__main__":
    results=run()
    blob=gzip.compress(json.dumps(results,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if RESULT.exists():assert RESULT.read_bytes()==blob
    else:RESULT.write_bytes(blob)
    for label,b in results["blocks"].items():
        print(label,b["states"],b["outside_vol_grid"])
        for name in ("production","demo"):
            print(name,[(k,v["metrics"]["wins"],v["metrics"]["trades"],round(v["metrics"]["net_usd"],5),round(v["metrics"]["stress_net_usd"],5),v["metrics"]["trading_days"],v["statuses"]) for k,v in b[name]["models"].items()])
    print(sha256(blob).hexdigest())

