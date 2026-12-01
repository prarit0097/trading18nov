"""Independent regression and causally ordered FMZ venue-simulation reconstruction."""
import csv
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_FLOOR
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

sys.dont_write_bytecode=True
from probe_fmz3828_r92 import ROOT, HOUR, START, STOP, RUNTIME, RUNTIME_SHA, candles, dt, h, launch, save, source

SEED=D(49999)
WARM=300
FEE=D(".0003")
Q=D(".001")
BAND=D(2)
TICKS={"BTCUSDT":D(".1"),"ETHUSDT":D(".01")}
KNOWN_ASSET_FILES=(
    ("BTCUSDT","2024-12-24"),("BTCUSDT","2024-12-29"),("BTCUSDT","2025-01-07"),
    ("BTCUSDT","2025-01-08"),("ETHUSDT","2025-01-07"),
)
FUNDING_API="https://fapi.binance.com/fapi/v1/fundingRate"

def populations(market):
    t=list(range(START-WARM*HOUR,STOP,HOUR))
    c=[market[z][3] for z in t]
    v=[market[z][4] for z in t]
    assert all(vol>0 for vol in v)
    feats=[[c[j],v[j],c[j-1] if j else None,c[j]*v[j],(v[j]+1).ln()] for j in range(len(t))]
    residual=[]
    vals={}
    gain=loss=D(0)
    for i in range(1,len(t)):
        ch=c[i]-c[i-1]
        new_gain=max(ch,D(0))
        new_loss=max(-ch,D(0))
        if i<=14:
            gain+=new_gain/14
            loss+=new_loss/14
        else:
            gain=(gain*13+new_gain)/14
            loss=(loss*13+new_loss)/14
        if i<300:
            continue
        rsi=D(100)-D(100)/(1+gain/loss) if loss else D(100)
        ff=feats[i-299:i+1]
        average=sum(c[i-299:i+1],D(0))/300
        deviations=[z[0]-average for z in ff]
        pred=average
        for j,feature in enumerate(zip(*ff,strict=True)):
            fm=sum(feature,D(0))/300
            dx=[x-fm for x in feature]
            variance=sum((x*x for x in dx),D(0))
            if variance:
                cov=sum((x*y for x,y in zip(dx,deviations,strict=True)),D(0))
                pred+=cov/variance*dx[-1]
        residual.append(c[i]-pred)
        if len(residual)<50:
            continue
        last=residual[-50:]
        avg_r=sum(last,D(0))/50
        std=(sum(((x-avg_r)**2 for x in last),D(0))/50).sqrt()
        up=pred+BAND*std
        lo=pred-BAND*std
        side=1 if c[i]<lo and rsi<30 else -1 if c[i]>up and rsi>70 else 0
        vals[t[i]]={"predict":pred,"upper":up,"lower":lo,"rsi":rsi,"signal":side,"raw_factor":c[i]}
    return vals

def verify_plots(market,ours,native):
    plots={p.get("title"):p["values"] for p in native["plots"]}
    for t,rec in ours.items():
        j=(t-START)//HOUR+WARM
        for k,title in (("predict","PredictedPrice"),("upper","Üst Band"),("lower","Alt Band"),("rsi","RSI"),
                        ("raw_factor","External SWAP")):
            d=abs(D(str(plots[title][j]))-rec[k])
            assert d<D(".00001"),(dt(t),k,d)
        assert int(plots["Long action"][j])==int(rec["signal"]==1)
        assert int(plots["Short action"][j])==int(rec["signal"]==-1)
    return len(ours)

def funding(pair):
    p=ROOT/f"funding-{pair}.json"
    out={}
    for r in json.loads(p.read_bytes()):
        t=r["fundingTime"]
        z=t//HOUR*HOUR
        assert r["symbol"]==pair and 0<=t-z<100 and z not in out and D(r["markPrice"])>0
        out[z]={"raw_time":t,"rate":D(r["fundingRate"]),"mark":D(r["markPrice"])}
    assert sorted(out)==list(range(START,STOP,8*HOUR))
    return out,{"filename":p.name,"sha256":h(p),"url":FUNDING_API+f"?symbol={pair}&startTime={START}&endTime={STOP-1}&limit=1000"}

def account(pair,market,vals,tape,fee=FEE):
    pos=None
    queued=None
    fills=[]
    trades=[]
    frame=[]
    cash=SEED
    tick=TICKS[pair]
    for t in range(START,STOP,HOUR):
        o,hi,lo,c,v=market[t]
        if t in tape and pos:
            d=tape[t]
            fund=-pos["side"]*pos["qty"]*d["rate"]*d["mark"]
            cash+=fund
            pos["funding"]+=fund
            pos["fundings"].append({**d,"signed_cash":fund})
        if queued is not None:
            assert pos is None,(pair,t,queued,pos)
            price=o+queued*tick
            q=(2*cash/price).quantize(Q,rounding=ROUND_FLOOR)
            assert q>0 and q<v
            cost=price*q*fee
            cash-=cost
            fill={"time":t,"kind":"market_entry","qty":q,"price":price,"quote_reference":o,"side":queued}
            fills.append(fill)
            pos={"time":t,"qty":q,"price":price,"side":queued,"entry_fee":cost,"funding":D(0),"fundings":[]}
            queued=None
        if pos and t>pos["time"]:
            side=pos["side"]
            sl=pos["price"]*(1-D(".03")*side)
            tp=pos["price"]*(1+D(".05")*side)
            sl_exec=lo if side>0 else hi
            tp_exec=hi if side>0 else lo
            hit_sl=(sl-sl_exec)*side>=0
            hit_tp=(tp_exec-tp)*side>=0
            assert not (hit_sl and hit_tp)
            if hit_sl or hit_tp:
                threshold=sl if hit_sl else tp
                through_open=(threshold-o)*side>=0 if hit_sl else (o-threshold)*side>=0
                witness=o if through_open else sl_exec if hit_sl else tp_exec
                price=witness-side*tick
                q=pos["qty"]
                gross=(price-pos["price"])*q*side
                out_fee=price*q*fee
                fees=out_fee+pos["entry_fee"]
                cash+=gross-out_fee
                kind="stop_market" if hit_sl else "take_profit_limit"
                fund=pos["funding"]
                fills.append({"time":t,"kind":kind,"qty":q,"price":price,"side":-side,"threshold":threshold,
                              "quote_reference":witness,"open_gap":through_open})
                trades.append({**pos,"exit_time":t,"exit_price":price,"gross":gross,"fees":fees,
                                "after":gross-fees,"net":gross-fees+fund,"kind":kind})
                pos=None
        wish=vals.get(t,{}).get("signal",0)
        if wish and not pos:
            queued=wish
        if wish and pos and wish!=pos["side"]:
            raise AssertionError("Unexpected terminal reversal. This scoped matching policy requires a direct bracket exit.")
        mtm=(c-pos["price"])*pos["qty"]*pos["side"] if pos else D(0)
        frame.append([t+HOUR,cash+mtm])
    sums={k:sum((x[k] for x in trades),D(0)) for k in ("gross","fees","after","funding","net")}
    assert sums["after"]+sums["funding"]==sums["net"]
    assert sums["gross"]-sums["fees"]==sums["after"]
    assert abs(cash-SEED-sums["net"]-(pos["funding"]-pos["entry_fee"] if pos else 0))<D("1e-20")
    return {"trades":trades,"orders":fills,"lines":frame,"totals":sums,"terminal":pos,"final_event_pending":queued}

def dd(row):
    peak=SEED
    loss=relative=D(0)
    for equity in row:
        peak=max(peak,equity)
        loss=max(loss,peak-equity)
        relative=max(relative,(peak-equity)/peak)
    return {"absolute":loss,"fraction_of_start":loss/SEED,"peak_fraction":relative}

def stats(result):
    detail={}
    wins={}
    for k in ("gross","after","net"):
        values=[o[k] for o in result["trades"]]
        detail[k]=dd([SEED+sum(values[:i+1],D(0)) for i in range(len(values))])
        wins[k]=sum(x>0 for x in values)
    return {"closed_drawdown":detail,"win_counts":wins,"marked_dd":dd([point[1] for point in result["lines"]])}

def verify_finance(result,tape):
    for x in result["trades"]:
        book=[(t,ev) for t,ev in tape.items() if x["time"]<t<=x["exit_time"]]
        f=-x["side"]*x["qty"]*sum((ev["rate"]*ev["mark"] for t,ev in book),D(0))
        assert f==x["funding"]
    return sum((r["funding"] for r in result["trades"]),D(0))

def verify_minute_files(pair,orders,market):
    cases=[]
    for o in orders:
        when=o["time"]
        day=dt(when)[:10]
        assert (pair,day) in KNOWN_ASSET_FILES
        name=f"{pair}-1m-{day}.zip"
        loc=ROOT/name
        proof=loc.with_suffix(".zip.CHECKSUM").read_text().split()
        assert h(loc)==proof[0] and proof[-1].endswith(name)
        with ZipFile(loc) as ar:
            x,=ar.namelist()
            minute=[(int(r[0]),*map(D,r[1:6])) for r in csv.reader(ar.read(x).decode().splitlines()) if r[0].isdigit() and when<=int(r[0])<when+HOUR]
        assert [x[0] for x in minute]==list(range(when,when+HOUR,60000))
        op,hh,ll,c,vol=market[when]
        assert (minute[0][1],max(r[2] for r in minute),min(r[3] for r in minute),minute[-1][4])==(op,hh,ll,c)
        if o["kind"]=="market_entry" or o["open_gap"]:
            assert o["quote_reference"]==minute[0][1]
            chosen=minute[0]
            earliest=when
        else:
            positive=o["side"]==1
            condition=(lambda x:x[2]>=o["threshold"]) if positive==(o["kind"]=="stop_market") else (lambda x:x[3]<=o["threshold"])
            earliest=next(x[0] for x in minute if condition(x))
            chosen=next(x for x in minute if o["quote_reference"] in x[1:5])
            assert earliest<=chosen[0]
        assert chosen[5]>=o["qty"]
        cases.append({"order_hour":when,"kind":o["kind"],"qualifying_minute":earliest,"quote_witness_minute":chosen[0],
                      "quote":o["quote_reference"],"archive_sha":proof[0],
                      "archive_url":f"https://data.binance.vision/data/futures/um/daily/klines/{pair}/1m/{name}"})
    return cases

def main():
    assert h(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_SHA
    sys.path.insert(0,str(RUNTIME))
    src=source()
    output={}
    for pair in TICKS:
        market,archive=candles(pair)
        calc=populations(market)
        compatibility=launch(pair,market,market,src,WARM,"0.03")
        n=verify_plots(market,calc,compatibility)
        tape,fund_archive=funding(pair)
        a=account(pair,market,calc,tape)
        alt=account(pair,market,calc,tape,D(".0005"))
        price_input=verify_minute_files(pair,a["orders"],market)
        assert verify_finance(a,tape)==a["totals"]["funding"]
        assert [(x["time"],x["side"]) for x in a["orders"] if x["kind"]=="market_entry"]==[
            (x["time"],1 if x["id"]=="Long" else -1) for x in compatibility["strategy"]["orders"] if x["id"] in ("Long","Short")
        ]
        if pair=="BTCUSDT":
            assert len(a["trades"])==2 and a["terminal"] is None
            assert [x["price"] for x in a["orders"]]==list(map(D,("98243.4","93300.2","97915.5","94480.6")))
            assert [x["qty"] for x in a["orders"]]==list(map(D,("1.017","1.017","1.125","1.125")))
            assert a["totals"]["gross"]==D("1162.9719") and a["totals"]["fees"]==D("123.37363611")
        output[pair]={"archives":archive,"funding_archive":fund_archive,"baseline":a,
                      "default_engine_order_stat":compatibility["strategy"]["orders"],"independently_reconciled_bands":n,
                      "guard_price_minutes":price_input,"baseline_stats":stats(a),
                      "higher_fee_case":alt,"higher_fee_stats":stats(alt)}
        print(pair,len(a["trades"]),a["totals"],[str(x["qty"]) for x in a["orders"]],"funded DD",stats(a)["closed_drawdown"]["net"],flush=True)
    save("r92-3828-verified-market-ledger.json",output)
if __name__=="__main__":
    main()
