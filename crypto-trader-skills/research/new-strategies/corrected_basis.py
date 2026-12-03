"""Estimate a contemporaneous venue basis, then test quote-led narrowing and executable cost."""
from bisect import bisect_left, bisect_right
from decimal import Decimal as D
from functools import lru_cache
from fractions import Fraction as F
from itertools import product
from math import ceil,floor
from statistics import median
import json

from aligned_pair import CASH,INTERRUPT,ORDERS,reserve
from corrected_basis_capture import SHARED
from gap_attribution import states
from ioc_pilot import levels,price_cap
from mark_frontier import STRESS,SYMBOLS,Tape
from mark_frontier_checks import Oracle


def selection(rows):
    market=[];marks=[]
    for r in rows:
        if r["kind"]=="control":
            if r["event"]=="subscribed":
                channels=[]
                for channel in r["channels"]:
                    tracked={("MARK:" if channel["name"]=="mark_price" else "")+s for s in SYMBOLS}
                    channels.append(dict(channel,symbols=[s for s in channel.get("symbols",[]) if s in tracked]))
                r=dict(r,channels=channels)
            market.append(r)
        elif r.get("symbol") in SYMBOLS:
            if r["kind"]=="book":market.append(r)
            if r["kind"]=="mark":marks.append(r)
    return market,marks


def context(rows,run,meta=None):
    if meta is None:meta=json.loads((SHARED/"products.json").read_bytes())["products"]
    market,marks=selection(rows)
    tape=Tape(dict(run=run,products=meta,books_and_controls=market),marks)
    oracle=Oracle(tape.tape,marks)
    return Feed(tape,oracle)


class Feed:
    def __init__(self,tape,oracle):
        self.tape=tape;self.oracle=oracle

    @lru_cache(maxsize=128)
    def points(self,t):
        _,bounds=self.oracle.clock(t)
        if not bounds:return {s:{} for s in SYMBOLS}
        low,high=bounds;possible=floor(t*1000-low);definite=ceil(t*1000-high)-2
        controls=[r for r in self.tape.controls if r["received_ms"]<=possible]
        out={s:{"quotes":[],"marks":[]} for s in SYMBOLS}
        for book,channel in ((True,"ob_l1"),(False,"mark_price")):
            names=set(SYMBOLS) if book else {"MARK:"+s for s in SYMBOLS}
            ack=any(r["event"]=="subscribed" and r["received_ms"]<=definite and any(
                c["name"]==channel and set(c["symbols"])==names for c in r["channels"]) for r in controls)
            broken=any(r["event"] in (INTERRUPT if book else {"connection_end","subscription_error"}) or
                       r["event"]=="invalid_market_message" and r.get("channel")==channel for r in controls)
            if not ack or broken or sum(r["event"]=="connection_open" for r in controls)!=1:continue
            for s in SYMBOLS:
                stream=self.tape.streams[book,s]
                right=bisect_right(stream.times,possible);left=bisect_right(stream.times,definite)-1
                if left<0 or stream.regression is not None and stream.regression<right:continue
                options=stream.rows[left:right]
                if not all(0<=t*10**6-r["exchange_us"]<=3_000_000 and r["publish_us"]<=1000*(r["received_ms"]+low) for r in options):continue
                if book and all(r["exchange_us"]<=r["publish_us"] and D(0)<D(r["bid"])<D(r["ask"]) and
                                min(D(r["bid_contracts"]),D(r["ask_contracts"]))>=3 for r in options):
                    out[s]["quotes"]=[[r["bid"],r["ask"],r["observation_seq"]] for r in options]
                elif not book and all(r["publish_us"]==r["exchange_us"] and t*1000-r["received_ms"]-low<=3000 and D(r["price"])>0 for r in options):
                    out[s]["marks"]=[[r["price"],r["observation_seq"]] for r in options]
        return out


def assess(slot,feed,at=None):
    clock=slot+25 if at is None else at
    meta=feed.tape.meta; details={};caps={};side={};reasons=[]
    sum_book=sum_mark=sum_closure=sum_room=F(0)
    have_direction=have_motion=True
    now=feed.points(clock)
    for s in SYMBOLS:
        tables=[states(feed.points(v)[s]) for v in range(slot-100,slot-44,5)]
        tables=[a for a in tables if a]
        current=states(now[s])
        k=details[s]=dict(baseline_n=len(tables),current_pairs=len(current))
        if len(tables)<3 or not current:
            have_direction=have_motion=False
            if len(tables)<3:reasons.append(s+"/baseline_missing")
            if not current:reasons.append(s+"/current_missing")
            continue
        ratio=(median([min(F(mid)/F(m) for _,_,m,mid in a) for a in tables]),
               median([max(F(mid)/F(m) for _,_,m,mid in a) for a in tables]))
        k["ratio"]=[str(v) for v in ratio]
        signs={(v*F(m)>F(p))-(v*F(m)<F(p)) for (_,_,m,p),v in product(current,ratio)}
        if len(signs)!=1 or 0 in signs:
            reasons.append(s+"/direction_ambiguous");have_direction=have_motion=False;continue
        d,=signs;side[s]=d;k["side"]=d
        qty=3*D(str(meta[s]["contract_value"]));tick=D(str(meta[s]["tick_size"]))
        local=[];rooms=[];prices=[]
        for (bid,ask,mark,mid),z in product(current,ratio):
            cap=price_cap(d,bid,ask,tick);sl,tp=levels(cap,tick,d)
            if ask-bid>D(".003")*bid:local.append("spread")
            if not min(sl,tp)<mark<max(sl,tp):local.append("bracket")
            target=z*F(mark)-d*F(ask-bid)/2
            prices.append(cap);rooms.append(F(qty)*(d*(target-F(cap))-F(STRESS)*(target+F(cap))))
        for why in sorted(set(local)):reasons.append(s+"/"+why)
        caps[s]=sorted(set(prices));sum_room+=min(rooms);k["room"]=display(min(rooms))
        if at is not None:continue
        prior=None
        for other in range(clock-5,clock-16,-1):
            prev=states(feed.points(other)[s])
            if prev:prior=other;break
        if prior is None:reasons.append(s+"/prior_missing");have_motion=False;continue
        k["prior"]=prior
        quote=[];mark_change=[];closing=[]
        for (_,_,m0,p0),(_,_,m1,p1),z in product(prev,current,ratio):
            if d*(z*F(m0)-F(p0))<=0:local.append("prior_direction")
            quote.append(F(qty)*d*F(p1-p0))
            mark_change.append(F(qty)*z*F(abs(m1-m0)))
            closing.append(F(qty)*d*(F(p1-p0)-z*F(m1-m0)))
        if "prior_direction" in local:reasons.append(s+"/prior_direction")
        sum_book+=min(quote);sum_mark+=max(mark_change);sum_closure+=min(closing)
    if have_direction:
        if sum_room<=0:reasons.append("cost_hurdle")
        passes=all(reserve(ORDERS,dict(zip(SYMBOLS,ps)),side,meta,CASH,D(0)) is not None
                   for ps in product(*(caps[s] for s in SYMBOLS)))
        if not passes:reasons.append("reserve")
    if at is None and have_motion:
        if sum_book<=0:reasons.append("book_move")
        if sum_closure<=0:reasons.append("gap_closure")
        if sum_book<=sum_mark:reasons.append("mark_dominates")
    motion=at is None and have_motion
    return dict(t=clock,pass_all=not reasons,details=details,reasons=reasons,
                code="".join("L" if side[s]>0 else "S" for s in SYMBOLS) if have_direction else None,
                room=display(sum_room) if have_direction else None,
                book_move=display(sum_book) if motion else None,mark_max=display(sum_mark) if motion else None,
                gap_closure=display(sum_closure) if motion else None)


def display(v):
    return str(D(v.numerator)/D(v.denominator))
