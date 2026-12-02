"""Fit once, then collect and evaluate a frozen four-asset state policy."""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

import basket_replay as engine
from collect import collect,utc
from replay import day,summarize,valid
from round7_model import SYMBOLS,ACTIONS,state,fit

ROOT=Path(__file__).resolve().parent
TRAIN=(("may","2026-05-01","2026-05-16"),("june","2026-06-01","2026-06-16"),
       ("july","2026-07-01","2026-07-16"))
TEST=(("august","2026-08-01","2026-08-16"),("october","2026-10-16","2026-10-31"),
      ("recent","2026-11-23","2026-12-02"))
SERIES=(*SYMBOLS,*("MARK:"+s for s in SYMBOLS))


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path,payload):
    Path(path).write_text(json.dumps(payload,allow_nan=False,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")


def deserialize(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def index(raw):
    tapes={}
    for symbol in SERIES:
        items=raw[symbol]
        rows=[dict(r,volume=r.get("volume") or 0) if symbol.startswith("MARK:") else r for r in items]
        tapes[symbol]={r["time"]:r for r in rows}
        if len(tapes[symbol])!=len(rows) or any(r["time"]%300 or not valid(r) for r in rows):
            raise ValueError("Invalid tape "+symbol)
    return tapes


def slots(tapes,first,end,coverage):
    for t in range(first,end-600,300):
        if t%3600 not in (300,1200,2100):continue
        coverage["scheduled"]+=1
        window={s:[tapes[s].get(u) for u in range(t-7200,t,300)] for s in SERIES}
        if any(None in tail for tail in window.values()):
            coverage["incomplete_history"]+=1
            continue
        traded={s:window[s] for s in SYMBOLS}
        key=state(traded,{s:window["MARK:"+s] for s in SYMBOLS})
        if key is None:
            coverage["insufficient_active_trade_history"]+=1
            continue
        coverage["observable_decisions"]+=1
        yield t,traded,key


def evaluate(tapes,t,history,action,cash,loss,products):
    signs=dict(zip(SYMBOLS,ACTIONS[action]))
    planned=engine.plan(history,signs,t,products,cash,loss)
    if not planned:return "planning_veto",{}
    orders,reserve=planned
    status,row=engine.close_basket(tapes,t,orders,signs,products,cash,loss)
    if status=="settled":row["pretrade_reserve"]=reserve
    return status,row


def train(capture):
    raw=deserialize(capture)
    products=read(engine.PRODUCTS)["products"]
    labels=[]
    training={}
    for k,left,right in TRAIN:
        tapes=index(raw[k]);counts=Counter();coverage=Counter()
        for t,history,key in slots(tapes,utc(left),utc(right),coverage):
            for action in ACTIONS:
                status,r=evaluate(tapes,t,history,action,engine.CASH,D(0),products)
                counts[status]+=1
                if status!="settled":continue
                notional=sum(x["entry_price"]*x["quantity"] for x in r["legs"])
                gross=r["gross"];costs=r["fee"]+r["drag"]
                labels.append(dict(day=day(t),state=key,action=action,win=int(gross>costs),
                                   stress_bp=(gross-1.5*costs)*10000/notional))
        training[k]=dict(coverage=dict(coverage),action_labels=dict(counts))
    return dict(model=fit(labels),training=training,training_capture_sha256=digest(capture),
                rule_sha256=digest(ROOT/"round7_model.py"),protocol_sha256=digest(ROOT/"round7-protocol.md"),
                training_label_count=len(labels))


def test(frozen,capture):
    record=read(frozen)
    if (record["rule_sha256"]!=digest(ROOT/"round7_model.py") or
            record["protocol_sha256"]!=digest(ROOT/"round7-protocol.md")):
        raise ValueError("Frozen model specification changed")
    model=record["model"];raw=deserialize(capture);products=read(engine.PRODUCTS)["products"]
    out=dict(model_sha256=digest(frozen),test_capture_sha256=digest(capture),
             basket_engine_sha256=digest(ROOT/"basket_replay.py"),
             product_metadata_sha256=digest(engine.PRODUCTS),blocks={})
    for k,left,right in TEST:
        first,end=utc(left),utc(right);tapes=index(raw[k])
        coverage=Counter();counts=Counter();state_counts=Counter()
        cash=engine.CASH;busy=first;daily=defaultdict(D);baskets=[];unresolved=[]
        for t,history,key in slots(tapes,first,end,coverage):
            state_counts[key]+=1
            option=model["states"][key];action=option["action"]
            if action is None:
                counts["abstain"]+=1
                continue
            counts["signals"]+=1
            if t<busy:
                counts["busy_or_suspended"]+=1
                continue
            loss=max(D(0),-daily[day(t+19800)])
            status,row=evaluate(tapes,t,history,action,cash,loss,products)
            counts[status]+=1
            if status in ("entry_unobservable","exit_unobservable"):
                unresolved.append(dict(row,entry=t,state=key,action=action,kind=status))
                if status=="exit_unobservable":busy=end
            if status!="settled":continue
            row.update(state=key,action=action,win_probability=option["estimates"][action]["probability"],
                       pooled_probability=model["pooled"][action]["probability"],cash_before=float(cash))
            for leg in row["legs"]:
                pnl=D(str(leg["gross"]))-D(str(leg["fee"]))-D(str(leg["drag"]))
                daily[day(leg["exit"]+19800)]+=pnl;cash+=pnl
            row["cash_after"]=float(cash);busy=row["exit"];baskets.append(row)
        summary=summarize(baskets,first,end,attempts=19)
        def brier(field):
            if not baskets:return None
            return sum((r[field]-int(r["gross"]>r["fee"]+r["drag"]))**2 for r in baskets)/len(baskets)
        passes=(k!="recent" and summary["trades"]>=30 and summary["trading_days"]>=10 and
                summary["net_usd"]>0 and summary["stress_net_usd"]>0
                and summary["lower_day_bootstrap_mean_usd"]>0 and not unresolved)
        assert abs(float(cash-engine.CASH)-summary["net_usd"])<1e-8
        out["blocks"][k]=dict(coverage=dict(coverage),states=dict(state_counts),counters=dict(counts),
                              basket_summary=summary,brier=brier("win_probability"),pooled_brier=brier("pooled_probability"),
                              passes=passes,baskets=baskets,unresolved=unresolved)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("train");a.add_argument("capture",type=Path);a.add_argument("model",type=Path)
    a=sub.add_parser("collect");a.add_argument("capture",type=Path)
    a=sub.add_parser("score");a.add_argument("model",type=Path);a.add_argument("capture",type=Path);a.add_argument("output",type=Path)
    args=p.parse_args()
    if args.action=="train":
        model=train(args.capture);write(args.model,model)
        print("Labels",model["training_label_count"],"sha256",digest(args.model))
        print({k:v["action"] for k,v in model["model"]["states"].items()})
    elif args.action=="collect":
        collect(args.capture,TEST,SERIES)
    else:
        result=test(args.model,args.capture);write(args.output,result)
        for k,r in result["blocks"].items():
            m=r["basket_summary"]; print(k,m["trades"],m["wins"],m["net_usd"],m["stress_net_usd"],r["counters"])
