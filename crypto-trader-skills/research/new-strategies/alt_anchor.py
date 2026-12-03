"""Test a BTC spot/perpetual-confirmed lead on a fixed four-altcoin portfolio."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from alt_anchor_capture import BLOCKS,COINS,NAMES,PACK,PROTOCOL,ROOT,btc,freeze,grid
from basket_replay import CASH,DRAG,FEE,levels,reserve
from crypto_skills.delta_plan import plan_batch
from residual_minute import leg

CORE=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def date(ts):
    return datetime.fromtimestamp(ts,timezone.utc).date().isoformat()


def lag(t,tapes,anchor,products):
    stats={};direction=1 if anchor>0 else -1
    for s in COINS:
        series=tapes["MARK:"+s]
        source=[series.get(t-1200+i*60) for i in range(15)]
        if any(row is None for row in source):return "missing_alt_mark_window",None
        begin=source[0]["open"];end=source[-1]["close"];r=end/begin-1
        units=3*float(products[s]["contract_value"])
        stats[s]=dict(local_return=r,entry_feature=end,notional=end*units,expected=direction*(anchor-r)*units*end)
    gross=sum(v["expected"] for v in stats.values());hurdle=.00267*sum(v["notional"] for v in stats.values())
    fields=dict(coins=stats,expected=gross,cost=hurdle,side=direction)
    return ("signal" if gross>hurdle else "catchup_below_stress"),fields


def margin_comparison(t,tapes,side,products):
    prices={}
    for s in (*COINS,"BTCUSD"):
        q=tapes["MARK:"+s].get(t-60)
        if q is None:return None
        prices[s]=D(str(q["close"]))
    out={}
    for name,coins in (("alt",COINS),("btc",CORE)):
        orders=[dict(symbol=s,quantity=str(3*D(products[s]["contract_value"])),leverage=5) for s in coins]
        direction=dict.fromkeys(coins,side)
        result=reserve(orders,prices,direction,products,CASH,D(0))
        total=D(0)
        for q in orders:
            s=q["symbol"];stop,target=levels(prices[s],D(products[s]["tick_size"]),side)
            qty=D(q["quantity"]);fee=max(D(".001"),D(products[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
            total+=prices[s]*qty/5+(prices[s]+max(stop,target))*qty*fee
        if result:assert abs(float(total)-result["margin"])<1e-9
        out[name]=dict(margin=float(total),within_margin=total<=CASH*D(".8"),full_reserve_pass=result is not None)
    return out


def planner(t,tapes,side,products,cash,loss):
    markets=[];prices={};ds=dict.fromkeys(COINS,side)
    for s in COINS:
        v=tapes[s].get(t-60)
        if not v or v["volume"]<=0:return "inactive_planning_minute",None
        mid=D(str(v["close"]));volume=D(str(v["volume"]))*mid*D(products[s]["contract_value"]);prices[s]=mid
        ticker=dict(product_id=products[s]["id"],timestamp=t*1000000,turnover_usd=volume,
                    quotes=dict(best_bid=mid*(1-DRAG),best_ask=mid*(1+DRAG)))
        markets.append((products[s],ticker,dict(side=side)))
    proposed=plan_batch(markets,t,cash,loss,contracts=3)
    if proposed["status"]!="planned":return "planning_veto",None
    orders=proposed["entries"];assert len(orders)==4 and {v["symbol"] for v in orders}==set(COINS)
    padded={q["symbol"]:max(prices[q["symbol"]],D(q["limit"])) for q in orders}
    if reserve(orders,padded,ds,products,cash,loss) is None:return "lagged_reserve_veto",None
    return "planned",orders


def outcome(t,tapes,sgn,products):
    legs={};complete=True
    for s in COINS:
        q=leg(t,tapes[s],tapes["MARK:"+s],sgn,products[s],True)
        if q["status"]=="modeled" and tapes[s][q["exit_evidence_clock"]]["volume"]<3:
            q=dict(status="less_than_three_exit_minute_contracts",clock=q["exit_evidence_clock"])
        legs[s]=q;complete=complete and q["status"]=="modeled"
    if not complete:return dict(legs=legs,net=None,stress=None)
    gross,fee,drag=[sum(q[k] for q in legs.values()) for k in ("gross","fee","drag")]
    return dict(legs=legs,gross=gross,fee=fee,drag=drag,net=gross-fee-drag,stress=gross-1.5*(fee+drag))


def trial(t,series,side,products,cash,loss):
    why,p=planner(t,series,side,products,cash,loss)
    if p is None:return dict(status=why)
    if any(t not in series[s] or series[s][t]["volume"]<3 for s in COINS):return dict(status="insufficient_entry_minute")
    px={s:D(str(series[s][t]["open"])) for s in COINS};sides=dict.fromkeys(COINS,side)
    ok=reserve(p,px,sides,products,cash,loss)
    if ok is None:return dict(status="opening_reserve_veto")
    values={k:outcome(t,series,d,products) for k,d in (("candidate",side),("long",1),("mirror",-side))}
    return dict(status="modeled" if values["candidate"]["net"] is not None else "unresolved_exit",models=values,reserve=ok)


def stats(rows,field):
    usable=[r[field]["models"] for r in rows if r[field]["status"]=="modeled"]
    sums={k:sum(v["candidate"][k] for v in usable) if usable else None for k in ("gross","fee","drag","net","stress")}
    paired={}
    for k in ("long","mirror"):
        matched=[q for q in usable if q[k]["net"] is not None]
        paired[k]=dict(n=len(matched),candidate=sum(x["candidate"]["net"] for x in matched) if matched else None,
                       control=sum(x[k]["net"] for x in matched) if matched else None)
    return dict(counts=Counter(r[field]["status"] for r in rows),modeled=len(usable),wins=sum(x["candidate"]["net"]>0 for x in usable),
                totals=sums,paired=paired)


def index_tapes(period):
    series={s:{} for s in NAMES}
    for dep in period["delta"]:
        dist=series[dep["symbol"]]
        for row in dep["rows"]:
            b=dict(zip(("time","open","high","low","close","volume"),row)); t=row[0]
            if t in dist:assert dist[t]==b
            dist[t]=b
    return series


def evaluate(name,raw,products):
    series=index_tapes(raw)
    anchor={k:{int(t):row for t,row in vv.items()} for k,vv in raw["external"].items()}
    counts=Counter();candidates=[];cash=CASH;peak=cash;dd=D(0);loss=defaultdict(D);suspended=False
    for t in grid(*BLOCKS[name]):
        counts["clocks"]+=1
        reason,r,delta=btc(anchor["spot"],anchor["perp"],t);counts[reason]+=1
        if reason!="confirmed":continue
        why,features=lag(t,series,r,products);counts[why]+=1
        if why!="signal":continue
        side=features["side"];day=date(t+19800);comp=margin_comparison(t,series,side,products)
        mark={}
        for k,d in (("candidate",side),("long",1),("mirror",-side)):
            net=0
            for s in COINS:
                a,b=(series["MARK:"+s].get(stamp) for stamp in (t,t+600))
                if a is None or b is None:net=None;break
                q=3*float(products[s]["contract_value"]);p,x=a["open"],b["open"]
                net+=q*(d*(x-p)-.00089*(x+p))
            mark[k]=net
        independent=trial(t,series,side,products,CASH,D(0))
        if suspended:actual=dict(status="suspended")
        else:
            actual=independent if cash==CASH and not loss[day] else trial(t,series,side,products,cash,loss[day])
            if actual["status"]=="unresolved_exit":suspended=True
            elif actual["status"]=="modeled":
                m=actual["models"]["candidate"];cash+=D(str(m["net"]));peak=max(cash,peak);dd=max(dd,peak-cash)
                for v in m["legs"].values():loss[date(v["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(v["net"])))
        candidates.append(dict(t=t,btc_returns=delta,confirmed=r,catch_up=features,margin_comparison=comp,mark=mark,standalone=independent,account=actual))
    mark={}
    for key in ("candidate","long","mirror"):
        values=[r["mark"][key] for r in candidates if r["mark"][key] is not None]
        mark[key]=dict(n=len(values),wins=sum(x>0 for x in values),net=sum(values) if values else None)
    margin=Counter()
    for e in candidates:
        pair=e["margin_comparison"]
        if pair is None:margin["unavailable"]+=1;continue
        margin["paired"]+=1
        for k in ("alt","btc"):margin[k+"_within_margin"]+=pair[k]["within_margin"];margin[k+"_reserve_pass"]+=pair[k]["full_reserve_pass"]
        if pair["alt"]["within_margin"] and not pair["btc"]["within_margin"]:margin["alt_only_within_margin"]+=1
    account=stats(candidates,"account");account.update(terminal_net=None if suspended else float(cash-CASH),
        observed_close_drawdown=float(dd) if account["modeled"] else None,terminal_drawdown=None if suspended else float(dd))
    return dict(counts=counts,account=account,standalone=stats(candidates,"standalone"),marks=mark,margin=margin,events=candidates)


def run():
    freeze();buf=PACK.read_bytes();cap=json.loads(gzip.decompress(buf));meta=(ROOT/"rotation_five_receipts.json").read_bytes()
    assert cap["protocol"]==PROTOCOL and cap["product_sha256"]==sha256(meta).hexdigest()
    prod=json.loads(meta)["current_products"]
    out=dict(protocol=PROTOCOL,data_sha256=sha256(buf).hexdigest(),blocks={},orders=0)
    for name,b in cap["periods"].items():
        z=evaluate(name,b,prod);out["blocks"][name]=z;print(name,{k:v for k,v in z.items() if k!="events"})
    (ROOT/"alt_anchor_results.json").write_text(json.dumps(out,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":run()
