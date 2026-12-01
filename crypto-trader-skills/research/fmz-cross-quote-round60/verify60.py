"""Audit both authored strategy receipts and their cross-currency economic results."""
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D, localcontext
from pathlib import Path
import csv
import gzip
import json
import math

import orjson
from screen60 import ROOT, FIX, STEP, digest

CASH=FIX**2
LOT=FIX//1000
FEES=20


def load(name):
    return orjson.loads((ROOT/name).read_bytes())


def submit_args(strategy, a, b, state, rates, cfg):
    alo,ahi=a[1][0][0]/FIX*rates[0],a[2][0][0]/FIX*rates[0]
    blo,bhi=b[1][0][0]/FIX*rates[1],b[2][0][0]/FIX*rates[1]
    gate=(alo+bhi+blo+ahi)/4*.04
    aq0,aq1=a[1][0][1]/FIX,a[2][0][1]/FIX
    bq0,bq1=b[1][0][1]/FIX,b[2][0][1]/FIX
    avail=[(native/FIX, cash/CASH*rate) for (native,cash),rate in zip(state,rates,strict=True)]
    if alo-bhi > gate and min(aq0,bq1)>=.005:
        sell,buy=0,1
        px_sale,px_buy=alo,bhi
        visible=min(aq0,bq1)
    elif blo-ahi > gate and min(bq0,aq1)>=.005:
        sell,buy=1,0
        px_sale,px_buy=blo,ahi
        visible=min(bq0,aq1)
    else:
        return []
    if strategy==1257:
        px_sale=px_buy=(px_sale+px_buy)/2
        cash_qty=avail[buy][1]/px_buy
    else:
        px_sale-=cfg["slidePrice"]
        px_buy+=cfg["slidePrice"]
        budget_px=px_sale if sell==0 else px_buy
        cash_qty=avail[buy][1]*.8/budget_px
    if avail[sell][0] <= .005 or cash_qty <= .005:
        return []
    amount=min(visible,avail[sell][0],cash_qty,.2)
    return [(buy, 1, px_buy, amount), (sell,-1,px_sale,amount)]


def fee(value):
    return value*FEES//10000


def audit_fill(order,slices,chosen,caps,after):
    assert slices and sum(i["matched"] for i in slices)==order["q"]
    venue,side=order["venue"],order["side"]
    direction=1 if side<0 else 2
    sizes=dict(chosen[direction])
    offered=list(sizes)
    indexes=[]
    agg=0
    for fill in slices:
        price,n=int(fill["price"]),int(fill["matched"])
        assert fill["venue"]==venue and fill["side"]==side
        assert fill["time"]==order["time"] and fill["tick"]==order["tick"]
        assert prices_match(price,order["lim"],side)
        assert sizes[price]==fill["capacity"]
        assert fill["levelRevision"]<=chosen[0]<=order["time"]
        revision=(venue,side,price,fill["levelRevision"])
        caps[revision]+=n
        assert caps[revision]<=sizes[price]
        indexes.append(offered.index(price))
        value=price*n
        taken=fee(value)
        assert (int(fill["notional"]),int(fill["fee"]))==(value,taken)
        agg += n
        after[venue][0]+=side*n
        after[venue][1]-=side*value+taken
        assert min(after[venue])>=0
    assert indexes==sorted(set(indexes)) and agg==order["q"]


def prices_match(price,lim,side):
    return (price-lim)*side<=0


def native_match(strategy,job,tapes):
    name=f"native60-{strategy}-first.json"
    first=(ROOT/name).read_bytes()
    assert first==(ROOT/f"native60-{strategy}-repeat.json").read_bytes()
    replay=orjson.loads(first)
    assert replay["finalReason"]=="sample exhausted" and replay["now"]>=job["end_us_exclusive"]
    assert replay["job_sha256"]==digest(ROOT/"job60.json")
    assert replay["host_sha256"]==digest(ROOT/"run60.cjs")
    assert replay["source_sha256"]==job[str(strategy)]["source_sha256"]
    assert replay["counters"]["cancel"]==0
    assert replay["counters"]["workSleeps"]==22
    assert replay["counters"]["orderWaits"]==44
    assert replay["config"]["pricePrecisionA"]==5
    assert replay["config"]["pricePrecisionB"]==2
    anchor=job["fx_anchor"]["mid_quote"]
    rates=[anchor,1]
    baseline=[[r["coins"],int(r["cash"])] for r in replay["init"]]
    assert baseline==[[3*FIX,math.floor(10000/anchor*FIX)*FIX],[3*FIX,10000*CASH]]
    state=[list(x) for x in baseline]
    cache=[list(x) for x in baseline]

    by_tick,fill_map=defaultdict(list),defaultdict(list)
    for event in replay["orders"]:
        by_tick[event["tick"]].append(event)
    for event in replay["fills"]:
        fill_map[event["id"]].append(event)
    d,completed,samples,last=defaultdict(int),[],Counter(),0
    tick=replay["startTick"]
    receipt_position=1
    while tick<len(tapes[0]):
        raw_a,raw_b=tapes[0][tick],tapes[1][tick]
        cutoff=job["start_us"]+tick*STEP
        if not (raw_a and raw_b):
            tick+=1
            continue
        samples["poll"]+=1
        assert cutoff>=max(raw_a[0],raw_b[0])
        orders=by_tick[tick]
        expected=submit_args(strategy,raw_a,raw_b,cache,rates,replay["config"])
        assert len(expected)==len(orders)
        group=[]
        for order,(venue,side,lim,qty) in zip(orders,expected,strict=True):
            assert (order["id"],order["venue"],order["side"])==(receipt_position,venue,side)
            receipt_position+=1
            assert math.isclose(order["intro"],lim,rel_tol=0,abs_tol=1e-9)
            assert math.isclose(order["size"],qty,rel_tol=0,abs_tol=1e-10)
            precision=1000 if venue==0 else 1000000
            unit=math.floor(lim/rates[venue]*FIX+1e-6)
            assert order["lim"]==unit//precision*precision
            assert order["q"]==math.floor((qty*FIX+1e-6)/LOT)*LOT
            assert order["q"]>=500000
            chosen=(raw_a,raw_b)[venue]
            assert order["book_cut"]==chosen[0] and order["time"]==cutoff
            audit_fill(order,fill_map[order["id"]],chosen,d,state)
            group.append([order,fill_map[order["id"]]])
        if orders:
            assert orders[0]["q"]==orders[1]["q"] and sum(x[0] for x in state)==6*FIX
            completed.append((cutoff,tick,group))
            tick+=1
            last=0
        if cutoff-last>300_000_000:
            cache=[list(item) for item in state]
            last=cutoff
            samples["updated"]+=1
        tick+=2
    assert samples["poll"]==replay["counters"]["polls"]
    assert replay["counters"]["accountReads"]==[samples["updated"]+1]*2
    assert len(completed)==22 and receipt_position==45
    assert state==[[w["coins"],int(w["cash"])] for w in replay["final"]]
    assert sum(w[0] for w in state)==sum(w[0] for w in baseline)
    return {"receipt_sha":digest(ROOT/name),"ledger":replay,"pairs":completed,"initial":baseline,"final":state}


def fx_exec(btc_native_cash, levels):
    """Mark a native BTC cash difference against recorded executable FX ladders."""
    assert levels
    base=D(abs(btc_native_cash))/CASH
    remaining, quote=base,D(0)
    for p,q in levels:
        amount=min(D(q)/FIX,remaining)
        quote+=amount*D(p)/FIX
        remaining-=amount
        if not remaining:
            return quote if btc_native_cash>=0 else -quote
    raise AssertionError(f"Visible BTC/USDT conversion book lacks {remaining} BTC")


def draw(rows):
    acc=peak=worst=D(0)
    for p in rows:
        acc+=p
        peak=max(peak,acc)
        worst=max(worst,peak-acc)
    return worst


def value(job, native, fx):
    data=[]
    for t,tick,group in native["pairs"]:
        venue_cash=defaultdict(lambda:[0,0])
        for order,slices in group:
            assert order["q"]>=500000
            for fill in slices:
                v=venue_cash[fill["venue"]]
                v[0]-=fill["side"]*int(fill["notional"])
                v[1]+=int(fill["fee"])
        a,b=venue_cash[0],venue_cash[1]
        current=fx[tick]
        assert current[0]<=t
        quote_before=fx_exec(a[0],current[1 if a[0]>=0 else 2])+D(b[0])/CASH
        net_a=a[0]-a[1]
        quote_net=fx_exec(net_a,current[1 if net_a>=0 else 2])+D(b[0]-b[1])/CASH
        anchor=D(str(job["fx_anchor"]["mid_quote"]))
        fixed=D(net_a)/CASH*anchor+D(b[0]-b[1])/CASH
        data.append({"time_us":t,"gross":quote_before,"net":quote_net,"fee_value":quote_before-quote_net,
                     "fixed_net":fixed,"btc_cash_native":str(D(net_a)/CASH),
                     "fx_capture_us":current[0],"fx_book":current[1 if net_a>=0 else 2]})
    gross=sum(x["gross"] for x in data)
    net=sum(x["net"] for x in data)
    fees=sum(x["fee_value"] for x in data)
    fixed=sum(x["fixed_net"] for x in data)
    assert gross-fees==net
    init=native["initial"]
    last=native["final"]
    terminal=fx[-1]
    base_change=last[0][1]-init[0][1]
    terminal_mark=fx_exec(base_change,terminal[1 if base_change>=0 else 2])+D(last[1][1]-init[1][1])/CASH
    return {"pairs":data,"gross":gross,"net":net,"fees":fees,"fixed_anchor_reported_net":fixed,
            "gross_wins":sum(x["gross"]>0 for x in data),"net_wins":sum(x["net"]>0 for x in data),
            "gross_dd":draw(x["gross"] for x in data),"net_dd":draw(x["net"] for x in data),
            "terminal_current_fx_cash_delta":terminal_mark}


def quote_frame(file,path_order,needed):
    expected=iter(sorted(needed))
    cutoff=next(expected,None)
    recent=None
    matched=0
    with gzip.open(file,"rt",encoding="ascii",newline="") as stream:
        for row in csv.DictReader(stream):
            when=int(row["local_timestamp"])
            while cutoff is not None and cutoff<when:
                assert recent is not None
                record=needed[cutoff]
                assert int(recent["local_timestamp"])==record[0]
                for i,side in enumerate(path_order):
                    planned=record[i+1]
                    levels=[]
                    for j in range(5):
                        p,q=recent[f"{side}[{j}].price"],recent[f"{side}[{j}].amount"]
                        if p and int(D(q)*FIX)>0:
                            levels.append([int(D(p)*FIX),int(D(q)*FIX)])
                    assert levels==planned
                cutoff=next(expected,None)
                matched+=1
            if cutoff is None:
                break
            recent=row
        if cutoff is not None:
            raise AssertionError("Every raw raw depth witness must be followed by a chronological message")
    assert matched==len(needed)
    return matched


def raw_check(job,tapes,verification):
    ticks={tick for _,tick,_ in verification["pairs"]}
    report=[]
    for slot,(venue,sym) in enumerate(job["tapes"]):
        ref=job["depth_trades"][f"{job['scope']}/{venue}/{sym}/book_snapshot_5"]
        seen=quote_frame(ROOT/ref["file"],("bids","asks"),{
            job["start_us"]+tick*STEP:tapes[slot][tick] for tick in ticks})
        report.append({"slot":slot,"raw_rows_matched_at_fill_polls":seen})
    return report


def main():
    job=load("job60.json")
    for meta in (*job["quotes"].values(),*job["depth_trades"].values()):
        assert digest(ROOT/meta["file"])==meta["sha256"]
    tapes=[]
    for entry in job["prepared"]:
        file=ROOT/entry["name"]
        assert digest(file)==entry["sha256"]
        tapes.append(orjson.loads(gzip.decompress(file.read_bytes())))
    native = {i:native_match(i,job,tapes[:2]) for i in (1256,1257)}
    assert [p[0] for p in native[1256]["pairs"]]==[p[0] for p in native[1257]["pairs"]]
    assert native[1256]["ledger"]["fills"]==native[1257]["ledger"]["fills"]
    raw=raw_check(job,tapes,native[1257])
    with localcontext() as decimal_environment:
        decimal_environment.prec=48
        scores={i:value(job,q,tapes[2]) for i,q in native.items()}
    assert scores[1256]==scores[1257]
    receipt={"scopes":{i:{k:v for k,v in n.items() if k not in ("ledger","pairs")} for i,n in native.items()},
             "scores":scores,"raw_depth_sources_and_fx":raw,
             "input_job_sha256":digest(ROOT/"job60.json"),"verifier_sha256":digest(Path(__file__))}
    out=ROOT/"verified60.json"
    out.write_text(json.dumps(receipt,ensure_ascii=True,indent=2,default=str)+"\n",encoding="utf8",newline="\n")
    print({k:{a:str(b) for a,b in val.items() if a!="pairs"} for k,val in scores.items()},flush=True)
    print(raw,digest(out),flush=True)

if __name__=="__main__":
    main()
