"""Reproduce the R6 early-year registration. Raw observations stay on the supplied cache drive."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch

import collect
import round6_inputs as inputs
import round6_replay as replay
from round6_rules import SYMBOLS, propose

ROOT=Path(__file__).resolve().parent
BLOCKS=tuple((name,f"2026-{n:02d}-01",f"2026-{n:02d}-16") for n,name in enumerate(("january","february","march"),1))
RULE="large_trader_divergence"
REGISTRATION="2044bc9ad7c2f7929cb5fd36f31a72e5c6161407bd78500c6c337a3e9cc3bf00"


def hash_file(p):
    return sha256(p.read_bytes()).hexdigest()


def public_urls():
    urls=set()
    for _,start,end in BLOCKS:
        a,b=collect.utc(start),collect.utc(end)
        for s in SYMBOLS:
            sym=s+"T"
            for t in range(a-86400,b,86400):
                ds=datetime.fromtimestamp(t,timezone.utc).date().isoformat()
                urls.add(f"{inputs.BASE}/monthly/klines/{sym}/5m/{sym}-5m-{ds[:7]}.zip")
                urls.add(f"{inputs.BASE}/daily/metrics/{sym}/{sym}-metrics-{ds}.zip")
    return sorted(urls)


def snapshot(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        records=list(pool.map(inputs.fetch,((folder,url) for url in public_urls())))
    requests=[]
    def page(job):
        symbol,start,end,res=job
        q=urlencode(dict(symbol=symbol,resolution=res,start=start,end=end-1))
        url=collect.BASE+"?"+q
        f=folder/f"delta-{symbol}-{start}-{end}-{res}.json"
        if not f.exists():
            payload=inputs.get(url)
            with f.open("xb") as dst:
                dst.write(payload)
        raw=f.read_bytes()
        obj=json.loads(raw)
        if obj.get("success") is not True or not isinstance(obj.get("result"),list):
            raise ValueError("Invalid Delta result")
        rows=[r for r in obj["result"] if start<=r["time"]<end]
        requests.append(dict(url=url,sha256=sha256(raw).hexdigest(),rows=len(rows)))
        return symbol,rows
    p=folder/"round6-delta.json.gz"
    with patch.object(collect,"page",page):
        collect.collect(p,BLOCKS,SYMBOLS)
    manifest=dict(blocks=BLOCKS,symbols=SYMBOLS,binance=records,
                  delta_sha256=hash_file(p),delta_pages=sorted(requests,key=lambda x:x["url"]))
    (folder/"round6-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    return manifest


def affordability(raw,features,products,start,end):
    maps={s:{r["time"]:r for r in rows} for s,rows in raw.items()}
    floors=[]
    opening_rechecks=[]
    for t in range(start,end-600,300):
        if t%3600==0 or t//3600!=(t+600)//3600:
            continue
        hist={s:[maps[s].get(u) for u in range(t-7200,t,300)] for s in SYMBOLS}
        ind={s:[features[s].get(u) for u in range(t-2400,t-300,300)] for s in SYMBOLS}
        if any(None in seq for seq in (*hist.values(),*ind.values())) or any(rr[-1]["volume"]<=0 for rr in hist.values()):
            continue
        prices={s:hist[s][-1]["close"] for s in SYMBOLS}
        sides=propose(ind,prices)[RULE]
        if not sides:
            continue
        floors.append(sum(Decimal(str(prices[s]))*3*Decimal(products[s]["contract_value"])/5 for s in SYMBOLS))
        plan=replay.lifecycle.plan(hist,sides,t,products,replay.lifecycle.CASH,Decimal(0))
        if plan and all(t in maps[s] and maps[s][t]["volume"]>0 for s in SYMBOLS):
            orders,pre=plan
            opening={s:Decimal(str(maps[s][t]["open"])) for s in SYMBOLS}
            # Measurement only. A large cash value removes just the margin threshold
            # when measuring required dollars; the scored run retains its original cap.
            measured=replay.lifecycle.reserve(orders,opening,sides,products,Decimal("999999"),Decimal(0))
            opening_rechecks.append(dict(time_utc=datetime.fromtimestamp(t,timezone.utc).isoformat(),
              last_close_reserve=pre,opening_required=measured,
              leverage={order["symbol"]:order["leverage"] for order in orders}))
    cap=replay.lifecycle.CASH*Decimal(".8")
    return dict(signals=len(floors),floor_exceeds_initial_cash_limit=sum(f>cap for f in floors),
                min_usd=float(min(floors)) if floors else None,max_usd=float(max(floors)) if floors else None,
                opening_rechecks_at_initial_cash=opening_rechecks)


def run(folder,outdir):
    registration=ROOT/"round6-early-registration.md"
    if hash_file(registration)!=REGISTRATION:raise ValueError("Registration changed")
    old=json.loads((ROOT/"round6-results.json").read_bytes())["code_sha256"]
    if any(hash_file(ROOT/k)!=v for k,v in old.items()):raise ValueError("Original model changed")
    contracts=replay.lifecycle.PRODUCTS
    products=json.loads(contracts.read_bytes())["products"]
    units=dict(BTCUSD=".001",ETHUSD=".01",SOLUSD="1",XRPUSD="1")
    for s in SYMBOLS:
        p=products[s]
        if not (p["symbol"]==s and p["underlying_asset"]["symbol"]==s[:-3] and p["contract_unit_currency"]==s[:-3]
                and p["settling_asset"]["symbol"]==p["quoting_asset"]["symbol"]=="USD" and not p["is_quanto"]
                and Decimal(p["contract_value"])==Decimal(units[s])):
            raise ValueError("Unexpected product dimensions")
    manifest=snapshot(folder)
    raw,features,_=inputs.inputs(folder)
    result=dict(registration_sha256=REGISTRATION,original_sources_sha256=old,
                products_sha256=hash_file(contracts),rule=RULE,blocks={})
    for label,left,right in BLOCKS:
        a,b=collect.utc(left),collect.utc(right)
        scored=replay.evaluate(raw[label],features,a,b,products)
        r=scored["rules"][RULE]
        m=r["basket_summary"].copy()
        if not m["trades"]:
            for key in m:
                if key not in ("trades","trading_days","wins"):
                    m[key]=None
        proof=affordability(raw[label],features,products,a,b)
        if proof["signals"]!=r["counters"].get("signals",0):raise ValueError("Proposal count mismatch")
        unresolved=Counter(u["kind"] for u in r["unresolved"])
        sample_counts={s:dict(observed=sum(a<=x["time"]<b for x in raw[label][s]),
                              positive_volume=sum(a<=x["time"]<b and x["volume"]>0 for x in raw[label][s]),
                              expected=(b-a)//300) for s in SYMBOLS}
        # Cross-check settled totals via underlying signed legs, including costs.
        model=r["baskets"]
        leg_net=sum(l["side"]*(l["exit_price"]-l["entry_price"])*l["quantity"]-l["fee"]-l["drag"]
                    for basket in model for l in basket["legs"])
        if abs(leg_net-(m["net_usd"] or 0))>1e-7:raise ValueError("Independent leg arithmetic mismatch")
        result["blocks"][label]=dict(start=left,end_exclusive=right,coverage=scored["coverage"],
          delta_trade_bars=sample_counts,counters=r["counters"],unresolved=dict(unresolved),basket_summary=m,
          passes=r["passes"],affordability=proof)
    outdir.mkdir(parents=True,exist_ok=True)
    for name,doc in (("manifest",manifest),("results",result)):
        (outdir/f"round6-early-{name}.json").write_text(json.dumps(doc,allow_nan=False,indent=2)+"\n",encoding="utf8")
    for label,v in result["blocks"].items():
        print(label,v["coverage"],v["counters"],v["basket_summary"]["net_usd"],v["affordability"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    p.add_argument("output",type=Path)
    opts=p.parse_args()
    run(opts.cache,opts.output)
