"""Audit strict times and market evidence, independently reconstruct the corrected economic test."""
from collections import Counter
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import median
import gzip,json,sys

from aligned_pair import CASH,ORDERS,reserve
from corrected_basis import STRESS,SYMBOLS,assess,context,display,levels,price_cap,selection
from corrected_basis_capture import PIN,ROOT,SCRATCH,SHARED,SLOTS,SPEC,filehash,runstate
from gap_attribution import points,states
from mark_frontier_forward_checks import pack


def digest(p):return sha256(p.read_bytes()).hexdigest()


def read(path):return json.loads(path.read_bytes())


def native(end_ms):
    run,=SHARED.glob("run-*"); status=read(run/"status.json");rows=[];manifest=[]
    for group in status["chunks"]:
        p=run/group["file"];body=p.read_bytes();raw=gzip.decompress(body)
        assert sha256(body).hexdigest()==group["sha256"] and sha256(raw).hexdigest()==group["uncompressed_sha256"]
        lines=raw.splitlines();assert len(lines)==group["rows"]
        rows.extend(json.loads(x) for x in lines)
        manifest.append(dict(file=p.name,compressed_sha256=group["sha256"],count=len(lines)))
        if rows[-1]["received_ms"]>=end_ms:break
    if not rows or rows[-1]["received_ms"]<end_ms:
        p,=run.glob("*.open.jsonl"); blob=p.read_bytes();lines=blob.split(b"\n")[:-1]
        raw=b"\n".join(lines)+b"\n"
        rows.extend(json.loads(x) for x in lines)
        manifest.append(dict(file=p.name,complete_prefix_sha256=sha256(raw).hexdigest(),count=len(lines)))
    assert rows[-1]["received_ms"]>=end_ms
    last=next(i for i,r in enumerate(rows) if r["received_ms"]>=end_ms)
    rows=rows[:last+1]
    assert all(r["observation_seq"]==i for i,r in enumerate(rows,1)) and all(a["received_ms"]<=b["received_ms"] for a,b in zip(rows,rows[1:]))
    return rows,manifest,status


def capture_evidence(slot):
    folder=SCRATCH/str(slot);reg=read(folder/"registration.json");run=runstate(slot)
    assert reg["protocol"]==PIN and reg["start"][0]<10**9*(slot-130)
    rows,manifest,status=native((slot+638)*1000)
    source=read(SHARED/"source.json")
    assert status["program_sha256"]==source["recorder"]==digest(SHARED/"five.mjs")
    meta=read(SHARED/"products.json")
    assert meta["sha256"]==digest(SHARED/"products.raw") and meta["finish"][0]<10**9*(slot-130)
    witness=read(folder/"decision.json");saved=read(folder/"saved.json")
    last=rows[witness["seq"]-1] if "seq" in witness else None
    if last:assert last["received_ms"]==witness["last_ms"]
    # Keep all native controls including complete five-asset subscription acknowledgements.
    wire=[r for r in rows if r["kind"]=="control" or r["kind"] in ("book","mark") and r["symbol"] in SYMBOLS]
    return dict(slot=slot,protocol=PIN,registration=reg,run=run,source=source,manifest=manifest,product_source=meta,
                native_last_seq=rows[-1]["observation_seq"],last_received_ms=rows[-1]["received_ms"],
                rows=wire,witness=witness,saved=saved,witness_file_sha256=digest(folder/"decision.json"),saved_file_sha256=digest(folder/"saved.json"))


def compare_inputs(feed,clocks):
    for t in clocks:
        independent=points(feed.tape,feed.oracle,t);computed=feed.points(t)
        for s in SYMBOLS:
            for key in ("quotes","marks"):
                assert independent[s].get(key,[])==computed[s].get(key,[]),(t,s,key)


def coverage(feed,slot):
    current=points(feed.tape,feed.oracle,slot+25)
    before=[feed.points(t) for t in range(slot-100,slot-44,5)]
    return {s:dict(baseline_books=sum(bool(p[s].get("quotes")) for p in before),
                   baseline_marks=sum(bool(p[s].get("marks")) for p in before),
                   baseline_joint=sum(bool(states(p[s])) for p in before),
                   current_book_reasons=current[s].get("book_reasons"),
                   current_mark_valid=current[s].get("mark_usable")) for s in SYMBOLS}


def independent(slot,t,feed):
    clock=lambda x:feed.points(x)
    signed={};rooms={};caps={};issues=[];book=[];change=[];closed=[]
    for s in SYMBOLS:
        baseline=[states(clock(u)[s]) for u in range(slot-100,slot-44,5)]
        med=[a for a in baseline if a]
        now=states(clock(t)[s])
        if len(med)<3:issues.append(s+"/baseline_missing")
        if not now:issues.append(s+"/current_missing")
        if len(med)<3 or not now:continue
        lo,hi=(median([fn(F(v[3])/F(v[2]) for v in g) for g in med]) for fn in (min,max))
        gaps=[(r*F(m)-F(p)) for _,_,m,p in now for r in (lo,hi)]
        if min(gaps)>0:d=1
        elif max(gaps)<0:d=-1
        else:issues.append(s+"/direction_ambiguous");continue
        signed[s]=d;qty=F(str(feed.tape.meta[s]["contract_value"]))*3;tick=D(str(feed.tape.meta[s]["tick_size"]))
        caps[s]=set();money=[]
        for bid,ask,m,p in now:
            cap=price_cap(d,bid,ask,tick);caps[s].add(cap)
            if (ask/bid-1)>D(".003"):issues.append(s+"/spread")
            stop,target=levels(cap,tick,d)
            if m<=min(stop,target) or m>=max(stop,target):issues.append(s+"/bracket")
            for r in (lo,hi):
                terminal=r*F(m)-d*F(ask-bid)/2
                money.append(qty*(d*(terminal-F(cap))-F(1335,1000000)*(terminal+F(cap))))
        rooms[s]=min(money)
        if t!=slot+25:continue
        observations=[(u,states(clock(u)[s])) for u in range(t-15,t-4)]
        past=next((v for u,v in reversed(observations) if v),None)
        if not past:issues.append(s+"/prior_missing");continue
        if any(d*(r*F(m)-F(p))<=0 for _,_,m,p in past for r in (lo,hi)):issues.append(s+"/prior_direction")
        shift=[d*qty*F(c[3]-b[3]) for b,c in product(past,now)]
        book.append(min(shift))
        change.append(max(qty*hi*F(abs(c[2]-b[2])) for b,c in product(past,now)))
        closed.append(min(qty*d*(F(c[3]-b[3])-r*F(c[2]-b[2])) for b,c,r in product(past,now,(lo,hi))))
    if len(rooms)==4:
        if sum(rooms.values())<=0:issues.append("cost_hurdle")
        if any(reserve(ORDERS,dict(zip(SYMBOLS,vals)),signed,feed.tape.meta,CASH,D(0)) is None for vals in product(*(caps[s] for s in SYMBOLS))):issues.append("reserve")
    if len(book)==4:
        if sum(book)<=0:issues.append("book_move")
        if sum(closed)<=0:issues.append("gap_closure")
        if sum(book)<=sum(change):issues.append("mark_dominates")
    return set(issues),sum(rooms.values()) if len(rooms)==4 else None


def endpoints(entry,exit_,code,meta):
    result={}
    for arm,cs in (("candidate",code),("reverse",code.translate(str.maketrans("LS","SL"))),("long","LLLL")):
        sides={s:1 if c=="L" else -1 for s,c in zip(SYMBOLS,cs)}
        vals={};caps={};veto=False;unpriced=False
        for s,d in sides.items():
            opp=states(entry[s]);tick=D(meta[s]["tick_size"]);q=3*D(meta[s]["contract_value"])
            caps[s]=set()
            for bid,ask,m,p in opp:
                cap=price_cap(d,bid,ask,tick);stop,target=levels(cap,tick,d);caps[s].add(cap)
                veto|=not min(stop,target)<m<max(stop,target) or ask-bid>D(".003")*bid
            if not exit_[s].get("quotes"):unpriced=True;continue
            val=[]
            for (bid,ask,m,p),(lastbid,lastask,seq) in product(opp,exit_[s]["quotes"]):
                opened=ask if d>0 else bid;ended=D(lastbid if d>0 else lastask)
                gross=q*d*(ended-opened);turn=q*(opened+ended)
                val.append((gross,gross-D(".00089")*turn,gross-STRESS*turn))
            vals[s]=val
        veto|=any(reserve(ORDERS,dict(zip(SYMBOLS,ps)),sides,meta,CASH,D(0)) is None for ps in product(*(caps[s] for s in SYMBOLS)))
        if veto:result[arm]={"status":"cap_or_risk_veto"}
        elif unpriced:result[arm]={"status":"exit_unobserved"}
        else:
            result[arm]=dict(status="public_quote_endpoint",**{k:[str(sum(op(x[i] for x in v) for v in vals.values())) for op in (min,max)] for i,k in enumerate(("gross","base_net","stress_net"))})
    return result


def run(slot,recover,independent_full,recheck_raw=False):
    assert slot in SLOTS and filehash(SPEC)==PIN
    path=ROOT/f"corrected_basis_{slot}_public.json.gz"
    if recover and not path.exists():pack(path,capture_evidence(slot))
    src=json.loads(gzip.decompress(path.read_bytes()))
    if recheck_raw:
        replay=capture_evidence(slot)
        # A five-minute file may have been open when first captured and later sealed.
        # The exact event/receipt prefix remains the same in both native states.
        for key in ("registration","run","rows","product_source","native_last_seq","last_received_ms",
                    "witness","saved","witness_file_sha256","saved_file_sha256"):
            assert src[key]==replay[key],key
    feed=context(src["rows"],src["run"],src["product_source"]["products"])
    clocks=set(range(slot-100,slot-44,5))|set(range(slot+10,slot+21))|{slot+25,slot+35,slot+635}
    if independent_full:compare_inputs(feed,sorted(clocks))
    d=assess(slot,feed);entry=assess(slot,feed,slot+35)
    for t in sorted(clocks):
        bounds=feed.oracle.clock(t)[1]
        if bounds is not None:
            assert F(src["last_received_ms"])+bounds[0]>t*1000,("uncaptured decision suffix",t)
    for state in (d,entry):
        issues,room=independent(slot,state["t"],feed);assert issues==set(state["reasons"]),(issues,state)
        assert (display(room) if room is not None else None)==state["room"]
    w=src["witness"];timely=False;matches=False;complete=False
    if "seq" in w:
        reduced=[r for r in src["rows"] if r["observation_seq"]<=w["seq"]]
        old=context(reduced,src["run"],src["product_source"]["products"])
        assert w["decision"]==assess(slot,old)
        matches=w["decision"]==d
        b,a=feed.oracle.clock(slot+25)[1],feed.oracle.clock(slot+35)[1];begin,end=w["begin"],src["saved"]["saved"]
        if b and a:
            ref=src["run"]["start"];mono=all(abs((z[0]-ref[0])-(z[1]-ref[1]))<=10**7 for z in (begin,end))
            timely=mono and begin[1]<=end[1] and F(begin[0],10**9)+b[0]/1000>slot+25 and F(end[0],10**9)+a[1]/1000<slot+35
            complete=F(w["last_ms"])+b[0]>(slot+25)*1000
    offer=bool(d["pass_all"] and timely and complete and matches)
    admitted=offer and entry["pass_all"] and entry["code"]==d["code"]
    exit_=feed.points(slot+635)
    arms=endpoints(feed.points(slot+35),exit_,d["code"],feed.tape.meta) if admitted else None
    out=dict(slot=slot,protocol=PIN,source_sha256=digest(path),decision=d,entry=entry,
             availability=coverage(feed,slot),exit_quote_coins=[s for s in SYMBOLS if exit_[s].get("quotes")],live_timely=bool(timely),
             live_complete=bool(complete),live_replayed=matches,offer=offer,admitted=admitted,arms=arms,orders=0,account_pnl=None)
    pack(ROOT/f"corrected_basis_{slot}_results.json.gz",out)
    print(slot,"witness",timely,complete,matches,"decision",d["reasons"],"entry",entry["reasons"],"admitted",admitted,"arms",arms)


def fixtures():
    from types import SimpleNamespace
    from corrected_basis import assess
    from native_reactivation import META
    meta=json.loads(gzip.decompress(META.read_bytes()))["demo_products"]
    p=dict(zip(SYMBOLS,map(D,("40000","1500","90","0.8"))));slot=100000
    class Synthetic:
        tape=SimpleNamespace(meta=meta)
        mode="normal"
        def points(self,t):
            z={}
            for s in SYMBOLS:
                tick=D(meta[s]["tick_size"])
                scale=D("1") if t<slot else D(".986") if t<=slot+20 else D(".990")
                if self.mode=="persistent":scale=D(".990")
                if self.mode=="mark_only":scale=D(1) if t<slot else D(".986")
                fair=p[s]*(D(".996") if self.mode=="mark_only" and t>slot+20 else D(1))
                mid=(p[s]*scale/tick).to_integral_value()*tick
                width=tick if self.mode!="wide" or s!=SYMBOLS[0] or t<slot else mid*D(".004")
                z[s]=dict(quotes=[[str(mid-width),str(mid+width),t]],marks=[[str(fair),t]])
            return z
    f=Synthetic()
    for mode in ("normal","persistent","mark_only","wide"):
        f.mode=mode;r=assess(slot,f);other,rr=independent(slot,slot+25,f);assert other==set(r["reasons"])
        if mode=="normal":
            assert r["pass_all"] and r["code"]=="LLLL" and D(r["room"])>0
            matched=endpoints(f.points(slot+35),f.points(slot+635),r["code"],meta)
            assert matched["candidate"]["status"]=="public_quote_endpoint" and D(matched["candidate"]["base_net"][0])<0
        elif mode=="persistent":assert r["code"] is None and not r["pass_all"]
        elif mode=="mark_only":assert "book_move" in r["reasons"] and "mark_dominates" in r["reasons"]
        else:assert "BTCUSD/spread" in r["reasons"]
    print("Positive and adverse-cost endpoint, persistent-basis, mark-only and wide-spread fixtures verified")


if __name__=="__main__":
    if sys.argv[1]=="--fixtures":fixtures()
    else:run(int(sys.argv[1]),"--seal" in sys.argv,"--full" in sys.argv,"--raw" in sys.argv)
