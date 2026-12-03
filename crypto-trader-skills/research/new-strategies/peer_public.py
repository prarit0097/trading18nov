"""Measure passive price support separately from subsequent returns."""
from collections import Counter,defaultdict
from decimal import Decimal as D,ROUND_FLOOR
from statistics import median
import gzip
import json

from peer_public_capture import ROOT,PACK,PROTO,digest
from passive_replay import outcome


def dec(x):return D(str(x))


def cash(p,q,size):
    gross=size*(q-p);fee=size*(p+q)*D(".00059");drag=size*q*D(".0003")
    return dict(gross=float(gross),fee=float(fee),drag=float(drag),net=float(gross-fee-drag),
                stress=float(gross-D("1.5")*(fee+drag)))


def data():
    payload=json.loads(gzip.decompress(PACK.read_bytes()));index=defaultdict(dict)
    assert payload["protocol"]==PROTO
    for r in payload["observations"]:
        tape=index[r["symbol"],r["resolution"]]
        for v in r["rows"]:
            b=dict(zip(("time","open","high","low","close","volume"),v))
            if v[0] in tape:assert tape[v[0]]==b
            tape[v[0]]=b
    return payload,index


def score(e,obs,pr):
    t=e["entry"];s=e["symbol"];p=pr[s];tick=dec(p["tick_size"]);size=3*dec(p["contract_value"])
    assert p["contract_type"]=="perpetual_futures" and p["notional_type"]=="vanilla" and p["quoting_asset"]==p["settling_asset"]=="USD"
    assert dict(BTCUSD=D(".003"),ETHUSD=D(".03"),SOLUSD=D(3),XRPUSD=D(3))[s]==size
    ref=obs["MARK:"+s,"1m"].get(t-120);bar=obs[s,"1m"].get(t);end=obs[s,"1m"].get(t+600)
    record=dict(entry=t,symbol=s,original=e["original"],period=e["block"],demo_reference_active=e["reference_volume"]>0)
    record["demo_net"]=e["gross"]-e["fee"]-e["drag"] if e["original"]=="closed" else None
    mark=obs["MARK:"+s,"1m"]
    if t in mark and t+600 in mark:record["mark"]=cash(dec(mark[t]["open"]),dec(mark[t+600]["open"]),size)
    if bar and bar["volume"]>0 and end and end["volume"]>0:
        record["active_move"]=cash(dec(bar["open"]),dec(end["open"]),size)
    if not ref:
        record["status"]="missing_reference";return record
    ratio=dec(e["entry_price"])/dec(e["reference"])
    limit=(dec(ref["close"])*ratio/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
    assert 0<ratio<1 and limit>0
    record.update(limit=float(limit),distance_bp=float(10000*(1-ratio)))
    if s in ("BTCUSD","ETHUSD"):
        five=obs[s,"5s"]
        bars=[five[u] for u in range(t,t+60,5) if u in five]
        traded=[q for q in bars if q["volume"]>0]
        below=[q for q in traded if dec(q["low"])<=limit-tick]
        whole=[q for q in traded if dec(q["high"])<=limit-tick and q["volume"]>=3]
        record["five_second"]=dict(rows=len(bars),active=len(traded),low_below=bool(below),entire_block_below_three=bool(whole),
            later_subbar_above=bool(below and any(q["time"]>below[0]["time"] and dec(q["high"])>limit for q in traded)))
    if not bar:status="missing_entry"
    elif bar["volume"]>0 and dec(bar["open"])<=limit:status="opening_crossed"
    elif bar["volume"]<3:status="insufficient_volume"
    elif dec(bar["low"])>limit-tick:status="no_tick_through"
    else:status="penetrated"
    record["status"]=status
    if status!="penetrated":return record
    if "active_move" in record:
        discount=size*(dec(bar["open"])-limit)
        observed=cash(limit,dec(end["open"]),size)
        assert abs(observed["gross"]-record["active_move"]["gross"]-float(discount))<1e-8
        record.update(conditional_endpoint=observed,discount_gross=float(discount))
    result=outcome(obs[s,"1m"],t,1,float(limit),float(tick))
    if result:
        exit_price,exit_time,why=result
        record.update(bracket=cash(limit,dec(exit_price),size),exit_time=exit_time,exit_reason=why,exit_price=exit_price)
    return record


def summary(events):
    states=Counter(e["status"] for e in events)
    out=dict(n=len(events),status=states,zero_volume_demo_reference=sum(not e["demo_reference_active"] for e in events),
             demo_closed_net=sum(e["demo_net"] for e in events if e["demo_net"] is not None) if any(e["demo_net"] is not None for e in events) else None,
             median_distance_bp=median(e["distance_bp"] for e in events if "distance_bp" in e))
    for k in ("mark","active_move","bracket","conditional_endpoint"):
        vv=[e[k] for e in events if k in e]
        out[k]=dict(n=len(vv),wins=sum(v["net"]>0 for v in vv),**{m:sum(v[m] for v in vv) if vv else None for m in ("gross","fee","drag","net","stress")})
    ev=[e for e in events if "discount_gross" in e]
    out["conditional_decomposition"]=dict(n=len(ev),gross_entry_discount=sum(e["discount_gross"] for e in ev) if ev else None,
        gross_future_move=sum(e["active_move"]["gross"] for e in ev) if ev else None,net_future_move=sum(e["active_move"]["net"] for e in ev) if ev else None)
    sb=[e for e in events if "five_second" in e]
    out["five_second"]=dict(eligible=len(sb),available=sum(e["five_second"]["rows"]>0 for e in sb),
        full=sum(e["five_second"]["rows"]==12 for e in sb),with_trades=sum(e["five_second"]["active"]>0 for e in sb),
        tick_below=sum(e["five_second"]["low_below"] for e in sb),
        entire_active_block_below=sum(e["five_second"]["entire_block_below_three"] for e in sb),
        subsequently_traded_above=sum(e["five_second"]["later_subbar_above"] for e in sb))
    return out


def main():
    payload,tapes=data()
    events=[score(e,tapes,payload["products"]) for e in payload["events"]]
    groups=defaultdict(list)
    for e in events:
        groups[e["original"]+"/"+e["period"]].append(e);groups[e["original"]+"/all"].append(e)
    sums={k:summary(v) for k,v in groups.items()}
    result=dict(input_sha256=digest(PACK.read_bytes()),groups=sums,events=events,orders=0)
    (ROOT/"peer_public_results.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    for k,v in sums.items():
        print(k,v["n"],v["status"],v["demo_closed_net"],v["mark"]["net"],v["active_move"]["net"],v["bracket"]["net"],v["conditional_decomposition"],v["five_second"])


if __name__=="__main__":main()
