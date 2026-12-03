"""Rebuild features, UTC coverage and results with independent weighted augmented least squares."""
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
import gzip
import json
from math import log,sqrt,fsum,isclose
from pathlib import Path
import numpy as np
from scipy.linalg import lstsq

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
UNITS=(.003,.03,3.,3.)
PACK=ROOT/"ridge_forecast_results.json.gz"


def series(raw):
    return {k:{r["time"]:r for r in rr} for k,rr in raw.items()}


def schedule(month):
    for d in range(1,16):
        for h in range(24):
            for m in [5,20,35]:
                yield int(datetime(2026,month,d,h,m,tzinfo=timezone.utc).timestamp())


def observations(t,market):
    prices=[]
    for s in COINS:
        if market[s].get(t-600,{}).get("volume",0)<=0:return
        p=[]
        for i in [25,20,15,10]:
            r=market["MARK:"+s].get(t-60*i)
            if r is None:return
            assert r["time"]+300<=t-300
            p.append(r["close"])
        prices.append(p)
    x=[]
    for j in (1,2,3):
        inc=[log(p[j]/p[j-1])*1e4 for p in prices]
        avg=fsum(inc)/4
        x.extend([*inc,avg,sqrt(fsum((v-avg)**2 for v in inc)/4)])
    return x,[p[-1] for p in prices]


def marks(t,market):
    if any(k not in market["MARK:"+s] for s in COINS for k in (t,t+600)):return
    starts=[market["MARK:"+s][t]["open"] for s in COINS]
    ends=[market["MARK:"+s][t+600]["open"] for s in COINS]
    return [(v-u)*q for u,v,q in zip(starts,ends,UNITS)],sum((v+u)*q for u,v,q in zip(starts,ends,UNITS))


def weights(train):
    x=[];y=[];tt=[]
    for t in schedule(8):
        xy=observations(t,train);out=marks(t,train)
        if xy is None or out is None:continue
        x.append(xy[0]);y.append(out[0]);tt.append(t)
    n=Counter(t//86400 for t in tt);w=np.array([1/n[t//86400] for t in tt])
    mean=lambda a:np.sum(w[:,None]*a,axis=0)/len(n)
    a,b=np.array(x),np.array(y);mu=mean(a);sigma=np.sqrt(mean((a-mu)**2));sigma[sigma==0]=1
    z=(a-mu)/sigma
    # Include an explicit, unpenalized intercept in the augmented QR/SVD problem.
    design=np.column_stack((np.ones(len(x)),z))*np.sqrt(w[:,None])
    penalty=np.column_stack((np.zeros(18),np.eye(18)))
    coeff,*_=lstsq(np.vstack((design,penalty)),np.vstack((np.sqrt(w[:,None])*b,np.zeros((18,4)))),lapack_driver="gelsd")
    return mu,sigma,coeff,tt


def close(a,b):
    assert isclose(float(a),float(b),abs_tol=3.e-8,rel_tol=3.e-9),(a,b)


def verify():
    study=json.loads(gzip.decompress(PACK.read_bytes()))
    raw={}
    for name,digest in study["sources"].items():
        buf=(ROOT/name).read_bytes()
        assert sha256(buf).hexdigest()==digest
        raw[name]=json.loads(gzip.decompress(buf))
    train=series(raw["round7-delta.json.gz"]["august"])
    mu,sd,coef,tt=weights(train);reported=study["model"]
    assert len(tt)==reported["training_rows"] and max(tt)+600==reported["last_label"]
    assert Counter(t//86400 for t in tt)=={int(day):v for day,v in reported["training_dates"].items()}
    assert np.allclose(coef,np.vstack((reported["intercept"],reported["slopes"])),atol=2e-9)
    metrics=Counter()
    for mon,n in [(10,"october"),(11,"november")]:
        market=series(raw["delta-basket-repeat.json.gz"][n]);b=study["blocks"][n]
        obs=b["records"];marks_by_policy={k:[] for k in ("candidate","long","reverse")}
        assert [r["t"] for r in obs]==list(schedule(mon))
        assert max(tt)+600<obs[0]["t"]-1500
        settle=Counter();cash=Counter();calls=0
        for r in obs:
            t=r["t"];metrics["scheduled"]+=1
            x=observations(t,market)
            if x is None:assert r["status"]=="missing_inputs";continue
            metrics["eligible"]+=1
            pred=np.r_[1,(np.array(x[0])-mu)/sd]@coef
            assert np.allclose(pred,r["forecast"],rtol=1e-8,atol=1e-9)
            hurdle=1.5*.00089*sum(2*q*p+y for q,p,y in zip(UNITS,x[1],pred))
            close(r["edge"],sum(abs(pred)));close(r["hurdle"],hurdle)
            expected=(sum(abs(pred))>hurdle and all(pred!=0) and all(v+y/q>0 for v,y,q in zip(x[1],pred,UNITS)))
            assert expected==(r["status"]=="signal")
            mov=marks(t,market)
            for arm in ("candidate","long","reverse"):
                sg=np.sign(pred) if arm=="candidate" else -np.sign(pred) if arm=="reverse" else np.ones(4)
                if mov:
                    pr=r["marks"][arm];g=sum(a*b for a,b in zip(mov[0],sg));fee=mov[1]*.00059;drag=mov[1]*.0003
                    for f,v in [("gross",g),("fee",fee),("drag",drag),("net",g-fee-drag),("stress",g-1.5*(fee+drag))]:close(pr[f],v)
                    metrics["marks"]+=1
                    if expected:marks_by_policy[arm].append(pr)
                if not expected:continue
                min_margin=sum(q*market[s][t-300]["close"]/5 for s,q in zip(COINS,UNITS))
                st=r["fixed"][arm]
                if min_margin>136.8*.8:
                    assert st["status"]==r["walk"][arm]["status"]=="planning_veto";continue
                assert st["status"]==r["walk"][arm]["status"]=="settled"
                assert all(market[s][t]["volume"]>=3 and market[s][t-300]["volume"]>0 for s in COINS)
                v=[]
                for s,q,k in zip(COINS,UNITS,sg):
                    a=market[s][t]["open"];end=t+600;b2=market[s][end]
                    assert b2["volume"]>=3
                    # All observed marks strictly inside the barriers of all twelve actual arm-leg paths.
                    tick=float(raw["shock_recovery_inputs.json.gz"]["demo_products"][s]["tick_size"])
                    for k0 in (t,t+300):
                        mrk=market["MARK:"+s][k0]
                        raw_sl=a*(1-.01*k);raw_tp=a*(1+.02*k)
                        assert min(raw_sl,raw_tp)+tick<mrk["low"]<=mrk["high"]<max(raw_sl,raw_tp)-tick
                    p=b2["open"];v.append(((p-a)*q*k,(p+a)*q))
                    metrics["protected_legs"]+=1
                g=sum(row[0] for row in v);turn=sum(row[1] for row in v)
                for f,val in [("gross",g),("fee",turn*.00059),("drag",turn*.00030),("net",g-turn*.00089),("stress",g-1.5*turn*.00089)]:
                    close(st[f],val);close(r["walk"][arm][f],val)
                settle[arm]+=1;cash[arm]+=st["net"]
            calls+=int(expected)
        assert b["summary"]["signals"]==calls
        for arm,arr in marks_by_policy.items():
            sm=b["summary"]["selected_marks"][arm]
            assert sm["n"]==len(arr) and sm["wins"]==sum(v["net"]>0 for v in arr)
            close(sm["net"],sum(v["net"] for v in arr))
            assert b["summary"]["common_protected"][arm]["n"]==settle[arm]
            close(cash[arm],b["summary"]["accounts"][arm]["terminal_net"])
    print("Independent fit, calendars, costs and three signed policies:",dict(metrics))


if __name__=="__main__":verify()

