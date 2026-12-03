"""Offline Coinbase auction and Kraken BBO replay. No network or orders.

The recorder calls write_witness(base) once between D and E. Allowlist and
full detector replay belong to the supervisor before enrollment. sealed_score
revalidates the detector and terminal wire before reporting the public results.
File-based evidence uses capture/registration.json, probe-*.json and wire.jsonl.
The pure decision/verify_seal/score functions accept the original handoff bytes
and a dictionary containing reference, probes, and wire as bytes or a Path.
Publications are selected by local callback age. Independently verified
upstream timestamp coverage is reported separately. Dollar intervals enclose
all cross-side combinations at E and X; independent per-asset extrema can be
wider than a single jointly attainable portfolio price.
"""
from contextlib import nullcontext
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction as F
from hashlib import sha256
from itertools import product
from pathlib import Path
import argparse,io,json,os,time

from aligned_pair_checks import provider_bounds
from auction_reopen_check import HURDLE,SIZES
from direct_bbo_replay import micros

ROOT=Path(__file__).resolve().parent
PIN="37e327c178e6508a36966c5b47ab1f1b67e1930f7e9e4645ad49717379bb5307"
EVENT="1561zfr44xdp"
START=1796482800
NS=10**9
VENUES=("coinbase","kraken")


def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(value):return sha256(value).hexdigest()
def stamp():return [time.time_ns(),time.perf_counter_ns()]
def need(condition,reason):
    if not condition:raise ValueError(reason)
def number(value):
    try:
        n=D(str(value))
        return n if n.is_finite() and n>=0 else None
    except (InvalidOperation,ValueError):return None


def identity(raw):
    q=json.loads(raw);g=q["grid_utc_s"];lo,hi=q["receipt_utc_ns"]
    need(digest((ROOT/"auction_reopen_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PIN,"protocol bytes")
    need(q["version"]==1 and q["event_id"]==EVENT and q["protocol_sha256"]==PIN,"handoff identity")
    need(all(type(q[k]) is int for k in ("grid_utc_s","T","D","E","X","observed_monotonic_ns")),"handoff clock types")
    need(START<=g<START+14400 and (g-START)%30==0 and type(lo) is int and type(hi) is int and g*NS<=lo<=hi<=(g+5)*NS,"latch window")
    need(q["symbol"] in ("BTC-USD","ETH-USD") and q["observed_monotonic_ns"]>0,"latch origin")
    need(all(len(q[k])==64 and all(x in "0123456789abcdef" for x in q[k]) for k in ("clock_sha256","poll_sha256")),"latch evidence")
    t=hi//NS+1;need((q["T"],q["D"],q["E"],q["X"])==(t,t+118,t+120,t+720),"registered clocks")
    return {k:q[k] for k in ("version","event_id","protocol_sha256","T","D","E","X")} | {"handoff_sha256":digest(raw)}


def calibration(cut,evidence):
    anchor=evidence["reference"]
    options=[]
    for p in evidence["probes"]:
        try:
            if "finish" not in p or p["finish"][0] >= (cut+1)*NS:continue
            low,high=provider_bounds(p,anchor,cut,True)
            age=F(cut)-F(p["finish"][0],NS)-low/1000
            if 0<age<=60:options.append((p["finish"][1],digest(canonical(p)),low,high))
        except (AssertionError,KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError):continue
    if not options:raise ValueError("no timely preceding two-provider clock bound")
    _,key,low,high=max(options)
    return low,high,key


def registered_request(venue,m):
    if not isinstance(m,dict):return False
    if venue=="coinbase":
        return m.get("type")=="subscribe" and m.get("channels")==["auctionfeed"] and set(m.get("product_ids",[]))=={"BTC-USD","ETH-USD"}
    p=m.get("params",{})
    return m.get("method")=="subscribe" and p.get("channel")=="ticker" and p.get("event_trigger")=="bbo" and set(p.get("symbol",[]))=={"BTC/USD","ETH/USD"}


def cut_frames(cut,evidence,venues):
    lo,hi,cal=calibration(cut,evidence);target=cut*1000
    quotes={(e,s):[] for e in venues for s in SIZES};acks={k:[] for k in quotes}
    opened={e:[] for e in venues};sent={e:[] for e in venues};bad=set();req={}
    after=False;seq=0;lastms=lastmono=None;hashed=sha256()
    wire=evidence["wire"]
    ctx=wire.open("rb") if isinstance(wire,Path) else nullcontext(io.BytesIO(wire))
    with ctx as fp:
        for raw in fp:
            if not raw.endswith(b"\n"):break
            r=json.loads(raw);ms=r["ms"];mono=r["mono_us"]
            need(type(ms) is int and type(mono) is int and r["seq"]==seq and
                 (lastms is None or ms>=lastms and mono>=lastmono),"wire sequence/clock discontinuity")
            need(abs((ms*10**6-evidence["reference"][0])-(mono*1000-evidence["reference"][1]))<=11_000_000,"host clock step")
            hashed.update(raw);seq+=1;lastms=ms;lastmono=mono
            e,k,m=r["e"],r["kind"],r.get("msg",{})
            if r["seq"]==0:
                # Node parses the registration's nanosecond JSON integers as IEEE doubles.
                wire_ref=m.get("reference",[])
                need(e=="all" and k=="start" and m.get("event_id")==EVENT and len(wire_ref)==2 and
                     all(isinstance(a,int) and float(a)==float(b) and abs(a-b)<=256 for a,b in zip(wire_ref,evidence["reference"])),"wire start")
                req=m.get("requests",{})
                need(all(registered_request(v,req.get(v)) for v in venues),"subscription request")
            if ms+lo>target:
                after=True;break
            if e=="all" and k=="terminal":
                bad.update(venues);continue
            if e not in venues:continue
            if k=="open":opened[e].append((r["seq"],ms))
            if k=="sent":
                need(m==req[e],"sent subscription differs")
                sent[e].append((r["seq"],ms))
            if k in ("close","error","parse_error"):bad.add(e)
            if k!="message":continue
            if "raw" in r:need(json.loads(r["raw"])==m,"original frame differs")
            if m.get("type")=="error" or m.get("success") is False:bad.add(e)
            if e=="coinbase":
                if m.get("type")=="subscriptions":
                    for channel in m.get("channels",[]):
                        if channel.get("name")!="auctionfeed":continue
                        for s in SIZES:
                            if s+"-USD" in channel.get("product_ids",[]):acks[e,s].append((r["seq"],ms))
                if m.get("type")=="auction" and m.get("product_id") in ("BTC-USD","ETH-USD"):
                    quotes[e,m["product_id"][:3]].append((r["seq"],ms,m))
            else:
                p=m.get("result",{})
                matching_id="req_id" not in m or m["req_id"]==req[e].get("req_id")
                if m.get("method")=="subscribe" and m.get("success") is True and matching_id and p.get("channel")=="ticker" and p.get("event_trigger","bbo")=="bbo":
                    for symbol in p["symbol"] if isinstance(p.get("symbol"),list) else [p.get("symbol")]:
                        if symbol in ("BTC/USD","ETH/USD"):acks[e,symbol[:3]].append((r["seq"],ms))
                if m.get("channel")=="ticker":
                    for row in m.get("data",[]):
                        if row.get("symbol") in ("BTC/USD","ETH/USD"):
                            quotes[e,row["symbol"][:3]].append((r["seq"],ms,row))
    need(after,"wire prefix does not extend beyond cut")
    selected={};reasons={};timing={}
    for (e,s),arr in quotes.items():
        key=e+"_"+s
        def missing(why):
            reasons[key]=why
        if e in bad:missing("interrupted connection");continue
        good=[i for i,m in acks[e,s] if m+1+hi<target]
        if len(opened[e])!=1 or len(sent[e])!=1 or not good or not opened[e][0][0]<sent[e][0][0]<good[-1]:
            missing("open, sent request or prior acknowledgment unavailable");continue
        # Last certainly preceding quote plus all similarly timed successors, including exact-ms ties.
        certain=[j for j,(i,ms,_) in enumerate(arr) if i>good[-1] and ms+1+hi<target]
        if not certain:missing("no certain prior quote");continue
        choices=arr[certain[-1]:]
        if any(target-ms-lo>3000 for _,ms,_ in choices):missing("stale callback");continue
        selected[key]=[item for _,_,item in choices]
        stamps=[item.get("timestamp",item.get("time")) for _,ms,item in choices]
        times=[micros(value) if isinstance(value,str) else None for value in stamps]
        timing[key]=dict(choices=len(choices),exchange_timestamp_present=all(ts is not None for ts in times),
            exchange_age_and_order_verified=all(ts is not None and 0<=cut*10**6-ts<=3_000_000 and ts<=(ms+lo)*1000 for ts,(_,ms,_) in zip(times,choices)))
    return selected,reasons,dict(source_prefix_sha256=hashed.hexdigest(),calibration_sha256=cal,
        prefix_records=seq,source_timing=timing)


def bbo(row):
    bid,ask,bq,aq=(number(row.get(k)) for k in ("bid","ask","bid_qty","ask_qty"))
    if None in (bid,ask,bq,aq) or not 0<bid<ask:return None
    return bid,ask,bq,aq


def directional(choices):
    decisions={};indicative={}
    for s,size in SIZES.items():
        options=set();opens=[]
        for auction,quote in product(choices["coinbase_"+s],choices["kraken_"+s]):
            state,can=auction.get("auction_state"),auction.get("can_open")
            if state in ("opening","complete") or can=="no":
                options.add(0);continue
            a,n=number(auction.get("open_price")),number(auction.get("open_size"));book=bbo(quote)
            if state!="collection" or can!="yes" or a is None or n is None or a<=0 or book is None:
                return "unknown",None,"incomplete auction or BBO",{}
            opens.append(a);bid,ask,bq,aq=book
            if n>=size and aq>=size and a/ask-1>HURDLE:options.add(1)
            elif n>=size and bq>=size and bid/a-1>HURDLE:options.add(-1)
            else:options.add(0)
        decisions[s]=options
        if opens:indicative[s]=[str(min(opens)),str(max(opens))]
    possibilities={a if a==b else 0 for a,b in product(decisions["BTC"],decisions["ETH"])}
    if len(possibilities)==1 and 0 not in possibilities:return "qualified",next(iter(possibilities)),"both anchors exceed hurdle",indicative
    why="not robust across admissible quotes" if len(possibilities)>1 else "state, depth, gap or directions veto"
    return "veto",None,why,indicative


def decision(handoff_raw,evidence):
    base=identity(handoff_raw)
    try:
        frames,why,proof=cut_frames(base["D"],evidence,VENUES)
        if why:return base|proof|dict(status="unknown",direction=None,reason=why)
        status,side,reason,indicative=directional(frames)
        return base|proof|dict(status=status,direction=side,reason=reason,indicative=indicative)
    except (ValueError,KeyError,TypeError,IndexError,InvalidOperation) as exc:
        return base|dict(status="unknown",direction=None,source_prefix_sha256=None,reason=str(exc))


def endpoints(e,x,side):
    details={}; total={k:[D(0),D(0)] for k in ("gross_usd","net_17_8bp","net_26_7bp")}
    for sym,size in SIZES.items():
        starts=[bbo(m) for m in e["kraken_"+sym]];ends=[bbo(m) for m in x["kraken_"+sym]]
        if None in starts+ends:return dict(status="unknown",reason="invalid BBO",symbol=sym)
        p,q=(1,0) if side==1 else (0,1)
        if any(row[p+2]<size for row in starts) or any(row[q+2]<size for row in ends):
            return dict(status="unpriceable",reason="insufficient size on a required crossing side",symbol=sym)
        cols={k:[] for k in total}
        for i,j in product(starts,ends):
            amount=size*side*(j[q]-i[p]);notional=size*i[p]
            for key,rate in (("gross_usd",D(0)),("net_17_8bp",D(".00178")),("net_26_7bp",D(".00267"))):
                cols[key].append(amount-notional*rate)
        details[sym]={k:[str(min(v)),str(max(v))] for k,v in cols.items()}
        for k,values in cols.items():total[k][0]+=min(values);total[k][1]+=max(values)
    return dict(status="modeled_quote_bounds",legs=details,
                bounds={k:list(map(str,vals)) for k,vals in total.items()})


def clock_interval(st,evidence,cut):
    wall,mono=st;ref=evidence["reference"]
    need(type(wall) is int and type(mono) is int and abs((wall-ref[0])-(mono-ref[1]))<=10**7,"attestation clock step")
    lo,hi,_=calibration(cut,evidence)
    return F(wall,NS)+lo/1000,F(wall,NS)+hi/1000


def verify_seal(handoff_raw,evidence,witness_raw,receipt):
    registered=identity(handoff_raw);d=registered["D"];e=registered["E"]
    w=json.loads(witness_raw)
    need(w==decision(handoff_raw,evidence) and receipt["witness_sha256"]==digest(witness_raw) and
         receipt["handoff_sha256"]==registered["handoff_sha256"],"witness or receipt differs")
    lo,hi=clock_interval(receipt["write_complete"],evidence,d)
    need(lo>=d and hi<e,"witness not sealed within the decision-to-entry interval")
    return w


def published_final(w,evidence):
    """Only explicit complete-state auction messages can supply the final reference."""
    cuts=calibration(w["D"],evidence);end_bounds=calibration(w["X"],evidence)
    start=w["D"]*1000;end=(w["X"]+3)*1000
    found={s:set() for s in SIZES};broken=False
    wire=evidence["wire"]
    ctx=wire.open("rb") if isinstance(wire,Path) else nullcontext(io.BytesIO(wire))
    with ctx as fp:
        for line in fp:
            if not line.endswith(b"\n"):break
            r=json.loads(line);ms=r["ms"]
            if ms+end_bounds[1]+1>end:break
            if r["e"]!="coinbase" or ms+1+cuts[1]<start:continue
            if r["kind"] in ("close","error","parse_error"):broken=True;continue
            m=r.get("msg",{})
            if r["kind"]!="message":continue
            if m.get("type")=="error":broken=True;continue
            if broken or m.get("type")!="auction" or m.get("auction_state")!="complete" or ms+cuts[0]<=start:continue
            s=m.get("product_id","")[:3];price=number(m.get("open_price"))
            if s in SIZES and m.get("product_id")==s+"-USD" and price and m.get("can_open")!="no":found[s].add(price)
    result={}
    for s,prices in found.items():
        if len(prices)!=1 or s not in w.get("indicative",{}):
            result[s]={"status":"no_unique_published_final"};continue
        price,=prices;lo,hi=map(D,w["indicative"][s])
        result[s]=dict(status="published_complete",open_price=str(price),final_minus_indicative=[str(price-hi),str(price-lo)])
    return result


def score(handoff_raw,evidence,witness_raw,receipt):
    w=verify_seal(handoff_raw,evidence,witness_raw,receipt)
    out={k:w[k] for k in ("status","direction","handoff_sha256","T","D","E","X")}
    out.update(orders=0,account_pnl=None,arms={},witness_sha256=digest(witness_raw))
    if w.get("indicative"):
        try:out["published_auction"]=published_final(w,evidence)
        except (ValueError,KeyError,TypeError,IndexError):out["published_auction"]={"status":"missing clock or publication evidence"}
    if w["status"]!="qualified":return out
    try:
        a,why,ap=cut_frames(w["E"],evidence,("kraken",));b,why2,bp=cut_frames(w["X"],evidence,("kraken",))
        out.update(entry=ap,exit=bp)
        if why or why2:return out|dict(outcome_status="unknown",reasons={"entry":why,"exit":why2})
        for arm,side in (("candidate",w["direction"]),("reversed",-w["direction"]),("all_long",1)):
            out["arms"][arm]=endpoints(a,b,side)
        priced=sum(arm["status"]=="modeled_quote_bounds" for arm in out["arms"].values())
        if priced==0:
            out["outcome_status"]="unknown"
        elif priced<len(out["arms"]):
            out["outcome_status"]="partial"
        else:
            out["outcome_status"]="scored"
        return out|dict(all_long_same_direction=w["direction"]==1)
    except (ValueError,KeyError,TypeError,IndexError,InvalidOperation) as exc:
        return out|dict(outcome_status="unknown",reason=str(exc))


def inputs(base):
    base=Path(base);folder=base/"capture";h=(base/"detector"/"handoff.json").read_bytes()
    registration=json.loads((folder/"registration.json").read_bytes())
    need(registration.get("handoff_sha256")==digest(h),"capture/handoff mismatch")
    ident=identity(h)
    need(all(registration.get(k)==ident[k] for k in ("event_id","protocol_sha256","T","D","E","X")),"capture registration differs")
    probes=[]
    for path in folder.glob("probe-*.json"):
        try:probes.append(json.loads(path.read_bytes()))
        except (ValueError,OSError):continue
    return folder,h,dict(reference=registration["reference"],wire=folder/"wire.jsonl",probes=probes)


def sealed_score(base):
    from auction_reopen_detector import verify_handoff
    folder,h,ev=inputs(base)
    need(verify_handoff(Path(base)/"detector")==json.loads(h),"detector source verification differs")
    socket=json.loads((folder/"socket-end.json").read_bytes());terminal=json.loads((folder/"end.json").read_bytes())
    need(socket["reason"]=="deadline" and terminal["status"]=="tape_sealed" and terminal["child_code"]==0,"unsealed or interrupted capture")
    need(terminal["socket_end_sha256"]==digest((folder/"socket-end.json").read_bytes()),"terminal receipt differs")
    wire_hash=sha256();lines=0;size=0
    with ev["wire"].open("rb") as f:
        for line in f:
            need(line.endswith(b"\n"),"partial sealed frame");wire_hash.update(line);lines+=1;size+=len(line)
    need((wire_hash.hexdigest(),lines,size)==(socket["sha256"],socket["records"],socket["bytes"]),"sealed wire differs")
    return score(h,ev,(folder/"spot-witness.json").read_bytes(),json.loads((folder/"spot-witness-receipt.json").read_bytes()))


def once(path,raw):
    with path.open("xb") as out:out.write(raw);out.flush();os.fsync(out.fileno())


def write_witness(base):
    base=Path(base)
    need(not any(p.exists() for p in (base/"STOP",base/"capture"/"STOP",base/"detector"/"STOP")),"owner or quota stop")
    folder,h,ev=inputs(base);registered=identity(h);d,e=registered["D"],registered["E"]
    lo,hi=clock_interval(stamp(),ev,d);need(d<=lo and hi<e,"outside pre-entry witness window")
    w=decision(h,ev);raw=canonical(w);path=folder/"spot-witness.json"
    lo,hi=clock_interval(stamp(),ev,d);need(d<=lo and hi<e,"witness preparation missed entry")
    need(not any(p.exists() for p in (base/"STOP",base/"capture"/"STOP",base/"detector"/"STOP")),"owner or quota stop")
    once(path,raw);saved=stamp()
    receipt=dict(handoff_sha256=digest(h),witness_sha256=digest(raw),write_complete=saved)
    lo,hi=clock_interval(saved,ev,d)
    if not(d<=lo and hi<e):
        # Preserve the rejected record under a distinct name. An unreceipted file cannot authorize scoring.
        path.rename(folder/"spot-witness-late.json")
        raise ValueError("durable witness missed entry")
    once(folder/"spot-witness-receipt.json",canonical(receipt))
    return w


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("witness","score"));p.add_argument("--base",type=Path,required=True)
    args=p.parse_args()
    if args.mode=="witness":print(json.dumps(write_witness(args.base)))
    else:print(json.dumps(sealed_score(args.base),indent=2))
