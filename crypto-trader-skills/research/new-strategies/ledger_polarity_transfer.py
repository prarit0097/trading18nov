"""Transfer unchanged relative-breakout ranks to native post-ledger histories."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math
import sys

from basket_replay import CASH,DRAG,FEE,PRODUCTS,SYMBOLS
from crosslead_v2 import endpoints,load
from lag_response import trial
from collect import utc

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"ledger_polarity_transfer_results.json.gz"
PROTO="7df604606f4057aab9ecb1c609e8c0eb55bf0273caffe9984071d05c4ac8a847"
FIELDS=("gross","fee","drag","net","stress")
ARMS=("weak","strong","long")


def read():
    digest=lambda f:sha256(f.read_bytes()).hexdigest()
    assert sha256((ROOT/"ledger_polarity_transfer_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTO
    archive=ROOT/"ledger_hypothesis_market.json.gz";manifest=ROOT/"crosslead_v2_manifest.json"
    h=digest(archive)
    assert h==json.loads((ROOT/"ledger_hypothesis_results.json").read_bytes())["capture_sha256"]
    assert digest(PRODUCTS)==json.loads((ROOT/"ledger_hypothesis_registration.json").read_bytes())["files"][PRODUCTS.name]
    assert digest(manifest)=="5a0b9a2dcb759e468febf45e931955679011a6bb8c89171c774809ea02bd3366"
    metadata=json.loads(manifest.read_bytes())
    tape=load("nov22_dec01",metadata)
    five=defaultdict(dict)
    for block in json.loads(gzip.decompress(archive.read_bytes())).values():
        for s in SYMBOLS:
            for bar in block[s]:
                t=bar["time"]
                if t in five[s]:
                    assert five[s][t]==bar
                five[s][t]=bar
    return five,tape,json.loads(PRODUCTS.read_bytes())["products"],dict(five_minutes=h,one_minute_manifest=digest(manifest),product_terms=digest(PRODUCTS),one_minute_chunks=len(metadata["nov22_dec01"]))


def direction(t,history):
    rank={}
    for s in SYMBOLS:
        window=[history[s].get(k) for k in range(t-21*300,t,300)]
        if any(r is None for r in window):
            return "incomplete_history",None
        if window[-1]["volume"]<=0:
            return "inactive_last_bar",None
        high=max(D(str(b["high"])) for b in window[:-1]);close=D(str(window[-1]["close"]))
        assert min(high,close)>0 and window[-1]["time"]+300==t
        rank[s]=Fraction(close)/Fraction(high)
    lo,hi=min(rank.values()),max(rank.values())
    weak=[s for s in rank if rank[s]==lo];strong=[s for s in rank if rank[s]==hi]
    if len(weak)!=1 or len(strong)!=1:return "tied_extreme",None
    return "signal",dict(weak=weak[0],strong=strong[0],long=None)


def sides(s):
    return {coin:-1 if s==coin else 1 for coin in SYMBOLS}


def markout(t,market,terms,sign):
    change=turn=D(0)
    for s in SYMBOLS:
        data=market["MARK:"+s]
        if any(k not in data for k in (t,t+600)):return None
        a,b=[D(str(data[k]["open"])) for k in (t,t+600)]
        q=3*D(terms[s]["contract_value"])
        change+=sign[s]*q*(b-a);turn+=q*(a+b)
    fee=turn*FEE;drag=turn*DRAG
    ret=dict(zip(FIELDS,map(float,(change,fee,drag,change-fee-drag,change-(fee+drag)*D("1.5")))))
    assert math.isclose(ret["net"],endpoints(market,terms,t,sign),abs_tol=1e-9)
    return ret


def attempt(t,market,terms,s,cash,loss):
    o=trial(t,market,terms,sides(s),cash,loss);m=o.get("models",{}).get("candidate")
    out=dict(status=o["status"])
    if o["status"]=="settled":
        assert all(k in m for k in FIELDS)
        assert math.isclose(sum(v["net"] for v in m["legs"].values()),m["net"],abs_tol=1e-8)
        out.update({k:m[k] for k in FIELDS})
        out["loss"]=sum(max(0,-v["net"]) for v in m["legs"].values())
        assert all((leg["exit_evidence_clock"]+19800)//86400==(t+19800)//86400 for leg in m["legs"].values())
    return out


def summarize(rows):
    return dict(n=len(rows),wins=sum(r["net"]>0 for r in rows),
                **{k:math.fsum(r[k] for r in rows) if rows else None for k in FIELDS})


def measure(begin,end,five,market,terms):
    events=[];statuses=Counter();used=defaultdict(D);cash=CASH;on=True;account=[];peak=CASH;dd=D(0)
    for t in range(utc(begin),utc(end),300):
        if t%3600 not in (300,1200,2100):continue
        why,sign=direction(t,five)
        statuses[why]+=1
        if not sign:continue
        marks={k:markout(t,market,terms,sides(s)) for k,s in sign.items()}
        fixed={k:attempt(t,market,terms,s,CASH,D(0)) for k,s in sign.items()}
        day=(t+19800)//86400
        if not on:walk=dict(status="suspended")
        elif cash==CASH and not used[day]:walk=fixed["weak"]
        else:walk=attempt(t,market,terms,sign["weak"],cash,used[day])
        if walk["status"]=="unknown_exit":on=False
        if walk["status"]=="settled":
            cash+=D(str(walk["net"]));used[day]+=D(str(walk["loss"]))
            peak=max(peak,cash);dd=max(dd,peak-cash)
        account.append(walk);events.append(dict(t=t,short=sign,marks=marks,fixed=fixed,walk=walk))
    assert sum(statuses.values())==360
    out=dict(counts=statuses,fixed_status={a:Counter(r["fixed"][a]["status"] for r in events) for a in ARMS},
             paired_fixed={a:summarize([r["fixed"][a] for r in events if all(r["fixed"][k]["status"]=="settled" for k in ARMS)]) for a in ARMS},
             paired_marks={a:summarize([r["marks"][a] for r in events if all(r["marks"][k] is not None for k in ARMS)]) for a in ARMS},
             walk=dict(status=Counter(r["status"] for r in account),known=summarize([r for r in account if r["status"]=="settled"]),
                       terminal_net=float(cash-CASH) if on else None,
                       observed_drawdown=float(dd) if any(v["status"]=="settled" for v in account) else None,
                       terminal_drawdown=float(dd) if on else None))
    return dict(summary=out,events=events)


if __name__=="__main__":
    five,market,terms,sources=read()
    document=dict(protocol=PROTO,sources=sources,blocks={},orders=0)
    for a,b in [("2026-11-22","2026-11-27"),("2026-11-27","2026-12-02")]:
        result=measure(a,b,five,market,terms);document["blocks"][a]=result
        print(a,json.dumps(result["summary"],separators=(",",":")))
    raw=json.dumps(document,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if "--write" in sys.argv:OUT.write_bytes(gzip.compress(raw,mtime=0))
    else:assert gzip.decompress(OUT.read_bytes())==raw

