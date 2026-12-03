"""Verify fixed jumps, estimate fee-charged mark comparisons, and expose planner vetoes."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from statistics import median
import sys
from unittest.mock import patch
from math import log

import basket_replay as planner
import jump_recovery as j
from calendar_impulse import tape

OUTPUT=j.ROOT/"jump_recovery_comparison.json.gz"


def archive_links(doc):
    for region in doc["blocks"].values():
        for rec in region["receipts"]:
            archive=j.CACHE/(j.digest(rec["url"].encode())+".gz")
            if archive.exists():
                assert j.digest(gzip.decompress(archive.read_bytes()))==rec["sha256"]


def reconstruction(source,result):
    calls={}
    for name,block in source["blocks"].items():
        recorded={r["t"]:r for r in result["blocks"][name]["rows"]}
        bars={s:{a[0]:a for a in rows} for s,rows in block["series"].items()}
        groups=[]
        for t in j.grid(j.BLOCKS[name]):
            r=recorded[t]
            ups=[];downs=[]
            for s in j.COINS:
                b=bars[s]; trade=b[t-25*60]
                previous=[b[z] for z in range(t-85*60,t-25*60,300)]
                assert len(previous)==12 and all(x[3]>0 and x[4]>0 for x in previous+[trade]+[b[t-n*60] for n in (20,15,10)])
                rel=log(trade[2]/trade[1]);median_rel=median(abs(log(x[2]/x[1])) for x in previous)
                assert abs(rel-r["features"][s]["jump"])<1e-11
                if abs(rel)<=.00178 or abs(rel)<=median_rel or trade[3]<=median(x[3] for x in previous):continue
                # In log prices, a half retracement occurs at the geometric mean.
                final=b[t-10*60][2]; mid=(trade[1]*trade[2])**.5
                (ups if rel>0 else downs).append(final<=mid if rel>0 else final>=mid)
            majority=ups if len(ups)>=3 else downs if len(downs)>=3 else []
            if not majority:
                assert r["status"]=="no_majority_jump" and r["side"] is None;continue
            fade=-1 if len(ups)>=3 else 1
            ok=sum(majority)>=3
            assert ((r["status"],r["side"])==("signal",fade) if ok else (r["status"],r["side"])==("insufficient_recovery",None))
            groups.append([t,fade,"signal" if ok else "no_recovery"])
        calls[name]=groups
    return calls


def collect(g):
    market={}
    for block,items in g.items():
        d=defaultdict(set)
        for t,side,state in items:
            if state=="no_recovery":d[t//86400].update((t,t+600))
        jobs=[(v,"MARK:"+s+"USD",minutes) for minutes in d.values() for s in j.COINS for v in j.VENDORS]
        data={v:defaultdict(list) for v in j.VENDORS};links=[]
        with ThreadPoolExecutor(6) as pool:observations=list(pool.map(j.delta,jobs))
        for venue,s,rows,link in observations:data[venue][s].extend(rows);links.append(link)
        market[block]=dict(market=data,receipts=links)
    return market


def why(t,di,market,p):
    native={s+"USD":[market[s+"USD"].get(t-60)] for s in j.COINS}
    thin=[s for s,a in native.items() if a[0] is None or a[0]["volume"]<=0]
    if thin:return dict(status="inactive_prior",symbols=thin)
    with patch.object(planner,"plan_batch",wraps=planner.plan_batch) as fn:
        projects=planner.plan(native,dict.fromkeys(native,di),t,p,planner.CASH,D(0))
    assert projects is None and fn.called
    # Repeat the recorded pure call so its return, including the specific market veto, can be reported.
    refusal=planner.plan_batch(*fn.call_args.args,**fn.call_args.kwargs)
    out={k:refusal.get(k) for k in ("status","minimum_margin_at_5x","margin_budget","rejected")}
    if out["minimum_margin_at_5x"] is not None:assert D(out["minimum_margin_at_5x"])>D(out["margin_budget"])
    return out


def score(groups,add,original,result):
    output={}
    for block,items in groups.items():
        output[block]={}
        for v in j.VENDORS:
            saved=original["blocks"][block]["market"][v]; extra=add[block]["market"][v]
            trans=tape(saved);meta=original["products"][v]
            c={}
            q=defaultdict(list);reasons={}
            for t,side,st in items:
                if st=="signal":
                    reasons[t]=why(t,side,trans,meta)
                    inp=saved
                else:inp=extra
                bys={s:{x[0]:x[1] for x in inp.get("MARK:"+s+"USD",[])} for s in j.COINS}
                if any(t not in o or t+600 not in o for o in bys.values()):
                    q[st].append(dict(t=t,net=None));continue
                p={s:(D(str(o[t])),D(str(o[t+600])),3*D(meta[s+"USD"]["contract_value"])) for s,o in bys.items()}
                gross=side*sum((x-e)*qty for e,x,qty in p.values()); turns=sum((x+e)*qty for e,x,qty in p.values())
                q[st].append(dict(t=t,net=float(gross-turns*D(".00089")),stress=float(gross-turns*D(".001335")),gross=float(gross)))
            for st,ev in q.items():
                found=[x for x in ev if x["net"] is not None]
                c[st]=dict(n=len(found),wins=sum(x["net"]>0 for x in found),net=sum(x["net"] for x in found),
                           stress=sum(x["stress"] for x in found),gross=sum(x["gross"] for x in found),events=ev)
            a=c["signal"];expected=result["blocks"][block][v]["marks"]["candidate"]
            assert a["n"]==expected["n"] and a["wins"]==expected["wins"] and abs(a["net"]-expected["net"])<1e-7
            assert result["blocks"][block][v]["standalone"]["candidate"]["n"]==0
            output[block][v]=dict(marks=c,original_planner=reasons)
    return output


def main():
    s=j.read(j.SOURCE);r=j.read(j.RESULT);m=j.read(j.MARKET)
    assert r["source_sha256"]==j.digest(j.SOURCE.read_bytes()) and r["delta_sha256"]==j.digest(j.MARKET.read_bytes())
    groups=reconstruction(s,r)
    if "--capture" in sys.argv and not OUTPUT.exists():
        extra=collect(groups)
        metrics=score(groups,extra,m,r)
        j.write(OUTPUT,dict(protocol=j.PROTO,extra=extra,metrics=metrics))
    saved=j.read(OUTPUT);metrics=score(groups,saved["extra"],m,r)
    assert json.loads(json.dumps(metrics))==saved["metrics"]
    archive_links(s);archive_links(m);archive_links({"blocks":saved["extra"]})
    for block,by in metrics.items():
        for venue,rec in by.items():
            print(block,venue,{k:(u["n"],u["wins"],round(u["net"],5),round(u["stress"],5)) for k,u in rec["marks"].items()},
                  rec["original_planner"],flush=True)


if __name__=="__main__":main()
