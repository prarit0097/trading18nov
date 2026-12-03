"""Independent, read-only replay of the registered mark-minus-book convergence rule."""
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from fractions import Fraction
from itertools import product
from pathlib import Path
import gzip
import json
import sys

from aligned_pair_checks import COINS, provider_bounds
from quote_queue_checks import compare_money

ROOT=Path(__file__).resolve().parent
DESIGN="9b8b59ff3e4ce34d3061adc22a8ce427932984a7afa7dcb26906f106337107a4"
PAST=(1796276100,1796277900,1796278800,1796279700)
FUTURE=(1796305500,1796306700)
Q=dict(zip(COINS,(D(".003"),D(".03"),D(3),D(3))))
HALF=D(".5")
STRESS=D(".001335")


def packed(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def choose(slot, tapes, marks):
    base=tapes["run"];parts=base.get("probes") or {k:q["before"] for k,q in base["phases"].items()}
    controls=[r for r in tapes["books_and_controls"] if r["kind"]=="control"]
    series={}
    for coin in COINS:
        series["book",coin]=[r for r in tapes["books_and_controls"] if r["kind"]=="book" and r["symbol"]==coin]
        series["mark",coin]=[r for r in marks if r["symbol"]==coin]
    receipts={key:[q["received_ms"] for q in grp] for key,grp in series.items()}

    def snap(offset):
        instant=slot+offset;phase="exit" if offset>600 else "entry"
        try: low,hi=provider_bounds(parts[phase],base["start"],instant,True)
        except (AssertionError,KeyError,ValueError):return {},{},False,False
        cut=instant*1000
        history=[q for q in controls if q["received_ms"]<=cut-low]
        verdict={};data={}
        for kind,tag in (("book","ob_l1"),("mark","mark_price")):
            ok=sum(q["event"]=="connection_open" for q in history)==1
            symbols=set(COINS) if kind=="book" else {"MARK:"+s for s in COINS}
            ok &= any(r["event"]=="subscribed" and r["received_ms"]+1<cut-hi and any(
                item["name"]==tag and set(item["symbols"])==symbols for item in r["channels"]) for r in history)
            interrupted={"connection_end","subscription_error"}|({"book_stale","book_gap"} if kind=="book" else set())
            ok &= not any(r["event"] in interrupted or
                          r["event"]=="invalid_market_message" and r.get("channel")==tag for r in history)
            data[kind]={}
            for s in COINS:
                seq=series[kind,s];times=receipts[kind,s]
                a=bisect_left(times,cut-hi-1)-1;b=bisect_right(times,cut-low)
                feasible=[] if a<0 else seq[a:b]
                data[kind][s]=feasible
                ok &= bool(feasible)
                ok &= all(x["publish_us"]<=y["publish_us"] and x["exchange_us"]<=y["exchange_us"]
                          for x,y in zip(seq[:b],seq[1:b]))
                for q in feasible:
                    ok &= q["exchange_us"]<=q["publish_us"]<=1000*(q["received_ms"]+low)
                    ok &= 0<=instant*10**6-q["exchange_us"]<=3_000_000
                    if kind=="mark":
                        ok &= q["exchange_us"]==q["publish_us"] and cut-q["received_ms"]-low<=3000 and D(q["price"])>0
                    else:
                        ok &= 0<D(q["bid"])<D(q["ask"]) and min(D(q["ask_contracts"]),D(q["bid_contracts"]))>=3
            verdict[kind]=ok
        return data["book"],data["mark"],verdict["book"],verdict["mark"]
    return snap


def robust(books,marks):
    signs={};values={}
    for s in COINS:
        priced=[]
        for q,m in product(books[s],marks[s]):
            bid,ask,mark=map(D,(q["bid"],q["ask"],m["price"]))
            half=(ask-bid)*HALF
            change=mark-(ask+bid)*HALF
            if change==0:
                priced.append((0,D(0)));continue
            d=1 if change>0 else -1
            start=ask if d>0 else bid
            terminal=mark-d*half
            predicted=Q[s]*(d*(terminal-start)-STRESS*(terminal+start))
            priced.append((d,predicted))
        observed={x[0] for x in priced}
        if observed in ({-1},{1}):
            signs[s]=next(iter(observed));values[s]=min(p for d,p in priced)
    room=sum(values.values()) if len(values)==4 else None
    return signs,values,room


def synthetic():
    a={s:[dict(bid="99",ask="101")] for s in COINS}
    high={s:[dict(price="102")] for s in COINS}
    direction,room,tot=robust(a,high)
    assert all(d==1 for d in direction.values()) and tot<0
    high["BTCUSD"].append(dict(price="99.5"))
    assert robust(a,high)[2] is None
    for s in COINS:high[s]=[dict(price="110")]
    assert robust(a,high)[2]>0
    for s in COINS:high[s]=[dict(price="90")]
    sign,room,tot=robust(a,high)
    assert all(d==-1 for d in sign.values()) and tot>0


def files(slot):
    if slot==PAST[0]:book=ROOT/"aligned_pair_evidence.json.gz"
    elif slot in PAST[1:3]:book=ROOT/f"quote_queue_{slot}.json.gz"
    elif slot==PAST[3]:book=ROOT/f"vol_queue_{slot}_native.json.gz"
    else:book=ROOT/f"mark_convergence_{slot}_books.json.gz"
    if slot in PAST[:3]:marks=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    elif slot==PAST[3]:marks=ROOT/f"vol_queue_path_{slot}_marks.json.gz"
    else:marks=ROOT/f"mark_book_window_{slot}_marks.json.gz"
    return book,marks


def replay(slot):
    assert sha256((ROOT/"mark_convergence_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==DESIGN
    assert slot in (*PAST,*FUTURE)
    books,markfile=files(slot);tape=packed(books);marks=packed(markfile)
    assert marks["chunk_hashes"]==[x["sha256"] for x in tape["recorder"]["chunks"]]
    assert sha256((ROOT/"passive_microtape.mjs").read_bytes()).hexdigest()==tape["recorder"]["program_sha256"]
    assert (tape["recorder"]["source"],tape["recorder"]["terminal"])==("wss://socket-ind-pub.testnet.deltaex.org","duration_reached")
    assert Counter(r["symbol"] for r in marks["marks"])==marks["counts"]
    assert all(marks["counts"][s]==tape["recorder"]["counts"][s]["mark"] and
               3*D(str(tape["products"][s]["contract_value"]))==Q[s] for s in COINS)
    snap=choose(slot,tape,marks["marks"])
    legs={}
    for off in (35,45,645):
        b,m,ok,markok=snap(off)
        signs,values,room=robust(b,m) if ok and markok else ({},{},None)
        legs[off]=dict(book=ok,mark=markok,books=b,marks=m,signs=signs,values=values,room=room)
    return tape,legs


def expected_snapshot(r):
    truth=dict(book_usable=r["book"],mark_usable=r["mark"],code=None,hurdle=None,minimum_stress_room_usd=None,legs={})
    if not (r["book"] and r["mark"]):return truth
    for s in COINS:
        branch=set();pnl=[]
        for book,mark in product(r["books"][s],r["marks"][s]):
            a,b,m=D(book["ask"]),D(book["bid"]),D(mark["price"])
            spread=a-b
            dist=m-(a+b)/2
            side=(dist>0)-(dist<0);branch.add(side)
            hypothetical=(a if side>0 else b)+m-side*spread/2
            gross=abs(dist)-spread if side else D(0)
            pnl.append(Q[s]*(gross-STRESS*hypothetical))
        truth["legs"][s]=dict(book_seq=[i["observation_seq"] for i in r["books"][s]],
                              mark_seq=[i["observation_seq"] for i in r["marks"][s]],
                              signs=sorted(branch),worst_usd=min(pnl))
    if r["room"] is not None:
        assert r["room"]==sum(v["worst_usd"] for v in truth["legs"].values())
        truth.update(code="".join("L" if r["signs"][s]>0 else "S" for s in COINS),
                     hurdle=r["room"]>0,minimum_stress_room_usd=r["room"])
    return truth


def match(saved,truth):
    actual={**saved,"legs":{s:{**v,"worst_usd":D(v["worst_usd"])} for s,v in saved["legs"].items()}}
    if actual["minimum_stress_room_usd"] is not None:
        actual["minimum_stress_room_usd"]=D(actual["minimum_stress_room_usd"])
    assert actual==truth


def witness(slot,book,first,startrow):
    p=ROOT/f"mark_convergence_{slot}_witness.json"
    if not p.exists():return False,None
    raw=p.read_bytes();w=json.loads(raw)
    assert w["slot"]==slot and w["protocol"]==DESIGN
    run=book["run"]
    assert w["began"][0]>=(slot+40)*10**9 and run["registered"][0]<(slot-35)*10**9 and run["protocol"]==DESIGN
    valid=False
    if "decision" in w:
        mix=lambda z:Fraction(z,10**6)
        a,b=provider_bounds(run["probes"]["entry"],run["start"],slot+45,True)
        p35,_=provider_bounds(run["probes"]["entry"],run["start"],slot+35,True)
        assert w["began"][0]<=w["completed"][0] and w["began"][1]<=w["completed"][1]
        stable=all(abs((z[0]-run["start"][0])-(z[1]-run["start"][1]))<=10_000_000 for z in (w["began"],w["completed"]))
        valid=stable and mix(w["began"][0])+a>(slot+35)*1000 and mix(w["completed"][0])+b<(slot+45)*1000
        if valid:
            # Require the actually seen prefix to extend beyond every admissible +35 cutoff.
            assert w["prefix_end_ms"]+p35>(slot+35)*1000
            assert w["prefix_end_ms"]<=mix(w["completed"][0])
            book_ids=[row["observation_seq"] for rows in startrow["books"].values() for row in rows]
            mark_ids=[row["observation_seq"] for rows in startrow["marks"].values() for row in rows]
            assert max(book_ids+mark_ids,default=0)<=w["prefix_end_seq"]<=book["total_rows"]
            assert sha256(json.dumps(w["decision"],sort_keys=True,allow_nan=False).encode()).hexdigest()==w["decision_file_sha256"]
            match(w["decision"],first)
    assert w["before_entry"]==valid
    return valid,sha256(raw).hexdigest()


def audit(t):
    tape,r=replay(t);a,b=expected_snapshot(r[35]),expected_snapshot(r[45])
    saved=json.loads((ROOT/f"mark_convergence_{t}_result.json").read_bytes())
    assert saved["slot"]==t and saved["protocol"]==DESIGN and saved["orders"]==0 and saved["account_pnl"] is None
    bk,mk=files(t)
    assert (saved["books_sha256"],saved["marks_sha256"])==tuple(sha256(path.read_bytes()).hexdigest() for path in (bk,mk))
    match(saved["decision"],a);match(saved["attempt"],b)
    timely,h=witness(t,tape,a,r[35]) if t in FUTURE else (None,None)
    assert (saved["confirmed"],saved["witness_sha256"])==(timely,h)
    code=a["code"] if a["hurdle"] and b["hurdle"] and a["code"]==b["code"] and timely is not False else None
    assert saved["direction"]==code and saved["exit_usable"]==r[645]["book"]
    for stream,label in (("candidate",code),("long","LLLL"),("reverse",code.translate(str.maketrans("SL","LS")) if code else None)):
        if not label or not (r[45]["book"] and r[645]["book"]):assert saved[stream] is None
        else:
            directions={s:(1 if d=="L" else -1) for s,d in zip(COINS,label)}
            compare_money(tape["products"],saved[stream],directions,r[45]["books"],r[645]["books"])
    print(t,"decision",a["book_usable"],a["mark_usable"],a["minimum_stress_room_usd"],"attempt",
          b["book_usable"],b["mark_usable"],b["minimum_stress_room_usd"],"confirmed",timely,"candidate",saved["candidate"],"long",saved["long"])


def entry_only(t):
    """Inspect just the registered entry slices; refuse an unfinished callback prefix."""
    assert t in FUTURE
    folder=Path("F:/Trade-research-scratch/quote-queue")/str(t)
    run=json.loads((folder/"capture.json").read_bytes())
    low,_=provider_bounds(run["probes"]["entry"],run["start"],t+45,True)
    last=(t+45)*1000-low
    root,=folder.glob("run-*")
    closed=sorted(root.glob("*.jsonl.gz"))
    active=sorted(root.glob("*.open.jsonl"))
    seen=0;after=False;books=[];marks=[]
    for path in closed+active:
        opening=gzip.open if path.suffix==".gz" else open
        with opening(path,"rb") as fh:
            for line in fh:
                if not line.endswith(b"\n"):break
                row=json.loads(line)
                if row["received_ms"]>last:
                    after=True;break
                seen+=1;assert row["observation_seq"]==seen
                if row["kind"]=="mark":marks.append(row)
                if row["kind"] in ("book","control"):books.append(row)
        if after:break
    if not after:raise RuntimeError("Both entry cutoffs are not fully recorded yet")
    tape={"run":run,"books_and_controls":books,"total_rows":seen}
    snap=choose(t,tape,marks)
    for off in (35,45):
        b,m,ok,markok=snap(off)
        signs,v,room=robust(b,m) if ok and markok else ({},{},None)
        row=dict(book=ok,mark=markok,books=b,marks=m,signs=signs,values=v,room=room)
        first=expected_snapshot(row)
        if off==35:
            w,h=witness(t,tape,first,row)
            print(t,"witness",w,h)
        print(t,off,"book",ok,"mark",markok,"sign",first["code"],"room",room)


if __name__=="__main__":
    synthetic()
    for arg in sys.argv[1:]:
        if arg.isdigit():(entry_only if "--entry" in sys.argv else audit)(int(arg))
