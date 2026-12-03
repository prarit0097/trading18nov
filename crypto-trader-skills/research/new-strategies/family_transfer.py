"""Cross-sectional transfer of a workbook volatility-band family."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import median
import argparse
import gzip
import json
from concurrent.futures import ThreadPoolExecutor

from basket_replay import CASH, DRAG, FEE, PRODUCTS, SYMBOLS, plan, reserve
from collect import utc
from crosslead_v2 import endpoints, load, outcomes
from crosslead_v2_capture import BLOCKS, ROOT, fetch, listed

PROTOCOL="6d80860fdab5854134d6ed5921069241f5d781735504e304f2276789ee11af0e"
RAW=Path("F:/Trade-research-scratch/family_transfer")
HISTORY=("nov11_20","nov22_dec01")
EXTRA={"nov11_20":(utc("2026-11-11")-28800,utc("2026-11-11")-3600),
       "nov22_dec01":(utc("2026-11-22")-28800,utc("2026-11-22")-3600),
       "books":(utc("2026-12-02")+12*3600,utc("2026-12-03"))}


def check_freeze():
    if sha256((ROOT/"family_transfer_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()!=PROTOCOL:
        raise ValueError("Registered specification changed")


def candle_maps(rows):
    return {s:{r[0]:dict(zip(("time","open","high","low","close","volume"),r)) for r in v} for s,v in rows.items()}


def extra_sources():
    check_freeze()
    RAW.mkdir(parents=True,exist_ok=True)
    manifest={}
    for name,(a,b) in EXTRA.items():
        p=RAW/(name+".json.gz")
        if not p.exists():
            jobs=[(prefix+s,a,b) for prefix in ("","MARK:") for s in SYMBOLS]
            with ThreadPoolExecutor(max_workers=4) as pool: raw=dict(pool.map(fetch,jobs))
            buf=json.dumps(raw,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            p.write_bytes(gzip.compress(buf,mtime=0))
        packed=p.read_bytes(); raw=json.loads(gzip.decompress(packed))
        manifest[name]=dict(file=p.name,start=a,end=b,sha256=sha256(packed).hexdigest(),rows={k:len(v) for k,v in raw.items()})
    (ROOT/"family_transfer_sources.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8")


def merged(name):
    common=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    ext=json.loads((ROOT/"family_transfer_sources.json").read_bytes())[name]
    base=load("dec03_prereg" if name=="books" else name,common)
    raw=(RAW/ext["file"]).read_bytes()
    if sha256(raw).hexdigest()!=ext["sha256"]:raise ValueError("Supplemental inputs changed")
    for s,values in candle_maps(json.loads(gzip.decompress(raw))).items():
        for t,r in values.items():
            if t in base[s] and base[s][t] != r:raise ValueError("Archive revision at overlap")
            base[s][t]=r
    return base


def halves(tapes):
    out={}
    for s in SYMBOLS:
        rows=tapes["MARK:"+s];blocks={}
        for t in sorted(k for k in rows if k%1800==0):
            interval=[rows.get(u) for u in range(t,t+1800,60)]
            if all(interval):
                blocks[t]=(max(r["high"] for r in interval),min(r["low"] for r in interval),interval[-1]["close"])
        out[s]=blocks
    return out


def decision(tapes,blocks,products,t):
    last_end=((t-60)//1800)*1800
    score={};atr={};last_px={}
    for s in SYMBOLS:
        previous=[blocks[s].get(u) for u in range(last_end-13*1800,last_end,1800)]
        minute=tapes["MARK:"+s].get(t-120)
        if not all(previous) or minute is None:return "missing_mark_history",None,None
        last_px[s]=minute["close"]
        ranges=[max(h-l,abs(h-p[2]),abs(l-p[2])) for p,(h,l,_) in zip(previous,previous[1:])]
        atr[s]=sum(ranges)/12
        if atr[s]<=0: return "zero_range",None,None
        score[s]=(last_px[s]-sum(x[2] for x in previous[1:])/12)/atr[s]
    center=median(score.values()); ranked=sorted(SYMBOLS,key=score.__getitem__)
    quantities={s:3*float(products[s]["contract_value"]) for s in SYMBOLS}
    gross=sum(abs(score[s]-center)*atr[s]*quantities[s]/3 for s in SYMBOLS)
    cost=sum(.00178*quantities[s]*last_px[s] for s in SYMBOLS)
    features=dict(z=score,atr=atr,median=center,gross_projection=gross,cost_threshold=cost,
                  last_used_minute=t-120,last_halfhour_end=last_end)
    if score[ranked[1]]==score[ranked[2]]:return "tie",None,features
    if max(abs(v-center) for v in score.values())<=2.03904:return "inside_band",None,features
    if gross<=cost:return "below_cost",None,features
    return "signal",{s:(1 if s in ranked[:2] else -1) for s in SYMBOLS},features


def grid(a,b):
    for t in range(((a+299)//300)*300,b-600,300):
        if t%3600 and t//3600==(t+600)//3600:yield t


def history_block(name):
    tapes=merged(name);blocks=halves(tapes);products=json.loads(PRODUCTS.read_bytes())["products"]
    a,b=BLOCKS[name]; counts=Counter(); days=defaultdict(D); cash=CASH; free=0;suspended=False
    rows=[]
    for t in grid(a,b):
        counts["scheduled"]+=1
        why,ds,features=decision(tapes,blocks,products,t)
        counts[why]+=1
        if not ds:continue
        sides=dict(candidate=ds,mirror={s:-v for s,v in ds.items()},long=dict.fromkeys(SYMBOLS,1))
        row=dict(t=t,sides=ds,features=features,marks={k:endpoints(tapes,products,t,d) for k,d in sides.items()})
        rows.append(row); day=listed(t+19800)
        history={s:[tapes[s].get(t-60)] for s in SYMBOLS}
        if suspended:status="suspended"
        elif t<free:status="overlapping"
        elif any(not h[0] or h[0]["volume"]<=0 for h in history.values()):status="prior_inactive"
        else:
            proposal=plan(history,ds,t,products,cash,days[day])
            if not proposal:status="planning_veto"
            elif any(not tapes[s].get(t) or tapes[s][t]["volume"]<=0 for s in SYMBOLS):status="unobserved_entry"
            else:
                prices={s:D(str(tapes[s][t]["open"])) for s in SYMBOLS}
                budget=reserve(proposal[0],prices,ds,products,cash,days[day])
                if budget is None:status="entry_margin_veto"
                else:
                    row["reserve"]=budget
                    row["models"]={k:outcomes(tapes,products,t,side,True) for k,side in sides.items()}
                    trade=row["models"]["candidate"]
                    if trade["net"] is None:status="unresolved_exit";suspended=True
                    else:
                        status="settled";cash+=D(str(trade["net"]))
                        free=max(v["exit_evidence_clock"] for v in trade["legs"].values())
                        for v in trade["legs"].values():
                            days[listed(v["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(v["net"])))
        row["status"]=status;counts[status]+=1
    actual=[r for r in rows if r["status"]=="settled"]
    paired={}
    for alternative in ("long","mirror"):
        common=[r for r in actual if r["models"][alternative]["net"] is not None]
        paired[alternative]=dict(n=len(common),candidate_net=sum(r["models"]["candidate"]["net"] for r in common) if common else None,
                                 control_net=sum(r["models"][alternative]["net"] for r in common) if common else None)
    mark={k:[r["marks"][k] for r in rows if r["marks"][k] is not None] for k in ("candidate","long","mirror")}
    totals={k:sum(r["models"]["candidate"][k] for r in actual) if actual else None for k in ("gross","fee","drag","net","stress")}
    totals.update(wins=sum(r["models"]["candidate"]["net"]>0 for r in actual),days=len({listed(r["t"]) for r in actual}))
    return dict(counts=counts,eligible_endpoint_summary={k:dict(n=len(v),wins=sum(x>0 for x in v),net=sum(v) if v else None)
                for k,v in mark.items()},known_primary=totals,paired=paired,events=rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("mode",choices=("capture","replay"));args=parser.parse_args()
    check_freeze()
    if args.mode=="capture":extra_sources()
    else:
        result={n:history_block(n) for n in HISTORY}
        (ROOT/"family_transfer_history.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
        for name,r in result.items():print(name,r["counts"],r["known_primary"],r["eligible_endpoint_summary"])
