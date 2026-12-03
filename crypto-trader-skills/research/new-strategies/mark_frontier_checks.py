"""Independently replay observed UTC seconds from raw prefixes and reconcile the interrupted capture."""
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor
from pathlib import Path
import gzip
import json
import sys

from aligned_pair import INTERRUPT
from aligned_pair_checks import provider_bounds
from mark_book_window_checks import read_chunks
from mark_convergence import PRODUCTS, ROOT, SYMBOLS, snapshot
from mark_convergence_checks import robust
from mark_frontier import HISTORICAL,SPEC,Tape,enterable,load_short
from seasonal_room import save

PARTIAL=1796305500


def digest(raw):return sha256(raw).hexdigest()


class Oracle:
    def __init__(self,tape,marks):
        self.run=tape["run"]
        self.controls=[r for r in tape["books_and_controls"] if r["kind"]=="control"]
        self.raw={k:{s:[r for r in rs if r["kind"]==k and r["symbol"]==s] for s in SYMBOLS}
                  for k,rs in (("mark",marks),("book",tape["books_and_controls"]))}
        self.probes=self.run.get("probes")
        if self.probes is None:
            self.probes={n+"_"+q:p[q] for n,p in self.run["phases"].items() for q in ("before","after")}

    def clock(self,t):
        finished=[(p["finish"][0],name,p) for name,p in self.probes.items() if p["finish"][0]<t*10**9]
        if not finished:return None,None
        _,name,p=max(finished)
        try:return name,provider_bounds(p,self.run["start"],t,True)
        except (AssertionError,ValueError,KeyError):return name,None

    def second(self,t):
        name,bounds=self.clock(t)
        out=dict(t=t,probe=name,clock=bounds is not None,books=False,marks=False,code=None,room=None)
        if bounds is None:return out
        low,hi=bounds;possible=floor(t*1000-low);definite=ceil(t*1000-hi)-2
        stream_controls=[r for r in self.controls if r["received_ms"]<=possible]
        all_options={}
        for name,channel in (("book","ob_l1"),("mark","mark_price")):
            key=name+"s";market={};ok=sum(r["event"]=="connection_open" for r in stream_controls)==1
            names={("MARK:" if name=="mark" else "")+s for s in SYMBOLS}
            ok&=any(r["event"]=="subscribed" and r["received_ms"]<=definite and
                    any(c["name"]==channel and set(c["symbols"])==names for c in r["channels"]) for r in stream_controls)
            interrupts=INTERRUPT if name=="book" else {"connection_end","subscription_error"}
            ok&=not any(r["event"] in interrupts or r["event"]=="invalid_market_message" and r.get("channel")==channel for r in stream_controls)
            for s in SYMBOLS:
                # Deliberately scan the entire prefix, including all historic regressions.
                seen=[r for r in self.raw[name][s] if r["received_ms"]<=possible]
                ix=next((i for i in range(len(seen)-1,-1,-1) if seen[i]["received_ms"]<=definite),None)
                choices=seen[ix:] if ix is not None else []
                ok&=bool(choices)
                ok&=not any(a["publish_us"]>b["publish_us"] or name=="book" and a["exchange_us"]>b["exchange_us"]
                            for a,b in zip(seen,seen[1:]))
                for r in choices:
                    ok&=0<=t*10**6-r["exchange_us"]<=3_000_000
                    ok&=r["publish_us"]<=1000*(r["received_ms"]+low)
                    if name=="mark":
                        ok&=r["exchange_us"]==r["publish_us"] and t*1000-r["received_ms"]-low<=3000 and D(r["price"])>0
                    else:ok&=r["exchange_us"]<=r["publish_us"] and 0<D(r["bid"])<D(r["ask"]) and min(D(r["bid_contracts"]),D(r["ask_contracts"]))>=3
                market[s]=choices
            out[key]=bool(ok);all_options[name]=market
        if out["books"] and out["marks"]:
            signs,_,room=robust(all_options["book"],all_options["mark"])
            if room is not None:out.update(code="".join("L" if signs[s]>0 else "S" for s in SYMBOLS),room=str(room))
        return out


def match(a,b):
    for key in ("t","probe","clock","books","marks","code"):assert a[key]==b[key],(a["t"],key,a[key],b[key])
    assert (a["room"] is None)==(b["room"] is None)
    if a["room"] is not None:assert D(a["room"])==D(b["room"])


def fixtures():
    T=100_000;ms=T*1000;lo=Fraction(-1);hi=Fraction(2)
    ops=[dict(kind="control",event="connection_open",received_ms=ms-100,observation_seq=1),
         dict(kind="control",event="subscribed",received_ms=ms-90,observation_seq=2,channels=[
             dict(name="ob_l1",symbols=SYMBOLS),dict(name="mark_price",symbols=["MARK:"+s for s in SYMBOLS])])]
    probes={"start":[0,0],"probes":{}}
    meta=json.loads(PRODUCTS.read_bytes())["products"];count=0
    def compare(data,marks):
        base=dict(run=probes,products=meta,books_and_controls=data)
        indexed=Tape(base,marks);ref=Oracle(base,marks)
        indexed.clock=lambda t:("fixture",(float(lo),float(hi)))
        ref.clock=lambda t:("fixture",(lo,hi))
        a,b=indexed.second(T)[0],ref.second(T);match(a,b)
        return a
    # Last definitely past at ms−4, equal upper exclusion at ms−3; ms+1 is still possible.
    books=[];marks=[]
    for i,m in enumerate([ms-5,ms-4,ms-3,ms+1,ms+2]):
        for j,s in enumerate(SYMBOLS):
            row=dict(received_ms=m,exchange_us=(m-5)*1000,publish_us=(m-3)*1000,symbol=s,observation_seq=10+8*i+j)
            books.append(dict(row,kind="book",bid="99",ask="100",bid_contracts="3",ask_contracts="3"))
            marks.append(dict(row,kind="mark",exchange_us=row["publish_us"],price="103",observation_seq=14+8*i+j))
    r=compare(ops+books,marks);assert r["code"]=="LLLL" and D(r["room"])>0;count+=1
    for offset in (-4,-3,1,2):
        events=ops.copy();events[-1]=dict(events[-1],received_ms=ms+offset)
        r=compare(events+books,marks);assert r["books"]==(offset==-4);count+=1
        log=dict(kind="control",received_ms=ms+offset,observation_seq=100,event="book_gap")
        r=compare(ops+[log]+books,marks);assert r["books"]==(offset==2) and r["marks"];count+=1
    old=[dict(v,exchange_us=v["exchange_us"]-15000,publish_us=v["publish_us"]-15000) if i==4 else v for i,v in enumerate(books)]
    assert not compare(ops+old,marks)["books"];count+=1
    old_marks=[dict(v,exchange_us=v["exchange_us"]-15000,publish_us=v["publish_us"]-15000) if i==4 else v for i,v in enumerate(marks)]
    assert not compare(ops+books,old_marks)["marks"];count+=1
    bad=[dict(v,bid_contracts="2") if v["received_ms"]==ms+1 else v for v in books]
    assert not compare(ops+bad,marks)["books"];count+=1
    # A historical publication regression also survives a fresh, strictly later predecessor.
    past=[dict(books[0],observation_seq=0,received_ms=ms-50,publish_us=books[0]["publish_us"]+100)]
    assert not compare(ops+past+books,marks)["books"];count+=1
    lower=[dict(v,price="96") if v["received_ms"]==ms+1 else v for v in marks]
    ambiguous=compare(ops+books,lower)
    assert ambiguous["books"] and ambiguous["marks"] and ambiguous["code"] is None;count+=1
    gap=ops+[dict(kind="control",event="connection_end",observation_seq=99,received_ms=ms)]
    dead=compare(gap+books,marks);assert not dead["books"] and not dead["marks"];count+=1
    # A probe ending exactly at the UTC target cannot be substituted for the last
    # completed measurement. Once completed, a failed new probe invalidates the older one.
    source,_,_,_=load_short(HISTORICAL[1]);epoch=HISTORICAL[1]+35
    source.probes.append((epoch*10**9,"inconclusive",None));source.probes.sort()
    old,ok=source.clock(epoch);assert old=="entry" and ok is not None;count+=1
    latest,bounds=source.clock(epoch+1);assert latest=="inconclusive" and bounds is None;count+=1
    assert not enterable(3600-10,9000) and not enterable(3600-610,9000) and not enterable(500,1110) and enterable(500,1111)
    return count+4


def check_morning(slot,raw):
    tape,grid,end,src=load_short(slot);ref=Oracle(tape.tape,tape.marks)
    result=json.loads(gzip.decompress((ROOT/f"mark_frontier_{slot}.json.gz").read_bytes()))
    assert src==result["source"] and result["protocol"]==SPEC
    if raw:nraw=read_chunks(slot,tape.tape["recorder"],tape.tape,tape.marks)
    else:nraw=tape.tape["total_rows"]
    tally=Counter();rooms=[];runs=[]
    for t,saved in zip(grid,result["seconds"],strict=True):
        assert saved["t"]==t
        r=ref.second(t);match(saved,r)
        for k in ("clock","books","marks"):tally[k]+=r[k]
        tally["joint"]+=r["books"] and r["marks"];tally["consistent"]+=r["code"] is not None
        positive=r["room"] is not None and D(r["room"])>0
        if r["room"] is not None:rooms.append(r)
        if positive:
            if runs and runs[-1][-1]==t-1:runs[-1][-1]=t
            else:runs.append([t,t])
        time_ok=(t+610)<end and (t+10)%3600>0 and (t+10)//3600==(t+610)//3600
        tally["positive"]+=positive;tally["positive_and_schedule"]+=positive and time_ok;tally["schedule_and_funding"]+=time_ok
    assert dict(tally)==result["gates"] and runs==result["runs"]
    peak=max(rooms,key=lambda r:D(r["room"])) if rooms else None
    if peak:match(peak,result["best_signed_room"])
    if not tally["positive_and_schedule"]:assert result["trade"] is None
    print(slot,nraw,"raw records;",len(grid),"exact decision checks",dict(tally),flush=True)
    return nraw


def partial(raw):
    slot=PARTIAL
    def path(s):return ROOT/f"mark_convergence_{slot}_{s}"
    pause=json.loads(path("pause.json").read_bytes());w=json.loads(path("witness.json").read_bytes())
    packed=path("partial.jsonl.gz").read_bytes();assert digest(packed)==pause["sha256"]
    lines=gzip.decompress(packed).splitlines();rows=[json.loads(line) for line in lines]
    assert len(rows)==pause["rows"] and dict(Counter(r["kind"] for r in rows))==pause["kinds"]
    assert not pause["exit_observed"] and not pause["capture_complete"]
    assert [r["observation_seq"] for r in rows]==list(range(1,len(rows)+1))
    assert all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    assert rows[-1]["received_ms"]==pause["last_received_ms"]
    if raw:
        folder=Path("F:/Trade-research-scratch/quote-queue")/str(slot)
        assert digest((folder/"convergence-decision.json").read_bytes())==w["decision_file_sha256"]
        child,=folder.glob("run-*");recovered=[]
        for ch in pause["raw_chunks"]:
            blob=(child/ch["source_chunk"]).read_bytes();assert digest(blob)==ch["sha256"]
            source=gzip.decompress(blob) if ch["source_chunk"].endswith(".gz") else blob
            records=source.split(b"\n")[:-1];assert len(records)==ch["complete_rows"];recovered+=records
        assert [json.loads(r) for r in recovered]==rows
    run=dict(start=pause["start"],probes={"entry":pause["entry_clock"]})
    src=dict(run=run,products=json.loads(PRODUCTS.read_bytes())["products"],books_and_controls=[r for r in rows if r["kind"] in ("control","book")])
    marks=[r for r in rows if r["kind"]=="mark"];oracle=Oracle(src,marks);index=Tape(src,marks)
    # Replay the pre-entry witness using exactly its originally available raw packet prefix.
    prefix=rows[:w["prefix_end_seq"]];assert prefix[-1]["received_ms"]==w["prefix_end_ms"]
    short=dict(src,books_and_controls=[r for r in prefix if r["kind"] in ("control","book")])
    witnessed,_=snapshot(slot+35,"entry",short,[r for r in prefix if r["kind"]=="mark"])
    assert w["before_entry"] and w["decision"]==witnessed
    lo,hi=provider_bounds(pause["entry_clock"],run["start"],slot+45,True)
    assert Fraction(w["began"][0],10**9)+lo/1000>slot+35
    assert Fraction(w["completed"][0],10**9)+hi/1000<slot+45
    assert w["began"][0]<=w["completed"][0] and all(
        abs((v[0]-run["start"][0])-(v[1]-run["start"][1]))<=10_000_000 for v in (w["began"],w["completed"]))
    obs=[];uncovered=[];peak=None;ss=Counter()
    for t in range(slot+25,slot+646):
        _,bounds=oracle.clock(t)
        if bounds is None or floor(t*1000-bounds[0])>pause["last_received_ms"]:
            uncovered.append(t);continue
        r=oracle.second(t);match(r,index.second(t)[0]);obs.append(r)
        for k in ("books","marks"):ss[k]+=r[k]
        ss["joint"]+=r["books"] and r["marks"];ss["consistent"]+=r["code"] is not None
        if r["room"] is not None:
            if peak is None or D(r["room"])>D(peak["room"]):peak=r
        ss["positive"]+=r["room"] is not None and D(r["room"])>0
    assert uncovered and uncovered==list(range(uncovered[0],slot+646))
    assert w["decision"]["minimum_stress_room_usd"]==obs[10]["room"] and w["decision"]["code"]==obs[10]["code"]
    answer=dict(protocol=SPEC,status="interrupted_before_deadline",source_sha256=digest(packed),
                pause_sha256=digest(path("pause.json").read_bytes()),witness_sha256=digest(path("witness.json").read_bytes()),
                scheduled=621,observed=len(obs),uncovered=len(uncovered),uncovered_interval=[uncovered[0],uncovered[-1]],
                gates=dict(ss),best_signed_room=peak,witness_match=True,decision=obs[10],attempt=obs[20],
                exit_observed=False,account_pnl=None,orders=0,observed_seconds=obs)
    save(ROOT/f"mark_frontier_{slot}_partial.json.gz",answer)
    print("Partial",len(rows),"raw records;",len(obs),"covered",len(uncovered),"unknown",dict(ss),"peak",peak,flush=True)
    return answer


if __name__=="__main__":
    raw="--raw" in sys.argv
    print("Boundary fixtures passed",fixtures(),flush=True)
    for slot in HISTORICAL:check_morning(slot,raw)
    partial(raw)
