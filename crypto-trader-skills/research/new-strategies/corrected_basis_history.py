"""Historical transfer on native trade/mark minutes; exact announced UTC grid, zero-spread proxy."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
from statistics import median
import gzip,json

from aligned_pair import CASH,ORDERS,reserve
from corrected_basis import STRESS,SYMBOLS,levels,price_cap
from corrected_basis_capture import ROOT,filehash
from mark_frontier_forward_checks import pack
from native_reactivation import DAYS,META,day0,dictionary,source_files

PIN="68009b1ce10ba8cd5d04861cfda0c9490c3b816af8de2ca074354562812a6641"
BASE=D(".00089")


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def minute(bars,s,t,field):
    a=bars[s].get(t);b=bars["MARK:"+s].get(t)
    if a is None or b is None or D(str(a[5]))<3:return None
    trade,mark=D(str(a[field])),D(str(b[field]))
    return (trade,mark) if min(trade,mark)>0 else None


def reference(t,bars):
    ratio={};sides={};start={};end={};problems=[]
    for s in SYMBOLS:
        history=[minute(bars,s,t-60*i,4) for i in range(16,4,-1)]
        valid=[p/m for v in history if v for p,m in [v]]
        a=minute(bars,s,t-180,4);b=minute(bars,s,t-120,4)
        if len(valid)<3 or a is None or b is None:
            problems.append(s+"/insufficient_active_inputs");continue
        r=ratio[s]=median(valid)
        start[s],end[s]=a,b
        previous=r*a[1]-a[0];current=r*b[1]-b[0]
        if previous*current<=0:problems.append(s+"/direction");continue
        sides[s]=1 if current>0 else -1
    return ratio,sides,start,end,problems


def assess_room(points,ratio,sides,meta,cash=CASH,loss=D(0)):
    caps={};room=D(0);problems=[]
    for s,sgn in sides.items():
        p,m=points[s];tick=D(meta[s]["tick_size"]);qty=3*D(meta[s]["contract_value"])
        if p%tick:
            problems.append(s+"/off_tick");continue
        cap=caps[s]=price_cap(sgn,p,p,tick);stop,target=levels(cap,tick,sgn)
        if not min(stop,target)<m<max(stop,target):problems.append(s+"/bracket")
        fair=m*ratio[s]
        room+=qty*(sgn*(fair-cap)-STRESS*(fair+cap))
    if len(caps)!=4:return None,caps,problems
    if reserve(ORDERS,caps,sides,meta,cash,loss) is None:problems.append("reserve")
    return room,caps,problems


def evaluate(t,bars,meta):
    ratio,side,a,b,issues=reference(t,bars);r=dict(t=t)
    if any("inputs" in i for i in issues):return dict(r,status="missing_active_inputs")
    if issues:return dict(r,status="inconsistent_or_flat_direction")
    r["code"]="".join("L" if side[s]>0 else "S" for s in SYMBOLS)
    q={s:3*D(meta[s]["contract_value"]) for s in SYMBOLS}
    move=sum(q[s]*side[s]*(b[s][0]-a[s][0]) for s in SYMBOLS)
    marks=sum(q[s]*ratio[s]*abs(b[s][1]-a[s][1]) for s in SYMBOLS)
    narrowing=move-sum(q[s]*side[s]*ratio[s]*(b[s][1]-a[s][1]) for s in SYMBOLS)
    if move<=0 or narrowing<=0 or move<=marks:return dict(r,status="no_trade_led_narrowing")
    room,_,errors=assess_room(b,ratio,side,meta)
    r.update(decision_room=str(room) if room is not None else None,decision_issues=errors)
    if errors or room<=0:return dict(r,status="decision_cap_risk_or_cost")
    opening={s:minute(bars,s,t,1) for s in SYMBOLS}
    if any(x is None for x in opening.values()):return dict(r,status="entry_volume_or_mark_unknown")
    if any(side[s]*(ratio[s]*m-p)<=0 for s,(p,m) in opening.items()):return dict(r,status="entry_direction")
    room,caps,errors=assess_room(opening,ratio,side,meta)
    if errors or room<=0:return dict(r,status="entry_cap_risk_or_cost",entry_issues=errors)
    exit_={s:bars[s].get(t+600) for s in SYMBOLS}
    priced=all(x is not None and x[5]>=3 and x[1]>0 for x in exit_.values())
    arms={}
    for name,d in (("candidate",side),("reverse",{s:-side[s] for s in SYMBOLS}),("long",dict.fromkeys(SYMBOLS,1))):
        _,caps,errors=assess_room(opening,ratio,d,meta)
        arm={"caps":{s:str(v) for s,v in caps.items()},"signs":d,"status":"risk_veto" if errors else "unknown_exit"}
        if not errors and priced:
            ex={s:D(str(x[1])) for s,x in exit_.items()}
            gross=sum(q[s]*d[s]*(ex[s]-caps[s]) for s in SYMBOLS)
            turn=sum(q[s]*(ex[s]+caps[s]) for s in SYMBOLS)
            arm.update(status="priced_print",gross=str(gross),base_net=str(gross-BASE*turn),stress_net=str(gross-STRESS*turn))
        arms[name]=arm
    return dict(r,status="entered_print_proxy",arms=arms)


def summarize(rows,meta):
    events=[r for r in rows if r["status"]=="entered_print_proxy"]
    standalone={};accounts={}
    for arm in ("candidate","reverse","long"):
        matched=[r["arms"][arm] for r in events if r["arms"][arm]["status"]=="priced_print"]
        standalone[arm]=dict(n=len(matched),wins=sum(D(z["base_net"])>0 for z in matched),
                             **{k:str(sum(D(z[k]) for z in matched)) if matched else None for k in ("gross","base_net","stress_net")})
        cash=CASH;daily=defaultdict(D);peak=cash;draw=D(0);n=0;unknown=False
        for r in events:
            z=r["arms"][arm];day=(r["t"]+19800)//86400
            prices={s:D(v) for s,v in z["caps"].items()}
            if z["status"]=="risk_veto" or reserve(ORDERS,prices,z["signs"],meta,cash,max(D(0),-daily[day])) is None:continue
            if z["status"]!="priced_print":unknown=True;break
            net=D(z["base_net"]);n+=1;cash+=net;daily[day]+=net;peak=max(peak,cash);draw=max(draw,peak-cash)
        accounts[arm]=dict(n=n,known_change=str(cash-CASH),terminal_net=None if unknown else str(cash-CASH),known_drawdown=str(draw))
    return dict(standalone=standalone,accounts=accounts)


def run():
    assert filehash(ROOT/"corrected_basis_history_protocol.md")==PIN
    meta=read(META)["demo_products"];out={}
    for block in DAYS:
        files=source_files(block);raw=[p for f in files for p in read(f)]
        bars=dictionary(raw);first=day0(block)
        times=range(first+35*60,first+10*86400,3600)
        rows=[evaluate(t,bars,meta) for t in times]
        out[block]=dict(clock_count=len(rows),sources={f.name:sha256(f.read_bytes()).hexdigest() for f in files},
                        counts=dict(Counter(r["status"] for r in rows)),rows=rows,**summarize(rows,meta))
        print(block,out[block]["counts"],out[block]["standalone"]["candidate"])
    pack(ROOT/"corrected_basis_history_results.json.gz",dict(protocol=PIN,blocks=out,orders=0))


if __name__=="__main__":run()
