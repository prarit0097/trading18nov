"""Precommitted conditional-runs signal, day-balanced walk-forward and native protected replay."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from functools import lru_cache
from math import comb,fsum
from pathlib import Path
import gzip,json,sys

from aligned_pair import CASH
from residual_forward import filehash,utc
from ridge_forecast import ARMS, FIELDS, SYMBOLS, agg, clocks, money, protect, source
from round7_replay import index
from seasonal_room import save

ROOT=Path(__file__).resolve().parent
PIN="de4ec63c9f028b75a66a898de7cae9f75f26f92d746706b1f3ba88e6d59a2ac3"
REG=ROOT/"market_runs_protocol.md"
OUT=ROOT/"market_runs_results.json.gz"
REGIMES=("persistent","alternating")
Q={s:float(v) for s,v in zip(SYMBOLS,(".003",".03","3","3"))}
DAY=86400


def choose(n,k):
    return comb(n,k) if 0<=k<=n else 0


@lru_cache(maxsize=2048)
def distribution(up,down):
    counts={}
    for runs in range(2,up+down+1):
        k=runs//2
        counts[runs]=(2*choose(up-1,k-1)*choose(down-1,k-1) if runs%2==0 else
                      choose(up-1,k)*choose(down-1,k-1)+choose(down-1,k)*choose(up-1,k-1))
    assert sum(counts.values())==comb(up+down,up)
    return counts


def classify(t,market):
    prices=[[market["MARK:"+s].get(u) for s in SYMBOLS] for u in range(t-7800,t-599,300)]
    if len(prices)!=25 or any(not all(row) for row in prices):return {"stage":"missing_marks"}
    close=[[D(str(k["close"])) for k in row] for row in prices]
    if any(x<=0 for row in close for x in row):return {"stage":"missing_marks"}
    signs=[]
    for a,b in zip(close,close[1:]):
        # Multiply by the positive common denominator to preserve exact zero.
        scaled=[int(v.scaleb(max(-x.as_tuple().exponent for x in a+b))) for v in a]
        latest=[int(v.scaleb(max(-x.as_tuple().exponent for x in a+b))) for v in b]
        change=sum((latest[i]-scaled[i])*scaled[(i+1)%4]*scaled[(i+2)%4]*scaled[(i+3)%4] for i in range(4))
        if change:signs.append(1 if change>0 else -1)
    up=signs.count(1);down=signs.count(-1)
    if min(up,down)<2:return dict(stage="single_sign",up=up,down=down)
    r=1+sum(i!=j for i,j in zip(signs,signs[1:]));h=distribution(up,down);n=sum(h.values())
    low=sum(v for k,v in h.items() if k<=r);high=sum(v for k,v in h.items() if k>=r)
    out=dict(stage="ordinary_runs",up=up,down=down,runs=r,lower=low,upper=high,paths=n,last=signs[-1])
    state="persistent" if 40*low<=n else "alternating" if 40*high<=n else None
    if state:
        out.update(stage=state,side=signs[-1]*(1 if state=="persistent" else -1),prices=[float(p) for p in close[-1]])
    return out


def labels(t,market):
    rows=[[market["MARK:"+s].get(u) for s in SYMBOLS] for u in (t,t+600)]
    if not all(all(r) for r in rows):return None
    return [[float(a["open"]) for a in row] for row in rows]


def decision(t,market,bank):
    out=classify(t,market);g=out["stage"]
    if g not in REGIMES:return dict(out,admission="no_regime")
    dated=bank[g]
    assert all(int(d)*DAY+DAY<=t for d in dated)
    if len(dated)<3:return dict(out,prior_days=len(dated),admission="insufficient_prior_dates")
    estimates=[fsum(v[i] for v in dated.values())/len(dated) for i in range(4)]
    p=out["prices"];q=list(Q.values());side=out["side"]
    target=[p[i]*(1+side*estimates[i]) for i in range(4)]
    gross=fsum(p[i]*q[i]*estimates[i] for i in range(4))
    cost=.001335*fsum((p[i]+target[i])*q[i] for i in range(4))
    return dict(out,prior_days=len(dated),expected_move=gross,stressed_turn_cost=cost,
                admission="signal" if min(target)>0 and gross>cost else "below_cost")


def alternatives(sign):return {"candidate":sign,"reverse":-sign,"long":1}


def markout(px,sign):
    a,b=px
    return {arm:money(fsum(q*side*(y-x) for q,x,y in zip(Q.values(),a,b)),fsum(q*(y+x) for q,x,y in zip(Q.values(),a,b)))
            for arm,side in alternatives(sign).items()}


def empty_accounts():
    return {p:dict(cash=CASH,peak=CASH,dd=D(0),daily=defaultdict(D),active=True) for p in ARMS}


def account_rows(t,market,meta,sign,accounts):
    fixed={};walk={}
    for arm,d in alternatives(sign).items():
        sd=dict.fromkeys(SYMBOLS,d);f=fixed[arm]=protect(t,market,meta,sd,CASH,D(0));a=accounts[arm]
        used=a["daily"][(t+19800)//DAY]
        w=({"status":"suspended"} if not a["active"] else f if a["cash"]==CASH and not used
           else protect(t,market,meta,sd,a["cash"],used))
        if w["status"]=="unknown_exit":a["active"]=False
        if w["status"]=="settled":
            a["cash"]+=D(str(w["net"]));a["peak"]=max(a["peak"],a["cash"]);a["dd"]=max(a["dd"],a["peak"]-a["cash"])
            for leg in w["legs"]:a["daily"][(leg["exit"]+19800)//DAY]+=max(D(0),-D(str(leg["net"])))
        walk[arm]={k:v for k,v in w.items() if k!="legs"}
    return fixed,walk


def evaluate(market,start,meta,bank,training):
    first=utc(start);scheduled=clocks(first);records=[];accounts=empty_accounts()
    for day in range(first//DAY,first//DAY+15):
        learned=defaultdict(list)
        for t in (u for u in scheduled if u//DAY==day):
            v=decision(t,market,bank);state=v["stage"];r=dict(t=t,**v)
            if state in REGIMES:
                px=labels(t,market)
                if px:
                    a,b=px;learned[state].append([v["side"]*(y/x-1) for x,y in zip(a,b)]);r["markout"]=markout(px,v["side"])
                if not training and v["admission"]=="signal":
                    r["fixed"],r["walk"]=account_rows(t,market,meta,v["side"],accounts)
            records.append(r)
        for g,items in learned.items():
            bank[g][str(day)]=[fsum(x)/len(items) for x in zip(*items)]
    signals=[r for r in records if r["admission"]=="signal" and not training]
    matched=[r for r in signals if all(r["fixed"][k]["status"]=="settled" for k in ARMS)]
    summary=dict(scheduled=len(records),regimes=dict(Counter(r["stage"] for r in records)),admission=dict(Counter(r["admission"] for r in records)),
                 directional_marks={},selected_marks={},standalone={},matched={},accounts={})
    for g in REGIMES:
        summary["directional_marks"][g]={k:agg([r["markout"][k] for r in records if r["stage"]==g and "markout" in r]) for k in ARMS}
    for k in ARMS:
        summary["selected_marks"][k]=agg([r["markout"][k] for r in signals if "markout" in r])
        summary["standalone"][k]=dict(statuses=dict(Counter(r["fixed"][k]["status"] for r in signals)),**agg([r["fixed"][k] for r in signals if r["fixed"][k]["status"]=="settled"]))
        summary["matched"][k]=agg([r["fixed"][k] for r in matched]);a=accounts[k]
        summary["accounts"][k]=dict(statuses=dict(Counter(r["walk"][k]["status"] for r in signals)),
            terminal_net=float(a["cash"]-CASH) if a["active"] else None,known_dd=float(a["dd"]),known_change=float(a["cash"]-CASH))
    return dict(summary=summary,records=records)


def run():
    assert filehash(REG)==PIN
    bank={k:{} for k in REGIMES};meta=source("shock_recovery_inputs.json.gz")["demo_products"]
    history=source("round7-delta.json.gz");test=source("delta-basket-repeat.json.gz");blocks={}
    for label,start,raw,train in (("august","2026-08-01",history,True),("october","2026-10-01",test,False),("november","2026-11-01",test,False)):
        blocks[label]=evaluate(index(raw[label]),start,meta,bank,train);s=blocks[label]["summary"]
        print(label,s["regimes"],s["admission"],s["standalone"]["candidate"])
    save(OUT,dict(protocol=PIN,blocks=blocks,final_day_bank=bank,orders=0))


if __name__=="__main__":run()
