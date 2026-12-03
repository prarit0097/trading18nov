"""Two finite native print-to-quote experiments, using a shared read-only stream."""
from datetime import datetime, timezone
from decimal import Decimal as D
from itertools import combinations
from collections import Counter
import argparse, gzip, os, time

from aligned_pair import calibrated
from aligned_pair_capture import stamp,probe
from lead_roster_socket import F
from mark_convergence_capture import load_prefix
from roster_books import FIVE,ROOT,blob,budget,fee,phase,read,sha,terms,DRAG
from roster_books_ioc import inspect,marks_at
from roster_books_replay import markout
from roster_sign_capacity_checks import allowed

SPEC="b5342967850553b75958a6de443ffe298bf21e3107fa0a4472fa99fb64dc3b08"
TIMES=[int(datetime(2026,12,3,17,m,15,tzinfo=timezone.utc).timestamp()) for m in (27,39)]
LOCAL=F.parent/"paid-price-dec03"


def write(path,data):
    with path.open("xb") as h:
        h.write(blob(data));h.flush();os.fsync(h.fileno())


def wait(t):
    while time.time()<t:
        if (F/"STOP").exists():raise InterruptedError("Shared recorder stopped")
        time.sleep(min(.15,t-time.time()))


def threshold(trades,direction):
    qty=D(0)
    for x in sorted(trades,key=lambda a:D(a["price"]),reverse=direction==1):
        qty+=D(x["contracts"])
        if qty>=3:return D(x["price"])
    return None


def target(rows,t,offset,s,d):
    if not offset:return None
    lo,hi=offset
    old=(t-120)*1000
    events=[r for r in rows if r["kind"]=="control" and r["received_ms"]+lo<=t*1000]
    acks=[r for r in events if r["event"]=="subscribed" and r["received_ms"]+hi+1<old and any(
          c["name"]=="trades" and set(c["symbols"])==set(FIVE) for c in r["channels"])]
    if not acks:return None
    ack=acks[-1]
    if any(r["observation_seq"]>ack["observation_seq"] and (
           r["event"] in ("connection_open","connection_end","subscription_error") or
           r["event"]=="invalid_market_message" and r.get("channel")=="trades" and r.get("symbol") in (None,s)) for r in events):return None
    groups=[]
    for start,end in ((t-120,t-50),(t-50,t-5)):
        samples=[r for r in rows if r["kind"]=="trade" and r["symbol"]==s and
                 r["connection"]==ack["connection"] and r["aggressor"]==("buy" if d==1 else "sell") and
                 start*1_000_000<r["exchange_us"]<=end*1_000_000 and r["exchange_us"]<=r["publish_us"]<t*1_000_000 and
                 r["publish_us"]/1000<=r["received_ms"]+lo and start*1000<r["received_ms"]+lo and r["received_ms"]+1+hi<=end*1000]
        price=threshold(samples,d)
        if price is None:return None
        groups.append(price)
    return min(groups) if d==1 else max(groups)


def net_room(target_price,d,cap,book,s,p):
    if cap is None or target_price is None:return None
    worst=max(D(q["ask"])-D(q["bid"]) for q in book["books"])
    exit_price=target_price-d*worst
    return terms(s,p)*(d*(exit_price-cap)-D("1.5")*(fee(p[s])+DRAG)*(exit_price+cap))


def plan(snapshot,p,prices,prior=None,original=None):
    legs={};opts=[]
    for s in FIVE:
        choice=[]
        for d in (-1,1):
            v=prices[s][str(d)]
            caps=allowed(d,[prior or snapshot,snapshot],dict(p[s],symbol=s))
            room=net_room(D(v) if v is not None else None,d,caps,snapshot["books"][s],s,p)
            if room is not None:choice.append((room,d,caps))
        if original:
            choice=[x for x in choice if original["sides"].get(s)==x[1]]
        choice.sort(reverse=True)
        if choice and (len(choice)==1 or choice[0][0]!=choice[1][0]):
            room,d,cap=choice[0]
            legs[s]=dict(room=str(room),side=d,cap=str(cap))
    for r in combinations(sorted(legs),4):
        if original and set(r)!=set(original["sides"]):continue
        if sum(D(legs[s]["room"])>0 for s in r)<3:continue
        room=sum(D(legs[s]["room"]) for s in r)
        if room<=0:continue
        side={s:legs[s]["side"] for s in r}
        books={s:{"books":[dict(bid=legs[s]["cap"],ask=legs[s]["cap"])]} for s in r}
        reserved=budget(r,side,books,p)
        if reserved:opts.append(dict(roster=list(r),sides=side,room=str(room),risk=reserved))
    opts.sort(key=lambda x:(-D(x["room"]),x["roster"]))
    return dict(legs=legs,selected=opts[0] if opts else None)


def observe(t):
    folder=LOCAL/str(t);folder.mkdir(parents=True,exist_ok=True)
    meta=read(F/"products.json")["products"]
    ref=read(F/"source.json")["reference"]
    assert time.time()<t-12
    write(folder/"registration.json",dict(registered=stamp(),protocol=SPEC,code=sha((ROOT/"paid_price.py").read_bytes()),t=t))
    frames={};prices=None;selection=None
    for stage,u in (("decision",t),("entry",t+10),("exit",t+610)):
        # A single predecision calibration can also be used ten seconds later.
        if stage!="entry":
            wait(u-10);timer=probe()
        bounds=calibrated(timer,ref,u,True)["range_ms"]
        wait(u+1.1)
        rows=load_prefix(F)
        if bounds and rows[-1]["received_ms"]+bounds[0]<=u*1000:bounds=None
        snapshot=dict(books=phase(u,rows,bounds),marks=marks_at(u,rows,bounds));frames[stage]=snapshot
        rec=dict(time=u,stage=stage,offset_ms=bounds,probe=timer,n=len(rows),snapshot=snapshot)
        if stage=="decision":
            prices={s:{str(d):str(v) if (v:=target(rows,t,bounds,s,d)) is not None else None for d in (-1,1)} for s in FIVE}
            rec["targets"]=prices;rec["plan"]=plan(snapshot,meta,prices);selection=rec["plan"]["selected"]
        elif stage=="entry":
            sealed=read(folder/"decision-seal.json")["saved"]
            timely=bool(bounds and sealed[0]/1e9+bounds[1]/1000<u and abs((sealed[0]-ref[0])-(sealed[1]-ref[1]))<=10_000_000)
            rec["timely"]=timely
            rec["plan"]=plan(snapshot,meta,prices,frames["decision"],selection) if timely and selection else None
            selection=rec["plan"]["selected"] if rec["plan"] else None
        else:
            rec["paths"]={}
            if selection:
                sides=selection["sides"]
                for name,vector in (("candidate",sides),("reverse",{s:-v for s,v in sides.items()}),("long",dict.fromkeys(sides,1))):
                    rec["paths"][name]=markout(list(sides),vector,frames["entry"]["books"],snapshot["books"],meta)
        write(folder/f"{stage}.json",rec)
        write(folder/f"{stage}-seal.json",dict(saved=stamp(),sha256=sha((folder/f"{stage}.json").read_bytes())))
    print(t,"terminal",flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("slot",type=int,choices=TIMES)
    assert sha((ROOT/"paid_price_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==SPEC
    observe(ap.parse_args().slot)
