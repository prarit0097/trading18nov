"""Audit direction, third-contract anchors and endpoint cash flows against the native source."""
from argparse import ArgumentParser
from fractions import Fraction as Q
from itertools import product
import gzip,json

from aligned_pair_checks import provider_bounds
from paid_price import LOCAL,TIMES,SPEC,ROOT,F,FIVE,D,read,sha,blob,plan,phase,marks_at,load_prefix
from seasonal_room import save
from roster_books import fee,DRAG


def cutoff_price(trades,side):
    # Independent tail-volume test. Every possible clearing price is evaluated directly.
    vals={Q(str(r["price"])) for r in trades}
    admissible=[p for p in vals if sum(Q(str(r["contracts"])) for r in trades if (Q(str(r["price"]))-p)*side>=0)>=3]
    return (max(admissible) if side==1 else min(admissible)) if admissible else None


def anchors(t,off,s,side,rows):
    if not off:return None
    low,high=map(Q,map(str,off))
    ctl=[q for q in rows if q["kind"]=="control" and q["received_ms"]+low<=1000*t]
    a=[q for q in ctl if q["event"]=="subscribed" and q["received_ms"]+1+high<1000*(t-120) and any(
       c["name"]=="trades" and set(c["symbols"])==set(FIVE) for c in q["channels"])]
    if not a:return None
    start=a[-1]
    if any(q["observation_seq"]>start["observation_seq"] and (q["event"] in ("connection_open","connection_end","subscription_error") or
           q["event"]=="invalid_market_message" and q.get("channel")=="trades" and q.get("symbol") in (None,s)) for q in ctl):return None
    bins=[[],[]]
    for q in rows:
        if q["kind"]!="trade" or q["symbol"]!=s or q["connection"]!=start["connection"]:continue
        assert q["aggressor"]==("buy" if q["buyer_role"]=="t" else "sell")
        if q["aggressor"]!=("buy" if side>0 else "sell"):continue
        et,pt=Q(q["exchange_us"],1000),Q(q["publish_us"],1000)
        amin,amax=q["received_ms"]+low,q["received_ms"]+1+high
        if not et<=pt<=amin or pt>=t*1000:continue
        for i,(l,r) in enumerate(((t-120,t-50),(t-50,t-5))):
            if 1000*l<min(et,amin) and max(et,amax)<=1000*r:bins[i].append(q)
    values=[cutoff_price(g,side) for g in bins]
    return None if None in values else (min(values) if side>0 else max(values))


def independent_pnl(en,ex,sd,meta):
    k=("gross","fee","drag","net","stress")
    total={name:[D(0),D(0)] for name in k}
    for s,side in sd.items():
        if en[s]["reasons"] or ex[s]["reasons"]:return None
        rows=[];qty=D(meta[s]["contract_value"])*3
        for x,y in product(en[s]["books"],ex[s]["books"]):
            a,b=(D(x["ask"]),D(y["bid"])) if side==1 else (D(x["bid"]),D(y["ask"]))
            gross=qty*side*(b-a);turn=qty*(a+b);com=turn*fee(meta[s]);drag=turn*DRAG
            rows.append((gross,com,drag,gross-com-drag,gross-(com+drag)*D("1.5")))
        for name,vals in zip(k,zip(*rows)):
            total[name][0]+=min(vals);total[name][1]+=max(vals)
    return total


def verification(t,until):
    folder=LOCAL/str(t);registration=read(folder/"registration.json")
    assert registration["registered"][0]/1e9<t-12 and registration["protocol"]==SPEC
    assert registration["code"]==sha((ROOT/"paid_price.py").read_bytes())
    meta=read(F/"products.json")["products"];ref=read(F/"source.json")["reference"]
    run,=F.glob("run-*");status=read(run/"status.json")
    if not status["terminal"]:rows=load_prefix(F)
    else:
        rows=[]
        for chunk in status["chunks"]:
            b=(run/chunk["file"]).read_bytes();assert sha(b)==chunk["sha256"]
            raw=gzip.decompress(b);assert sha(raw)==chunk["uncompressed_sha256"]
            rows.extend(json.loads(l) for l in raw.splitlines())
    assert all(r["observation_seq"]==j for j,r in enumerate(rows,1))
    out={};frames={};selection=None;prices=None
    for stage,u in (("decision",t),("entry",t+10),("exit",t+610)):
        f=folder/f"{stage}.json";src=read(f);seal=read(folder/f"{stage}-seal.json")
        assert seal["sha256"]==sha(f.read_bytes()) and src["time"]==u
        prefix=rows[:src["n"]];assert len(prefix)==src["n"]
        off=provider_bounds(src["probe"],ref,u,True)
        offsets=list(map(float,off)) if off else None
        if off and prefix[-1]["received_ms"]+off[0]<=u*1000:offsets=None
        assert (offsets is None)==(src["offset_ms"] is None)
        # Independent wire decoding includes the full NTP transmit fraction. Verify
        # actual packet selections under both ranges, rather than equating rounded offsets.
        snap=dict(books=phase(u,prefix,src["offset_ms"]),marks=marks_at(u,prefix,src["offset_ms"]))
        alternate=dict(books=phase(u,prefix,offsets),marks=marks_at(u,prefix,offsets))
        assert src["snapshot"]==snap==alternate;frames[stage]=snap
        if stage=="decision":
            prices=src["targets"]
            for s in FIVE:
                for d in (-1,1):
                    target=anchors(t,offsets,s,d,prefix)
                    observed=prices[s][str(d)]
                    assert (Q(observed) if observed is not None else None)==target
            assert plan(snap,meta,prices)==src["plan"];selection=src["plan"]["selected"]
        elif stage=="entry":
            seen=out["decision"]["seal"]["saved"]
            timely=bool(off and seen[0]/1e9+float(off[1])/1000<u and abs((seen[0]-ref[0])-(seen[1]-ref[1]))<=10_000_000)
            assert timely==src["timely"]
            candidate=plan(snap,meta,prices,frames["decision"],selection) if timely and selection else None
            assert candidate==src["plan"];selection=candidate["selected"] if candidate else None
        else:
            if selection:
                sd=selection["sides"]
                for name,dirs in (("candidate",sd),("reverse",{s:-v for s,v in sd.items()}),("long",dict.fromkeys(sd,1))):
                    actual=src["paths"][name]
                    pred=independent_pnl(frames["entry"]["books"],snap["books"],dirs,meta)
                    assert (actual is None)==(pred is None)
                    if pred:assert {k:list(map(D,v)) for k,v in actual["portfolio"].items()}==pred
            else:assert not src["paths"]
        out[stage]=dict(receipt=src,seal=seal)
        if stage==until:break
    data=dict(protocol=SPEC,registration=registration,public_phases=out,
              candidate_at_last_stage=selection,orders=0,account_pnl=None)
    save(ROOT/f"paid_price_{t}_{until}.json.gz",data)
    print(t,until,"priced targets",sum(x is not None for p in prices.values() for x in p.values()),"selected",selection)


if __name__=="__main__":
    cli=ArgumentParser();cli.add_argument("t",type=int,choices=TIMES);cli.add_argument("until",choices=("decision","entry","exit"))
    args=cli.parse_args();verification(args.t,args.until)
