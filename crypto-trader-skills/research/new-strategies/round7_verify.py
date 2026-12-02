"""Verify out-of-sample outcomes and diagnose the tail of the original training labels."""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
from math import log
from statistics import mean,median
from pathlib import Path

import basket_replay as engine
from collect import utc
from replay import day
from round7_model import SYMBOLS,ACTIONS
from round7_replay import TRAIN,TEST,read,write,deserialize,index,slots,evaluate,digest


def training_tail(path,products):
    raw=deserialize(path)
    daily=defaultdict(list)
    extreme=[]
    for name,start,end in TRAIN:
        tapes=index(raw[name])
        for t,history,key in slots(tapes,utc(start),utc(end),Counter()):
            status,b=evaluate(tapes,t,history,"all_long",engine.CASH,D(0),products)
            if status!="settled":continue
            basis=sum(x["entry_price"]*x["quantity"] for x in b["legs"])
            bp=(b["gross"]-1.5*(b["fee"]+b["drag"]))*10000/basis
            daily[day(t)].append(bp)
            if bp>200:
                extreme.append(dict(entry=t,state=key,stressed_bp=bp,
                    legs=[{k:l[k] for k in ("symbol","entry_price","exit_price","reason")} for l in b["legs"]]))
    return dict(labels=sum(map(len,daily.values())),days=len(daily),
                pooled_day_mean_stress_bp=mean(mean(vals) for vals in daily.values()),
                median_all_long_stress_bp=median(v for vals in daily.values() for v in vals),
                over_200bp=len(extreme),top_example=max(extreme,key=lambda x:x["stressed_bp"]) if extreme else None,
                day_mean_after_clipping_positive_tail_at_200bp=mean(mean(min(200,v) for v in vals) for vals in daily.values()))


def verify(training,capture,model,report):
    products=read(engine.PRODUCTS)["products"]
    fitted=read(model);saved=read(report);raw=deserialize(capture)
    assert digest(capture)==saved["test_capture_sha256"] and digest(model)==saved["model_sha256"]
    checked=Counter()
    for period,left,right in TEST:
        tapes=index(raw[period]);cell=saved["blocks"][period];cash=D("136.80");peak=cash;dd=D(0);prev=utc(left)
        win=0;scored=[];prior=[];gross=fee=drag=D(0)
        for b in cell["baskets"]:
            t=b["entry"];assert prev<=t<utc(right)-600 and t%3600 in (300,1200,2100)
            moves=[];spread=0
            for s in SYMBOLS:
                trades,marks=tapes[s],tapes["MARK:"+s];last=t-300
                moves.append(log(marks[last]["close"]/marks[last-1800]["close"]))
                basis=[log(trades[u]["close"]/marks[u]["close"]) for u in range(last-3600,last,300) if trades[u]["volume"]>0]
                assert len(basis)>=7 and trades[last]["volume"]>0
                spread+=abs(log(trades[last]["close"]/marks[last]["close"])-median(basis))>=.00089
            key="".join(str(int(v)) for v in (median(moves)>=0,sum(moves[2:])>=sum(moves[:2]),spread>=2))
            policy=fitted["model"]["states"][key];assert key==b["state"] and policy["action"]==b["action"]
            assert b["win_probability"]==policy["estimates"][b["action"]]["probability"]
            sides=dict(zip(SYMBOLS,ACTIONS[b["action"]])); local=D(0)
            assert set(sides)=={r["symbol"] for r in b["legs"]} and len(b["legs"])==4
            for r in b["legs"]:
                s=r["symbol"];d=sides[s];tape=tapes[s];tick=D(products[s]["tick_size"])
                size=D(products[s]["contract_value"])*3;entry=D(str(tape[t]["open"]))
                def level(v,up):
                    return (v/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
                stop=level(entry*(1-d*D(".01")),d<0);target=level(entry*(1+d*D(".02")),d>0)
                for u in (t,t+300):
                    z=tape[u]
                    if not z["volume"]:continue
                    op,lo,hi=(D(str(z[k])) for k in ("open","low","high"))
                    a,f=(lo,hi) if d==1 else (hi,lo)
                    if d*(op-stop)<=0:px,xt,why=op,u,"gap_stop";break
                    if d*(op-target)>=0:px,xt,why=target,u,"gap_target";break
                    if d*(a-stop)<=0:px,xt,why=stop,u+300,"stop";break
                    if d*(f-target)>=0:px,xt,why=target,u+300,"target";break
                else:
                    xt=t+600;assert tape[xt]["volume"]>0;px,why=D(str(tape[xt]["open"])),"deadline"
                assert (D(str(r["exit_price"])),r["exit"],r["reason"],r["side"])==(px,xt,why,d)
                g=(px-entry)*d*size;turn=(px+entry)*size;f=turn*D(".00059");slip=turn*D(".0003")
                gross+=g;fee+=f;drag+=slip;local+=g-f-slip;checked["legs"]+=1
            truth=int(local>0);win+=truth
            scored.append((b["win_probability"]-truth)**2)
            prior.append((fitted["model"]["pooled"][b["action"]]["probability"]-truth)**2)
            cash+=local;peak=max(peak,cash);dd=max(dd,peak-cash);prev=max(r["exit"] for r in b["legs"])
            assert abs(cash-D(str(b["cash_after"])))<D("1e-8")
            checked["baskets"]+=1
        m=cell["basket_summary"];assert m["trades"]==len(scored) and m["wins"]==win
        for k,v in (("gross_usd",gross),("net_usd",gross-fee-drag),("stress_net_usd",gross-D("1.5")*(fee+drag)),("closed_drawdown_usd",dd)):
            assert abs(D(str(m[k]))-v)<D("1e-8")
        assert (abs(cell["brier"]-mean(scored))<1e-12 and abs(cell["pooled_brier"]-mean(prior))<1e-12) if scored else cell["brier"] is cell["pooled_brier"] is None
    tail=training_tail(training,products)
    assert abs(tail["pooled_day_mean_stress_bp"]-fitted["model"]["pooled"]["all_long"]["stress_bp"])<1e-8
    return dict(checked=dict(checked),training_all_long=tail)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("training","capture","model","report","output"):p.add_argument(arg,type=Path)
    a=p.parse_args()
    result=verify(a.training,a.capture,a.model,a.report);write(a.output,result);print(result)
