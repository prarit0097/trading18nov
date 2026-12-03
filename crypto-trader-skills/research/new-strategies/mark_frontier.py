"""Causal, indexed per-second analysis of the registered, sealed public market recordings."""
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import product
from pathlib import Path
import gzip
import json
import sys

from aligned_pair import calibrated, phase, scenarios, CASH, ORDERS, reserve
from mark_convergence import FORWARD,HISTORICAL,PRODUCTS,ROOT,STRESS,SYMBOLS,jsonzip,mark_quotes,paths
from seasonal_room import save

SPEC="d54e93d089d3ea20161cd8cc7932a7aa7ba7bf9f715214a02e4588b5f5102a36"
NY=1796307900
ARMS=("candidate","reverse","always_long")


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


class Stream:
    def __init__(self,rows,book):
        self.rows=rows
        self.times=[r["received_ms"] for r in rows]
        assert all(a<=b for a,b in zip(self.times,self.times[1:]))
        self.regression=next((i for i in range(1,len(rows)) if rows[i]["publish_us"]<rows[i-1]["publish_us"]
                           or (book and rows[i]["exchange_us"]<rows[i-1]["exchange_us"])),None)
        self.book=book

    def relevant(self,t,lo,hi):
        clock=t*1000;times=self.times
        if self.book:
            # Match phase()'s subtraction order at a floating-point endpoint.
            right=bisect_right(times,0,key=lambda ms:(ms-clock)+lo)
            certain=bisect_left(times,0,key=lambda ms:(ms+1-clock)+hi)
        else:
            right=bisect_right(times,clock-lo)
            certain=bisect_left(times,clock-hi,key=lambda ms:ms+1)
        first=max(0,min(certain,right)-1)
        rows=self.rows[first:right]
        reg=self.regression
        if reg is not None and reg<right:
            rows=self.rows[reg-1:min(first,reg+1)]+rows
        return rows


class Tape:
    def __init__(self,tape,marks):
        self.tape=tape; self.marks=marks
        self.rows=tape["books_and_controls"];self.meta=tape["products"]
        self.controls=[r for r in self.rows if r["kind"]=="control"]
        self.streams={(book,s):Stream([r for r in data if r["kind"]==kind and r["symbol"]==s],book)
                      for book,kind,data in ((True,"book",self.rows),(False,"mark",marks)) for s in SYMBOLS}
        self.by_id={r["observation_seq"]:r for r in self.rows}
        run=tape["run"];self.ref=run["start"]
        probes=run.get("probes")
        if probes is None:
            probes={stage+"_"+place:q[place] for stage,q in run["phases"].items() for place in ("before","after")}
        self.probes=[]
        for name,p in probes.items():
            if p.get("finish") is None:
                # Missing/errored NY probes carry no timestamps. Decline from the scheduled start.
                assert str(name).isdigit()
                self.probes.append(((int(name)-12)*10**9,str(name),None))
            else:
                assert p["begin"][0]<=p["finish"][0] and p["begin"][1]<=p["finish"][1]
                self.probes.append((p["finish"][0],str(name),p))
        self.probes.sort()

    def clock(self,t):
        eligible=[r for r in self.probes if r[0]<t*10**9]
        if not eligible:return None,None
        _,name,p=eligible[-1]
        bounds=None if p is None else calibrated(p,self.ref,t,True)["range_ms"]
        return name,bounds

    def evidence(self,t,full=False):
        name,bounds=self.clock(t)
        if bounds is None:return name,None,phase(t,[],None),None
        if full:
            rows=self.rows;marks=self.marks
        else:
            rows=self.controls+[r for s in SYMBOLS for r in self.streams[True,s].relevant(t,*bounds)]
            marks=[r for s in SYMBOLS for r in self.streams[False,s].relevant(t,*bounds)]
        b=phase(t,rows,bounds);m=mark_quotes(t,marks,self.controls,bounds)
        for x in b.get("symbols",{}).values():
            for side in ("ask","bid"):
                x[side+"_values"]=sorted({self.by_id[i][side] for i in x["sequences"]},key=D)
        return name,bounds,b,m

    def second(self,t,full=False):
        probe,bounds,book,marks=self.evidence(t,full)
        row=dict(t=t,probe=probe,clock=bounds is not None,books=book["usable"],marks=marks is not None,
                 code=None,room=None)
        if book["usable"] and marks:
            sides=[];total=D(0)
            for s in SYMBOLS:
                signs=set();worst=None;units=3*D(str(self.meta[s]["contract_value"]))
                for i,m in product(book["symbols"][s]["sequences"],marks[s]):
                    r=self.by_id[i];bid=D(r["bid"]);ask=D(r["ask"]);p=D(str(m["price"]))
                    side=(p>(bid+ask)/2)-(p<(bid+ask)/2);signs.add(side)
                    a=ask if side>0 else bid;b=p-side*(ask-bid)/2
                    amount=units*(side*(b-a)-STRESS*(a+b))
                    worst=amount if worst is None else min(worst,amount)
                if len(signs)!=1 or 0 in signs:break
                sides.append("L" if 1 in signs else "S");total+=worst
            if len(sides)==len(SYMBOLS):row.update(code="".join(sides),room=str(total))
        return row,book


def load_short(slot):
    books,marks=paths(slot);b=jsonzip(books);m=jsonzip(marks)
    assert b["run"]["slot"]==slot and m["chunk_hashes"]==[v["sha256"] for v in b["recorder"]["chunks"]]
    assert b["recorder"]["terminal"]
    provenance=dict(books_sha256=digest(books),marks_sha256=digest(marks),recorder_sha256=b["recorder"]["program_sha256"],
                    chunk_sha256=m["chunk_hashes"],terminal=b["recorder"]["terminal"])
    planned_end=slot+(645 if slot==HISTORICAL[0] else 655)
    return Tape(b,m["marks"]),range(slot+25,slot+646),planned_end,provenance


def load_ny():
    import r6_ny_native as c
    from r6_ny_native_audit import observation
    c.checked();state=c.read_state();assert state["terminal"],"NY recording is still open"
    data,manifest=observation()
    provenance=dict(registration_sha256=digest(c.REG),terminal=state["terminal"],recorder_sha256=c.RECORDER,
                    checkpoint_sha256=digest(c.path("checkpoint.json")))
    if not manifest or not state.get("capture_start"):
        return None,range(c.FIRST,c.CLOCKS[-1]+1),c.END,provenance
    provenance.update(chunk_sha256=[v["sha256"] for v in manifest["chunks"]],product_sha256=digest(PRODUCTS))
    run=dict(start=state["capture_start"],probes={str(t):state["probes"].get(str(t),{}) for t in c.TARGETS})
    books=dict(run=run,books_and_controls=[r for r in data if r["kind"] in ("book","control")],
               products=json.loads(PRODUCTS.read_bytes())["products"])
    return Tape(books,[r for r in data if r["kind"]=="mark"]),range(c.FIRST,c.CLOCKS[-1]+1),c.END,provenance


def enterable(t,end):
    entry=t+10;exit_=t+610
    return entry%3600!=0 and entry//3600==exit_//3600 and exit_<end


def risk(book,meta,code):
    if not book["usable"]:return None
    sides={s:1 if c=="L" else -1 for s,c in zip(SYMBOLS,code)}
    options=[book["symbols"][s][("ask" if sides[s]>0 else "bid")+"_values"] for s in SYMBOLS]
    checks=[reserve(ORDERS,dict(zip(SYMBOLS,map(D,p))),sides,meta,CASH,D(0)) for p in product(*options)]
    return bool(checks) and all(r is not None for r in checks)


def score(slot):
    assert sha256((ROOT/"mark_frontier_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    tape,times,end,source=load_ny() if slot==NY else load_short(slot)
    counts=Counter();runs=[];rows=[];first=None;peak=None
    for t in times:
        row=tape.second(t)[0] if tape else dict(t=t,probe=None,clock=False,books=False,marks=False,code=None,room=None)
        rows.append(row)
        positive=row["room"] is not None and D(row["room"])>0
        for key,test in (("clock",row["clock"]),("books",row["books"]),("marks",row["marks"]),("joint",row["books"] and row["marks"]),
                         ("consistent",row["code"] is not None),("positive",positive),("schedule_and_funding",enterable(t,end)),
                         ("positive_and_schedule",positive and enterable(t,end))):
            counts[key]+=int(test)
        if row["room"] is not None and (peak is None or D(row["room"])>D(peak["room"])):peak=row
        if positive:
            if runs and runs[-1][1]==t-1:runs[-1][1]=t
            else:runs.append([t,t])
            if first is None and enterable(t,end):first=row
    trade=None
    if first is not None:
        t=first["t"];at,book=tape.second(t+10);_,_,last,_=tape.evidence(t+610)
        valid=at["code"]==first["code"] and at["room"] is not None and D(at["room"])>0
        signed=first["code"]
        possible=risk(book,tape.meta,signed) if valid else None
        label=dict(status="signal",directions=dict(zip(SYMBOLS,[1 if c=="L" else -1 for c in signed]))) if valid else None
        result=scenarios(book,last,tape.meta,label) if valid else {}
        trade=dict(signal=first,attempt=at,attempt_matches=valid,risk_pass=possible,exit_t=t+610,exit_book_usable=last["usable"],
                   outcomes={k:result.get(k) for k in ARMS})
    report=dict(slot=slot,protocol=SPEC,source=source,scheduled=len(rows),period=[times[0],times[-1]],nominal_end=end,
                gates=dict(counts),runs=runs,best_signed_room=peak,trade=trade,seconds=rows,orders=0,account_pnl=None)
    save(ROOT/f"mark_frontier_{slot}.json.gz",report)
    print(slot,dict(counts),"best",peak and peak["room"],"first",first and first["t"],flush=True)
    return report


if __name__=="__main__":
    for arg in sys.argv[1:]:score(int(arg))
