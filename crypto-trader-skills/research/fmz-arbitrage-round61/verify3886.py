"""Verify author's April 2020 BTC spot hedge decisions, witnesses and fee accounting."""
from collections import defaultdict
from datetime import UTC,datetime
from decimal import Decimal as D
from math import floor,isclose
from pathlib import Path
import csv
import gzip
import json
import orjson
from prepare4352 import ROOT,digest,publisher
from prepare3886 import SHARED,S,T0,T1,STEP
FQ=S**2
COLORS=("binance","huobi")
FRACTIONS=(1000,2000)

def get(name):
    return orjson.loads((ROOT/name).read_bytes())

def floor3(x):
    return floor(x*1000)/1000

def choose(state, market):
    hot,cold=None,None
    for i,(stock,funds) in enumerate(state):
        stock,funds=stock/S,funds/FQ
        bid,ask=market[i][1]/S,market[i][2]/S
        sells=bid*(1-FRACTIONS[i]/1000000)
        buys=ask*(1+FRACTIONS[i]/1000000)
        if stock>=.001 and stock*(bid-.1)>10 and (hot is None or sells>hot[1]):
            hot=i,sells,stock,bid
        cap=floor3(funds/(ask+.1))
        if cap>=.001 and cap*(ask+.1)>10 and (cold is None or buys<cold[1]):
            cold=i,buys,floor3(funds/(buys+.1)),ask
    if hot is None or cold is None:
        return None
    if (hot[1]-cold[1]<3) or not all(1000<=v<=9000 for v in (hot[1],cold[1])):
        return None
    if hot[0]==cold[0] or any(market[i][2]<=market[i][1] for i in (hot[0],cold[0])):
        return None
    quantity=min(.2,hot[2],cold[2])
    hedge=floor3((hot[3]-cold[3])/2)
    return {
        "orders":[(cold[0],1,cold[3]+hedge,quantity*(1+FRACTIONS[cold[0]]/1000000)),
                  (hot[0],-1,hot[3]-hedge,quantity)],
        "mark":floor3((market[hot[0]][1]+market[cold[0]][1])/S/2),
        "quantity":quantity
    }

def raw_frames(file,times,depth):
    wanted=iter(sorted(times))
    sought=next(wanted,None)
    original=None
    shown={}
    with gzip.open(file,"rt",encoding="ascii",newline="") as compressed:
        for row in csv.DictReader(compressed):
            new_ts=int(row["local_timestamp"])
            while sought is not None and new_ts>sought:
                assert original is not None
                t=int(original["local_timestamp"])
                if depth:
                    recon=[]
                    for side in ("bids","asks"):
                        levels=[]
                        for i in range(5):
                            p,q=[original[f"{side}[{i}].{k}"] for k in ("price","amount")]
                            if p and int(D(q)*S)>0:
                                levels.append([int(D(p)*S),int(D(q)*S)])
                        recon.append(levels)
                    shown[sought]=[t,*recon,int(original["timestamp"])]
                else:
                    shown[sought]=[t,int(D(original["bid_price"])*S),int(D(original["ask_price"])*S),int(original["timestamp"])]
                sought=next(wanted,None)
            if sought is None:
                break
            original=row
    assert len(shown)==len(times)
    return shown

def event_score(orders,mark):
    exact_quote,exact_base,fees=D(0),D(0),D(0)
    mark=D(str(mark))
    for order in orders:
        for e in order["executions"]:
            exact_quote-=D(order["side"])*D(e["value"])/FQ
            exact_base+=D(order["side"])*D(e["qty"])/S
            fees+=D(e["feeQuoteAtoms"])/FQ + D(e["feeBTCAtoms"])/S*mark
    gross=exact_quote+exact_base*mark
    return gross,fees,gross-fees

def ddown(rows):
    peak=total=draw=D(0)
    for v in rows:
        total+=v
        peak=max(peak,total)
        draw=max(draw,peak-total)
    return draw

def main():
    job=get("job3886.json")
    source,defaults,meta=publisher(3886)
    assert job["publisher_provenance"]==meta and job["defaults"]==defaults and job["source"]==source
    path=ROOT/"native3886-first.json"
    assert path.read_bytes()==(ROOT/"native3886-repeat.json").read_bytes()
    r=get(path.name)
    assert r["source_sha256"]==meta["source_sha256"]
    assert r["host_sha256"]==digest(ROOT/"run3886.cjs")
    assert r["job_sha256"]==digest(ROOT/"job3886.json")
    assert not r["effects"] and not r["count"]["cancels"] and r["reason"]=="sample exhausted"
    for f in job["dataset_refs"].values():
        assert digest(ROOT/f["filename"])==f["sha256"]
    tape={}
    for entry in job["prepared"]:
        file=ROOT/entry["name"]
        assert digest(file)==entry["sha256"]
        tape[entry["venue"],entry["depth"]]=orjson.loads(gzip.decompress(file.read_bytes()))
    by_tick=defaultdict(list)
    for x in r["trades"]:
        by_tick[x["tick"]].append(x)
    required_times={T0+STEP*t for t in by_tick}
    for i,v in enumerate(COLORS):
        for depth in (False,True):
            target=(ROOT if depth else SHARED)/f"2020-04-01-{v}-BTCUSDT-{'book_snapshot_5' if depth else 'quotes'}.csv.gz"
            match=[e for e in job["prepared"] if e["venue"]==v and e["depth"]==depth][0]
            assert digest(target)==match["raw_sha256"]
            seen=raw_frames(target,required_times,depth)
            for instant,raw in seen.items():
                assert raw==tape[v,depth][(instant-T0)//STEP]
    state=[[x["base"],int(x["cash"])] for x in r["seed"]]
    assert state==[[0,3000*FQ],[45000000,0]]
    raw_initial=[tape[v,False][r["clockStart"]] for v in COLORS]
    reference=D(3000)+D(".45")*(sum(D(r[1])+D(r[2]) for r in raw_initial)/(4*S))
    events,stays={},[]
    use=defaultdict(int)
    next_id=1
    match_set=set()
    for tick in range(r["clockStart"],r["clockEnd"]):
        market=[tape[v,False][tick] for v in COLORS]
        cutoff=T0+tick*STEP
        ss=choose(state,market)
        if tick in match_set:
            assert not by_tick[tick]
            # Estimated residual leads to no available 10-USDT correction at this bound.
            total=sum(s[0] for s in state)/S
            missing=floor3(abs(floor3(total)-.45))
            assert missing<=.001 and (missing*max(m[2] for m in market)/S)<10
            continue
        orderpairs=by_tick[tick]
        if ss is None:
            assert not orderpairs
            continue
        assert all(m[0]<=cutoff for m in market)
        assert orderpairs and len(orderpairs) in (1,2)
        for wire,(venue,side,price,quantity) in zip(orderpairs,ss["orders"]):
            assert (wire["id"],wire["venue"],wire["side"],wire["clock"])==(next_id,venue,side,cutoff)
            next_id+=1
            assert isclose(wire["authored_price"],price,rel_tol=0,abs_tol=1e-8)
            assert isclose(wire["authored_qty"],quantity,rel_tol=0,abs_tol=1e-12)
            q=floor((quantity*S+1e-6)/100)*100
            lim=floor((price*S+1e-6)/1000000)*1000000
            assert (wire["qty"],wire["limit"])==(q,lim)
            rest=lim*q
            if wire["rejection"]:
                assert not wire["executions"]
                assert wire["rejection"]=="insufficient quote/base at submitted limit"
                assert side==1 and state[venue][1]<rest and len(orderpairs)==1
                stays.append({"tick":tick,"time":cutoff,"required_USDT":str(D(rest)/FQ),
                              "available_USDT":str(D(state[venue][1])/FQ)})
                break

            assert state[venue][1]>=rest if side==1 else state[venue][0]>=q
            book=tape[COLORS[venue],True][tick]
            assert book[0]==wire["book"]<=cutoff
            it=iter(wire["executions"])
            left=q
            for price,visible in book[2 if side==1 else 1]:
                if (price-lim)*side>0:
                    break
                key=(venue,side,book[0],price)
                portion=min(visible-use[key],left)
                if portion<=0:
                    continue
                use[key]+=portion
                left-=portion
                fee_base=portion*FRACTIONS[venue]//1000000 if side==1 else 0
                gross=portion*price
                fee_quote=gross*FRACTIONS[venue]//1000000 if side==-1 else 0
                captured=next(it)
                assert (price,visible,portion,gross,fee_base,fee_quote)==(
                     captured["price"],captured["capacity"],captured["qty"],int(captured["value"]),captured["feeBTCAtoms"],int(captured["feeQuoteAtoms"]))
                state[venue][0]+=side*portion-fee_base
                state[venue][1]-=side*gross+fee_quote
                if not left:
                    break
            assert not left and next(it,None) is None
        match_set.add(tick+1)
        if not orderpairs[0]["rejection"]:
            assert len(orderpairs)==2 and not orderpairs[1]["rejection"]
            gross,fees,net=event_score(orderpairs,ss["mark"])
            events[tick]={"time_utc":datetime.fromtimestamp(cutoff/1000000,UTC).isoformat(),
                          "gross":gross,"fees":fees,"net":net,"mid_for_base_fee":ss["mark"],"orders":orderpairs}
    assert len(events)==2 and len(stays)==1 and next_id==6
    assert state==[[x["base"],int(x["cash"])] for x in r["final"]]
    assert {x["orders_seen"] for x in r["profits"]}=={2,3,5}
    pnl={k:sum(e[k] for e in events.values()) for k in ("gross","fees","net")}
    pnl.update(gross_wins=sum(e["gross"]>0 for e in events.values()), net_wins=sum(e["net"]>0 for e in events.values()),
               gross_dd=ddown(e["gross"] for e in events.values()),net_dd=ddown(e["net"] for e in events.values()),
               initial_equity=reference)
    assert pnl["gross"]-pnl["fees"]==pnl["net"]
    replay={"proof_sha":digest(path),"exact_valid_both_leg_cycles":len(events),"rejections":stays,"events":events,
        "pnl_USDT":pnl,"source_profit_lines":r["profits"],"seed":r["seed"],"ending":r["final"],
        "matching_staged_book_and_quote_witnesses_per_kind":len(required_times),
        "source_polls":r["count"]["polls"],"verifier_sha":digest(Path(__file__))}
    out=ROOT/"verified3886.json"
    out.write_text(json.dumps(replay,ensure_ascii=True,indent=2,default=str)+"\n",encoding="utf8",newline="\n")
    print(pnl,stays,digest(out),flush=True)

if __name__=="__main__":
    main()
