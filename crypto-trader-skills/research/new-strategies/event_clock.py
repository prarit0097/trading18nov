"""Replay the frozen two-coin liquidation rule solely from sealed public receipts."""
import argparse
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from basket_replay import CASH,FEE,DRAG,PRODUCTS,levels,reserve
from liquidation_joint import BYBIT,DELTA,SYMS,bybit_observations,index_delta,quote_asof,rows

ROOT=Path(__file__).resolve().parent
START=1796246160000  # 2026-12-02 21:16 UTC
END=1796250463592
VERS="157e5bff1ead9e7af367e4ab69898cecab87b2225eb9f4914410a100b2f87d61"
BRUN="run-1796245063592-11632"
DRUN="run-1796243599657-3008"


def proposals(events,controls):
    history=[]
    active=None
    since=None
    last_alive=None
    ci=0
    for t,group in groupby(events,key=lambda x:x["row"]["received_ms"]):
        items=list(group)
        if not START<t<=END:
            continue
        group_end=(t,max(x["row"]["observation_seq"] for x in items))
        while ci<len(controls) and (controls[ci]["received_ms"],controls[ci]["observation_seq"])<=group_end:
            c=controls[ci];ci+=1
            when,ev=c["received_ms"],c["event"]
            if ev=="subscribed":
                active=c["connection"];since=max(START,when);last_alive=when;history=[]
            elif ev=="pong" and active==c["connection"]:
                if when-last_alive>31000:
                    since=max(START,when);history=[]
                last_alive=when
            elif ev in ("connection_open","connection_end","invalid_ack","invalid_pong","invalid_frame"):
                active=since=last_alive=None;history=[]
        history=[x for x in history if x["row"]["received_ms"]>=t-60000]
        history.extend(items)
        if active is None or t-since<60000 or t-last_alive>31000:
            continue
        if any(x["reason"] is not None or x["row"]["connection"]!=active for x in history):
            continue
        sides={x["row"]["source_position_side"] for x in history}
        coins={x["row"]["symbol"] for x in history}
        if len(sides)==1 and len(coins)>=2:
            yield t,1 if sides=={"Buy"} else -1,sorted(coins)


def interrupted(idx,s,first,last):
    return any(first<u<=last for u,_ in idx[1][s])


def top(idx,s,t,side):
    q=quote_asof(idx,s,t)
    if q["reason"]:
        return None,q["reason"]
    if any(t-q[k]<=START for k in ("exchange_age_ms","publish_age_ms")):
        return None,"preceding_enrollment"
    which="ask" if side>0 else "bid"
    return (D(q[which]),D(q[which+"_contracts"])),None


def basket(idx,t,side,products,cash,used,terminal):
    at=t+250
    out={"decision_ms":t,"side":side}
    def finish(status,**extra):
        return dict(out,status=status,**extra)
    if t%3600000==0 or t//3600000!=(at+600000)//3600000:
        return finish("funding_veto")
    orders=[dict(symbol=s,quantity=str(3*D(products[s]["contract_value"])),leverage=5) for s in SYMS]
    sides=dict.fromkeys(SYMS,side)
    for u in (t,at):
        if idx[2][1] is None or u>idx[2][1]:
            return finish("entry_unobservable" if terminal else "pending_entry_tape")
        prices={}
        for s in SYMS:
            quote,why=top(idx,s,u,side)
            if why or interrupted(idx,s,t,u):
                return finish("entry_book_veto",symbol=s,reason=why or "intervening_stream_break")
            prices[s],size=quote
            if size<3:
                return finish("entry_depth_veto",symbol=s)
        budget=reserve(orders,prices,sides,products,cash,used)
        if budget is None:
            return finish("budget_veto")
    out.update(modeled_entry_ms=at,prices={s:str(p) for s,p in prices.items()},budget=budget)
    opened=set(SYMS)
    legs={}
    for u in range(at+1000,at+600001,1000):
        if u>idx[2][1]:
            return finish("unresolved" if terminal else "pending_exit_tape",reason="right_edge",observed_legs=legs)
        for s in sorted(opened):
            quote,why=top(idx,s,u,-side)
            if why or interrupted(idx,s,u-1000,u):
                return finish("unresolved",symbol=s,barrier_ms=u,reason=why or "intervening_stream_break",observed_legs=legs)
            px,size=quote
            stop,target=levels(prices[s],D(products[s]["tick_size"]),side)
            if side*(px-stop)<=0:
                reason="stop"
            elif side*(px-target)>=0:
                px=target;reason="target"
            elif u==at+600000:
                reason="timeout"
            else:
                continue
            if size<3:
                return finish("unresolved",symbol=s,barrier_ms=u,reason="exit_depth",observed_legs=legs)
            qty=3*D(products[s]["contract_value"])
            turnover=qty*(px+prices[s]);gross=qty*side*(px-prices[s])
            legs[s]=dict(exit_ms=u,reason=reason,price=str(px),gross=float(gross),fee=float(turnover*FEE),
                         drag=float(turnover*DRAG),net=float(gross-turnover*(FEE+DRAG)))
            opened.remove(s)
        if not opened:
            break
    amounts={k:sum(r[k] for r in legs.values()) for k in ("gross","fee","drag","net")}
    return finish("settled",legs=legs,stress=amounts["gross"]-1.5*(amounts["fee"]+amounts["drag"]),**amounts)


def evaluate(bybit,delta):
    if (bybit.name,delta.name)!=(BRUN,DRUN):
        raise ValueError("Wrong registered run")
    protocol=(ROOT/"event_clock-protocol.md").read_bytes().replace(b"\r\n",b"\n")
    if sha256(protocol).hexdigest()!=VERS:
        raise ValueError("Protocol differs")
    b,d=[json.loads((path/"status.json").read_bytes()) for path in (bybit,delta)]
    if (b["source"],d["source"])!=(BYBIT,DELTA):
        raise ValueError("Wrong venues")
    all_bybit=list(rows(bybit,b,b["chunks"]))
    events,_,_,span=bybit_observations(all_bybit)
    events=[x for x in events if x["row"]["exchange_us"]>START*1000 and x["row"]["publish_us"]>START*1000]
    controls=[r for r in all_bybit if r["kind"]=="control"]
    dchunks=[c for c in d["chunks"] if int(c["file"].split(".")[0])+300000>START]
    idx=index_delta(r for r in rows(delta,d,dchunks) if r["received_ms"]>START)
    cash=CASH;used=D(0);next_free=0;suspended=False;counts=Counter();decisions=[]
    products=json.loads(PRODUCTS.read_bytes())["products"]
    for t,side,coins in proposals(events,controls):
        counts["coherent_groups"]+=1
        if suspended or t<next_free:
            counts["suspended" if suspended else "cooldown"]+=1
            continue
        next_free=t+600000
        terminal=bool(d["terminal"]) or (idx[2][1] is not None and idx[2][1]>=END+600250)
        r=basket(idx,t,side,products,cash,used,terminal)
        r["trigger_coins"]=coins;counts[r["status"]]+=1;decisions.append(r)
        if r["status"] in ("unresolved","pending_exit_tape","pending_entry_tape"):
            suspended=True
        if r["status"]=="settled":
            next_free=max(next_free,max(z["exit_ms"] for z in r["legs"].values()))
            used+=sum(max(D(0),-D(str(z["net"]))) for z in r["legs"].values())
            cash+=D(str(r["net"]))
    settled=[r for r in decisions if r["status"]=="settled"]
    enrolled=[dict(local_seq=x["row"]["observation_seq"],receipt_ms=x["row"]["received_ms"],
                   event_ms=x["row"]["exchange_us"]//1000,publish_ms=x["row"]["publish_us"]//1000,symbol=x["row"]["symbol"],
                   side=x["row"]["source_position_side"],issue=x["reason"])
              for x in events if START<x["row"]["received_ms"]<=END]
    return dict(protocol_sha256=VERS,code_sha256=sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                helpers_sha256={p.name:sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                                for p in (PRODUCTS,ROOT/"liquidation_joint.py",ROOT/"basket_replay.py")},
                enrollment_ms=START,end_ms=END,bybit_sealed_through=span[1],delta_sealed_through=idx[2][1],
                bybit_run=bybit.name,delta_run=delta.name,
                market_hashes={p:{c["file"]:c["sha256"] for c in cs} for p,cs in (("bybit",b["chunks"]),("delta",dchunks))},
                enrolled_events=len(enrolled),enrolled_items=enrolled,
                counts=counts,decisions=decisions,settled=len(settled),win_rate=sum(r["net"]>0 for r in settled)/len(settled) if settled else None,
                resolved_totals={k:sum(r[k] for r in settled) for k in ("gross","fee","drag","net","stress")} if settled else None,
                actual_fills=0,orders=0)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("bybit",type=Path);p.add_argument("delta",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    result=evaluate(args.bybit,args.delta)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(result["enrolled_events"],dict(result["counts"]),result["settled"],result["win_rate"])
