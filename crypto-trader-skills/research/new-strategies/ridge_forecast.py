"""Day-weighted ridge for embargoed cross-coin USD forecasts. No exchange client."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math
import sys

import numpy as np
from basket_replay import CASH,FEE,DRAG,SYMBOLS,levels,plan,reserve
from collect import utc
from round7_replay import index

ROOT=Path(__file__).resolve().parent
PACK=ROOT/"ridge_forecast_results.json.gz"
PROTO="fcf913033b65741b0190cb180e7091c7a8e55f1262fc7c9d5cebccae9fb86edb"
HASHES={"round7-delta.json.gz":"27e3d6bbd6a06087410c0985c9acb67c865028d44978a61b90ca427d374e856d",
        "delta-basket-repeat.json.gz":"6246cb4fd7839a8b03da912af3c2f1cd5983dea207a9105aff49779ccedb99c7",
        "shock_recovery_inputs.json.gz":"4ed193a0190b95dbbc754feda7dec948d5ee2a0037350464efe9af6e69209272"}
ARMS=("candidate","reverse","long")
FIELDS=("gross","fee","drag","net","stress")


def source(name):
    buf=(ROOT/name).read_bytes()
    assert sha256(buf).hexdigest()==HASHES[name]
    return json.loads(gzip.decompress(buf))


def clocks(first):
    return [first+3600*h+minute*60 for h in range(24*15) for minute in (5,20,35)]


def info(t,mkt):
    rows=[[mkt["MARK:"+s].get(k) for s in SYMBOLS] for k in range(t-1500,t-599,300)]
    # Opening stamps -25,-20,-15,-10m yield closes at -20,-15,-10,-5m.
    if not all(all(r is not None for r in row) for row in rows):return None
    if any(mkt[s].get(t-600,{}).get("volume",0)<=0 for s in SYMBOLS):return None
    close=np.array([[r["close"] for r in rr] for rr in rows])
    inc=10000*np.diff(np.log(close),axis=0)
    feat=np.column_stack((inc,inc.mean(axis=1),inc.std(axis=1))).ravel()
    return feat,close[-1]


def endpoint(t,mkt):
    a=[[mkt["MARK:"+s].get(k) for s in SYMBOLS] for k in (t,t+600)]
    if not all(all(r is not None for r in rr) for rr in a):return None
    return np.array([[r["open"] for r in rr] for rr in a])


def fit(mkt,q):
    x=[];y=[];dates=[];times=[];counts=Counter()
    for t in clocks(utc("2026-08-01")):
        counts[t//86400]+=0
        v=info(t,mkt);px=endpoint(t,mkt)
        if v is None or px is None:continue
        x.append(v[0]);y.append((px[1]-px[0])*q);dates.append(t//86400);times.append(t);counts[t//86400]+=1
    x,y=np.array(x),np.array(y)
    w=np.array([1/counts[day] for day in dates])
    mu=np.average(x,axis=0,weights=w);sd=np.sqrt(np.average((x-mu)**2,axis=0,weights=w))
    sd=np.where(sd>0,sd,1.);offset=np.average(y,axis=0,weights=w)
    z=(x-mu)/sd
    slope=np.linalg.solve(z.T@(w[:,None]*z)+np.eye(x.shape[1]),z.T@(w[:,None]*(y-offset)))
    assert max(times)+600<utc("2026-10-01")-1500
    return dict(mean=mu.tolist(),scale=sd.tolist(),intercept=offset.tolist(),slopes=slope.tolist(),
                training_dates=dict(counts),training_rows=len(x),last_label=max(times)+600)


def money(gross,turn):
    f=turn*float(FEE);d=turn*float(DRAG)
    return dict(gross=float(gross),fee=float(f),drag=float(d),net=float(gross-f-d),stress=float(gross-1.5*(f+d)))


def protect(t,mkt,meta,sd,cash,used,*,hold_seconds=600):
    if hold_seconds not in (300,600):
        raise ValueError("Unsupported protected hold duration")
    hist={s:[mkt[s].get(t-300)] for s in SYMBOLS}
    if any(r[0] is None or r[0]["volume"]<=0 for r in hist.values()):return dict(status="inactive_prior")
    proposal=plan(hist,sd,t,meta,cash,used)
    if not proposal:return dict(status="planning_veto")
    if any(mkt[s].get(t,{}).get("volume",0)<3 for s in SYMBOLS):return dict(status="entry_insufficient")
    px={s:D(str(mkt[s][t]["open"])) for s in SYMBOLS}
    if reserve(proposal[0],px,sd,meta,cash,used) is None:return dict(status="reserve_veto")
    legs=[]
    for s in SYMBOLS:
        side=sd[s];qty=3*D(meta[s]["contract_value"]);p=px[s]
        sl,tp=levels(p,D(meta[s]["tick_size"]),side)
        reason="deadline";end=t+hold_seconds
        for at in range(t,t+hold_seconds,300):
            b=mkt["MARK:"+s].get(at)
            if b is None:return dict(status="unknown_exit")
            o,l,h=[D(str(b[k])) for k in ("open","low","high")]
            loss,win=(l,h) if side>0 else (h,l)
            if side*(o-sl)<=0:reason="stop"
            elif side*(o-tp)>=0:reason="target"
            elif side*(loss-sl)<=0:reason="stop"
            elif side*(win-tp)>=0:reason="target"
            else:continue
            end=at+300;break
        e=mkt[s].get(end)
        if e is None or e["volume"]<3:return dict(status="unknown_exit")
        v=D(str(e["open"]))
        if reason=="target":v=min(v,tp) if side>0 else max(v,tp)
        m=money(float(side*(v-p)*qty),float((v+p)*qty))
        legs.append(dict(m,coin=s,exit=end,reason=reason))
    return dict(status="settled",legs=legs,**{k:math.fsum(v[k] for v in legs) for k in FIELDS})


def agg(rows):
    return dict(n=len(rows),wins=sum(r["net"]>0 for r in rows),**{k:math.fsum(r[k] for r in rows) if rows else None for k in FIELDS})


def evaluate(start,market,meta,q,fit_):
    coef=np.array(fit_["slopes"]);offset=np.array(fit_["intercept"])
    states={k:dict(cash=CASH,peak=CASH,dd=D(0),loss=defaultdict(D),active=True) for k in ARMS}
    records=[];daily=defaultdict(Counter)
    for t in clocks(start):
        day=t//86400;d=daily[day];d["scheduled"]+=1
        obs=info(t,market)
        if obs is None:
            d["missing_inputs"]+=1;records.append(dict(t=t,status="missing_inputs"));continue
        x,p=obs;y=offset+((x-fit_["mean"])/fit_["scale"])@coef
        implied=p+y/q
        hurdle=1.5*.00089*np.sum((p+implied)*q);edge=np.abs(y).sum()
        sig=np.sign(y).astype(int)
        dirs=dict(candidate=sig,reverse=-sig,long=np.ones(4,dtype=int))
        invalid= bool(0 in sig or (implied<=0).any())
        yes=not invalid and edge>hurdle
        status="invalid_forecast" if invalid else "signal" if yes else "below_cost"
        rec=dict(t=t,status=status,forecast=y.tolist(),edge=float(edge),hurdle=float(hurdle))
        px=endpoint(t,market)
        if px is not None and not invalid:
            diff=(px[1]-px[0])*q;turn=float(np.sum((px[0]+px[1])*q))
            rec["marks"]={k:money(float(diff@ss),turn) for k,ss in dirs.items()}
        if yes:
            fx={};walk={}
            for k,ss in dirs.items():
                sides={s:int(v) for s,v in zip(SYMBOLS,ss)}
                fx[k]=protect(t,market,meta,sides,CASH,D(0))
                st=states[k];used=st["loss"][(t+19800)//86400]
                if not st["active"]:ws=dict(status="suspended")
                elif st["cash"]==CASH and not used:ws=fx[k]
                else:ws=protect(t,market,meta,sides,st["cash"],used)
                if ws["status"]=="unknown_exit":st["active"]=False
                if ws["status"]=="settled":
                    st["cash"]+=D(str(ws["net"]));st["peak"]=max(st["peak"],st["cash"])
                    st["dd"]=max(st["dd"],st["peak"]-st["cash"])
                    for leg in ws["legs"]:
                        st["loss"][(leg["exit"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
                walk[k]={a:v for a,v in ws.items() if a!="legs"}
            rec.update(fixed=fx,walk=walk)
        d[status]+=1;records.append(rec)
    obs=[r for r in records if "forecast" in r];signals=[r for r in obs if r["status"]=="signal"]
    summary=dict(scheduled=len(records),eligible=len(obs),signals=len(signals),dates=len(daily),active_days=sum(v["signal"]>0 for v in daily.values()),daily=daily,
                 max_forecast_hurdle_ratio=max((r["edge"]/r["hurdle"] for r in obs if r["hurdle"]>0),default=None))
    for typ,rows in [("all_marks",obs),("selected_marks",signals)]:
        summary[typ]={k:agg([r["marks"][k] for r in rows if "marks" in r]) for k in ARMS}
    summary["common_protected"]={k:agg([r["fixed"][k] for r in signals if all(r["fixed"][j]["status"]=="settled" for j in ARMS)]) for k in ARMS}
    summary["standalone_status"]={k:Counter(r["fixed"][k]["status"] for r in signals) for k in ARMS}
    summary["accounts"]={}
    for k,st in states.items():
        known=[r["walk"][k] for r in signals if r["walk"][k]["status"]=="settled"]
        summary["accounts"][k]=dict(known=agg(known),counts=Counter(r["walk"][k]["status"] for r in signals),
            terminal_net=float(st["cash"]-CASH) if st["active"] else None,terminal_drawdown=float(st["dd"]) if st["active"] else None,
            known_drawdown=float(st["dd"]) if known else None)
    return dict(summary=summary,records=records)


def run():
    assert sha256((ROOT/"ridge_forecast_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTO
    meta=source("shock_recovery_inputs.json.gz")["demo_products"]
    q=np.array([3*float(meta[s]["contract_value"]) for s in SYMBOLS]);assert np.allclose(q,[.003,.03,3,3])
    model=fit(index(source("round7-delta.json.gz")["august"]),q)
    valid=source("delta-basket-repeat.json.gz")
    blocks={name:evaluate(utc(start),index(valid[name]),meta,q,model) for name,start in (("october","2026-10-01"),("november","2026-11-01"))}
    return dict(protocol=PROTO,sources=HASHES,model=model,blocks=blocks,orders=0)


if __name__=="__main__":
    res=run()
    out=json.dumps(res,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if "--write" in sys.argv:PACK.write_bytes(gzip.compress(out,mtime=0))
    else:assert json.loads(out)==json.loads(gzip.decompress(PACK.read_bytes()))
    print("training",res["model"]["training_rows"],len(res["model"]["training_dates"]))
    for n,b in res["blocks"].items():
        s=b["summary"]
        print(n,s["eligible"],s["signals"],s["active_days"],s["max_forecast_hurdle_ratio"],s["common_protected"],s["accounts"]["candidate"])

