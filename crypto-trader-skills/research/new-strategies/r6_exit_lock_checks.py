"""Reconstruct portfolio thresholds, bracket precedence, delayed execution and both cash paths."""
from collections import Counter,defaultdict
from decimal import Decimal as D, ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256

from btc_print_check_replay import match
from r6_session_transport import MARKET,NATIVE_PACK,OUT,ROOT,SYMBOLS,load,signals
from r6_session_transport_checks import simulation,matched

FEE=D(".00059");DRAG=D(".00030");START=D("136.80")


def reprice(t,side,raw,meta,fallback):
    idx={s:D(str(raw[s][t][1])) for s in SYMBOLS}
    q={s:3*D(meta[s]["contract_value"]) for s in SYMBOLS}
    floor=sum(idx[s]*q[s] for s in SYMBOLS)*(FEE+DRAG)
    thresholds={}
    for s in SYMBOLS:
        tick=D(meta[s]["tick_size"]);d=side[s]
        def ticked(x,up):return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
        thresholds[s]=sorted((ticked(idx[s]*(1-d*D(".01")),d<0),ticked(idx[s]*(1+d*D(".02")),d>0)))
    def numbers(exits):
        legs={}
        for s in SYMBOLS:
            p=exits[s];gross=q[s]*side[s]*(p-idx[s]);turnover=q[s]*(p+idx[s])
            legs[s]=dict(gross=gross,fee=FEE*turnover,drag=DRAG*turnover,net=gross-(FEE+DRAG)*turnover)
        return legs
    trigger=None;deadline=t+600;exit_at=None;reason="ordinary_deadline_or_bracket"
    for k in range(1,10):
        close=t+60*k
        marks={s:raw["MARK:"+s].get(close-60) for s in SYMBOLS}
        if any(r is None for r in marks.values()):reason="mark_path_unknown";break
        hit=any(D(str(r[3]))<=thresholds[s][0] or D(str(r[2]))>=thresholds[s][1] for s,r in marks.items())
        if hit:reason="ordinary_bracket";break
        if trigger is not None:
            assert close==trigger["known_after"]+60
            exit_at=close;reason="early_exit";break
        if close+60<deadline:
            net=sum(r["net"] for r in numbers({s:D(str(v[4])) for s,v in marks.items()}).values())
            if net>floor:trigger=dict(known_after=close,threshold=float(floor),estimated_net=float(net))
    details={}
    if reason=="early_exit":
        moment={s:raw[s].get(exit_at) for s in SYMBOLS}
        if any(not r or r[5]<3 for r in moment.values()):return "early_exit_price_unknown",trigger,None
        ticks={s:D(str(r[1])) for s,r in moment.items()};legs=numbers(ticks)
        for s,r in legs.items():details[s]=dict(**r,exit_evidence_clock=exit_at,entry=idx[s],exit=ticks[s])
    elif reason=="mark_path_unknown":return reason,trigger,None
    else:
        if any(result!="modeled" for result,r in fallback.values()):return reason,trigger,None
        for s,(_,r) in fallback.items():details[s]={field:D(str(r[field])) for field in ("gross","fee","drag","net","entry","exit","exit_evidence_clock")}
    totals={k:sum(x[k] for x in details.values()) for k in ("gross","fee","drag","net")}
    totals["stress"]=totals["gross"]-D("1.5")*(totals["fee"]+totals["drag"])
    return reason,trigger,dict(totals=totals,legs=details)


def one(events,raw,meta,saved,walk):
    money=peak=START;loss=defaultdict(D);dd=D(0);active_until=0;suspended=False;statuses=Counter();reasons=Counter()
    closed={};activations=0
    for event,record in zip(events,saved["rows"],strict=True):
        t=event["t"];sides=event["sides"];model=None
        if walk and suspended:state="suspended"
        elif walk and t<active_until:state="overlap"
        else:
            state,base=simulation(t,sides,raw,meta,money if walk else START,loss[(t+19800)//86400] if walk else D(0))
            if base is not None:
                why,trigger,model=reprice(t,sides,raw,meta,base);reasons[why]+=1
                assert why==record["reason"];saved_trigger=record.get("trigger")
                if trigger:
                    activations+=1;assert trigger["known_after"]==saved_trigger["known_after"]
                    for field in ("threshold","estimated_net"):match(trigger[field],saved_trigger[field])
                else:assert saved_trigger is None
                state="unknown_exit" if model is None else "settled"
        assert state==record["status"];statuses[state]+=1
        if state=="unknown_exit":suspended=True
        if model:
            for s,r in model["legs"].items():
                actual=record["model"]["legs"][s]
                for k in ("entry","exit","net","exit_evidence_clock"):match(actual[k],float(r[k]))
            for k,v in model["totals"].items():match(float(v),record["model"][k])
            closed[t]=model["totals"]
            if walk:
                # Accumulate independently computed numbers, then use original recorded precision for future admissions.
                money+=D(str(record["model"]["net"]));peak=max(peak,money);dd=max(dd,peak-money)
                active_until=max(int(r["exit_evidence_clock"]) for r in model["legs"].values())
                for s,r in model["legs"].items():
                    loss[(int(r["exit_evidence_clock"])+19800)//86400]+=max(D(0),-D(str(record["model"]["legs"][s]["net"])))
    stat=saved["summary"]
    assert stat["statuses"]==statuses and stat["reasons"]==reasons and stat["activations"]==activations and stat["settled"]==len(closed)
    assert stat["wins"]==sum(x["net"]>0 for x in closed.values())
    for k in ("gross","drag","fee","stress","net"):match(stat[k],float(sum(x[k] for x in closed.values())) if closed else None)
    if walk:
        match(stat["terminal_net"],None if suspended else float(money-START));match(stat["terminal_dd"],None if suspended else float(dd))
    return {t:float(m["net"]) for t,m in closed.items()}


def main():
    out=load(ROOT/"r6_exit_lock_results.json.gz");baseline=load(OUT);pack=load(MARKET);native=load(NATIVE_PACK);events=signals()
    assert out["original_sha256"]==sha256(OUT.read_bytes()).hexdigest()
    assert out["protocol_sha256"]==sha256((ROOT/"r6_exit_lock_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    test=defaultdict(dict);prod=defaultdict(dict)
    for q in pack["production"]:prod[q["symbol"]].update((r[0],r) for r in q["rows"])
    for day in native["dates"].values():
        for k,rows in day["minute"].items():test[k].update((r[0],r) for r in rows)
    for venue,meta,tape in (("demo",native["products"],test),("production",pack["production_products"],prod)):
        for kind in ("standalone","chronological"):
            saved=out["venues"][venue][kind];actual=one(events,tape,meta,saved,kind=="chronological")
            old={e["t"]:r["model"]["net"] for e,r in zip(events,baseline["venues"][venue]["policies"]["candidate"][kind]) if r["status"]=="settled"}
            matched(actual,old,saved["paired"])
            if kind=="standalone":
                for period,allowed in (("first_week",{e["t"] for e in events if e["day"]<"2026-11-26"}),
                                       ("second_week",{e["t"] for e in events if e["day"]>="2026-11-26"})):
                    matched({t:v for t,v in actual.items() if t in allowed},{t:v for t,v in old.items() if t in allowed},saved[period]["paired"])
            print(venue,kind,saved["summary"]["activations"],"triggers",len(actual),"resolved",saved["summary"]["wins"],"wins",saved["summary"]["net"],"net")


if __name__=="__main__":main()
