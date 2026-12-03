"""Matched Delta protected-path replay; the noon diagnostic is always scored separately."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import jump_roster_capture as cap
from jump_roster import replay,series
from flow_learning import CACHE,COINS,ROOT,SIGNALS,SPEC,hashfile,read,save

OUT=ROOT/"flow_learning_delta_results.json.gz"
TERMS=ROOT/"jump_roster_delta.json.gz"


def clocks(scored):
    return {name:[(r["t"],r["side"]) for r in scored if r["side"] and
                  (r["admit"] if name=="admitted" else r["t"]%86400==12*3600+35*60)]
            for name in ("admitted","noon_diagnostic")}


def marketfile(m):return ROOT/f"flow_learning_delta_{m}.json.gz"


def capture(name,calls):
    cap.CACHE=CACHE/"delta";cap.CACHE.mkdir(parents=True,exist_ok=True)
    stamps=defaultdict(set)
    for t in sorted({t for rows in calls.values() for t,_ in rows}):
        for s in COINS:
            for resolution,symbol,ss in (("5m",s,range(t-7200,t,300)),("1m",s,range(t-60,t+601,60)),("1m","MARK:"+s,range(t,t+600,60))):
                for u in ss:stamps[symbol,resolution].add(u)
    tasks=[]
    for v in cap.j.VENDORS:
        for (symbol,frequency),times in sorted(stamps.items()):
            step=300 if frequency=="5m" else 60;group=set()
            for u in sorted(times):
                if group and u-min(group)>=1440*step:
                    tasks.append((v,symbol,frequency,group));group=set()
                group.add(u)
            if group:tasks.append((v,symbol,frequency,group))
    print(name,"matched candle requests",len(tasks),flush=True)
    with ThreadPoolExecutor(8) as pool:
        rows=list(pool.map(cap.job,tasks))
    pack=dict(protocol=SPEC,scores=hashfile(SIGNALS),products=hashfile(TERMS),pages=[dict(receipt=r,rows=a) for r,a in rows])
    save(marketfile(name),pack)


def run(fetch):
    scored=read(SIGNALS);assert scored["protocol"]==SPEC
    products=read(TERMS)["products"]
    terms={v:{s:{**p,**{a:dict(symbol=p[a]) for a in ("underlying_asset","quoting_asset","settling_asset")}}
              for s,p in pp.items()} for v,pp in products.items()}
    out=dict(protocol=SPEC,score_sha256=hashfile(SIGNALS),blocks={},orders=0)
    for name in ("september","october"):
        signals=clocks(scored["blocks"][name]["rows"]);target=marketfile(name)
        if fetch and not target.exists():capture(name,signals)
        m=read(target);assert m["scores"]==out["score_sha256"] and m["products"]==hashfile(TERMS)
        block=dict(market_hash=hashfile(target),policies={});out["blocks"][name]=block
        for v in terms:
            grouped={k:defaultdict(list) for k in ("5m","1m")}
            for p in m["pages"]:
                ref=p["receipt"]
                if ref["venue"]==v:grouped[ref["resolution"]][ref["symbol"]].extend(p["rows"])
            for s in COINS:
                grouped["5m"].setdefault(s,[]);grouped["1m"].setdefault(s,[])
                grouped["1m"].setdefault("MARK:"+s,[])
            tape={freq:series(rows) for freq,rows in grouped.items()}
            for label,offers in signals.items():
                result=replay(offers,tape,terms[v])
                block["policies"].setdefault(label,{})[v]=result
                print(name,label,v,result["standalone"]["five_candidate"],flush=True)
    save(OUT,out)


if __name__=="__main__":run("--capture" in sys.argv)
