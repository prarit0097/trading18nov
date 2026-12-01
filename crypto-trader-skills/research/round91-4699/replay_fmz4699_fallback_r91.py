"""Independent causal replay of the chart-evidenced FMZ #4699 hourly-close profile."""
from collections import deque
import csv
from datetime import datetime,UTC
from decimal import Decimal as D, ROUND_FLOOR
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).parent
HOUR=3600000
START=1696003200000
STOP=1698595200000
SOURCE_SHA="3d9d494e5eae2a98df238988c204ddfbb4091d40e1da7b81fa79fce33f60e1c3"
FMZ_SRC_SHA="377ddfdbd0aeeeb0a18550d2f357a50f034ab40810ceadb85c38aa1c4450ec6c"
RUNTIME_SHA="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
SRC='request.security("USI:PCC","D",close)'
TRADE_DIR=Path(os.environ.get("FMZ4699_HOURLY_ARCHIVES","E:/coding/code/.pine-research/round11-pine-refs/public"))
MARK_DIR=Path(os.environ.get("FMZ4699_MARK_ARCHIVES",str(ROOT.parents[1] / "round88" / "fmz5530")))
QUARTER_DIR=Path(os.environ.get("FMZ4699_QUARTER_ARCHIVES","E:/coding/code/.pine-research/round12/magnifier-next/2547-official"))
RUNTIME=Path(os.environ.get("FMZ4699_PINE_RUNTIME","E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
SEED=D(50000)
BUDGET=D(10000)
TICK=D(".001")
FEE=D(".0001")
MARKET="https://data.binance.vision/data/futures/um/monthly"
FUNDING="https://fapi.binance.com/fapi/v1/fundingRate"

def hash_(p):
    return sha256(p.read_bytes()).hexdigest()

def save(file,j):
    (ROOT/file).write_text(json.dumps(j,separators=(",",":"),ensure_ascii=False,default=str)+"\n",encoding="utf8",newline="\n")

def files(pair,kind):
    data={}
    manifest=[]
    config={
        "mark":(MARK_DIR,"1h","mark-","markPriceKlines",("2023-09","2023-10")),
        "trades":(TRADE_DIR,"1h","","klines",("2023-09","2023-10")),
        "quarter":(QUARTER_DIR,"15m","","klines",("2023-10",)),
    }
    folder,interval,prefix,remote,months=config[kind]
    for m in months:
        name=f"{pair}-{interval}-{m}.zip"
        p=folder/(prefix+name)
        sha=hash_(p)
        receipt=p.with_suffix(".zip.CHECKSUM").read_text().split()
        assert sha==receipt[0] and receipt[-1].endswith(name)
        with ZipFile(p) as z:
            f,=z.namelist()
            for row in csv.reader(z.read(f).decode().splitlines()):
                if row[0].isdigit():
                    t=int(row[0])
                    assert t not in data
                    data[t]=tuple(map(D,row[1:6]))
        manifest.append({"kind":kind,"sha256":sha,"url":f"{MARKET}/{remote}/{pair}/{interval}/{name}"})
    return data,manifest

def settle_rates(pair,mark):
    p=ROOT/f"funding-{pair}.json"
    data=json.loads(p.read_bytes())
    dictionary={}
    for r in data:
        ts=r["fundingTime"]
        anchor=ts//HOUR*HOUR
        assert r["symbol"]==pair and 0<=ts-anchor<100 and anchor not in dictionary
        mark_price=r.get("markPrice","")
        src="funding_api_mark" if mark_price else "official_hour_open_mark_proxy"
        dictionary[anchor]=(ts,D(r["fundingRate"]),D(mark_price) if mark_price else mark[anchor][0],src)
    assert sorted(dictionary)==list(range(START,STOP,8*HOUR))
    return dictionary,{"kind":"funding","url":FUNDING+f"?symbol={pair}&startTime={START}&endTime={STOP-1}&limit=1000","sha256":hash_(p)}

def down(vals):
    peak=SEED
    worst=percent=D(0)
    for x in vals:
        peak=max(peak,x)
        worst=max(worst,peak-x)
        percent=max(percent,(peak-x)/peak)
    return {"usdt":worst,"start_fraction":worst/SEED,"peak_fraction":percent}

def source():
    s=ROOT/"tradingview-author.pine"
    p=ROOT/"source-4699.md"
    assert hash_(s)==SOURCE_SHA and hash_(p)==FMZ_SRC_SHA
    code=s.read_text(encoding="utf8")
    assert code.count(SRC)==1
    assert all(s in code for s in (
        'ratio_sma_lookback_len = input.int(20','len = input.int(30','mult = input.float(1.5','SL = input.float(0.01',
        'CRV = input.float(3)','isBuy = ta.crossunder(ratio_sma, upperDeviation)',
        'isSL = (strategy.position_avg_price * (1.0 - SL) > low',
        'isTP = strategy.position_avg_price * (1 + TP) < high',
        'strategy.exit("SL",limit=close)','strategy.exit("TP",limit=close)',
    ))
    return code.replace(SRC,"close").replace("initial_capital=10000,","initial_capital=50000,")

def decision_series(data):
    prices=deque(maxlen=20)
    means=deque(maxlen=30)
    points={}
    before=None
    for t in range(START,STOP,HOUR):
        c=data[t][3]
        prices.append(c)
        if len(prices)<20:
            continue
        avg=sum(prices,D(0))/20
        means.append(avg)
        if len(means)<30:
            continue
        center=sum(means,D(0))/30
        sd=(sum(((x-center)**2 for x in means),D(0))/30).sqrt()
        gap=avg-center-D("1.5")*sd
        points[t]={"avg":avg,"center":center,"upper":center+D("1.5")*sd,
                   "lower":center-D("1.5")*sd,"buy":before is not None and gap<0<=before}
        before=gap
    return points

def model_fills(pair,candles,points):
    """Mirror the first eligible hourly timestamp with an active sell limit."""
    out=[]
    live=None
    active_exit=None
    buy_pending=None
    triggers=[]
    native_increment=D(".1") if pair=="BTCUSDT" else D(".01")
    for t in range(START,STOP,HOUR):
        o,hi,lo,c,_=candles[t]
        if buy_pending is not None:
            assert live is None
            units=(BUDGET/buy_pending[1]).quantize(TICK,rounding=ROUND_FLOOR)
            out.append({"time":t,"id":"Long","size":units,"trigger":buy_pending[0],"open":o,"priced":o})
            live=out[-1]
            buy_pending=None
        if active_exit:
            assert live is not None
            if hi>=active_exit[1]:
                price=max(o,active_exit[1])
                assert abs(price-o)<=native_increment
                out.append({"time":t,"id":active_exit[0],"size":live["size"],"trigger":active_exit[2],
                            "open":o,"priced":price,"submitted_limit":active_exit[1]})
                live=None
                active_exit=None
        if not live:
            if t in points and points[t]["buy"]:
                buy_pending=(t,c)
            continue
        gates=[]
        if live["priced"]*D(".99")>lo:
            gates.append("SL")
        if live["priced"]*D("1.03")<hi:
            gates.append("TP")
        for event in gates:
            # The first full-size exit reserves the position. The same ID updates its limit.
            if active_exit is None or active_exit[0]==event:
                active_exit=(event,c,t)
                triggers.append([t,event,c])
    return out,live,points,triggers

def engine(pair,candles,body):
    import pine_compat
    base=[dict(zip(("time","open","high","low","close","volume"),(t,*map(float,candles[t])),strict=True))
          for t in range(START,STOP,HOUR)]
    opts={"chart_symbol":"BINANCE:"+pair,"chart_timeframe":"60","request_bars":{"$chart":{
        "priceScale":10 if pair=="BTCUSDT" else 100,"minMove":1,"currency":"USDT","pointValue":1,
        "quantityStep":"0.001","minContract":"0.001"}}}
    obs='\nplot(isBuy?1:0,"Entry signal")\n'
    x=pine_compat.run_script(body+obs,base,**opts)
    assert not x["diagnostics"] and not x["strategy"]["diagnostics"]
    return x,base,opts

def approx(a,b,tol=D(".00000001")):
    assert abs(D(str(a))-D(str(b)))<tol,(a,b)

def audit_engine(ind,raw,prices):
    assert len(ind)==len(raw["strategy"]["orders"])
    for a,b in zip(ind,raw["strategy"]["orders"],strict=True):
        assert (a["time"],a["id"])==(b["time"],b["id"]),(a,b)
        approx(a["size"],b["qty"])
        approx(a["priced"],b["price"])
    z={a.get("title"):a["values"] for a in raw["plots"]}
    for t,p in prices.items():
        idx=(t-START)//HOUR
        assert z["Entry signal"][idx]==int(p["buy"])
        for i,k in enumerate(("avg","center","upper","lower")):
            y=raw["plots"][i]["values"][idx]
            approx(p[k],y)

def prefixes(body,base,opts,native):
    import pine_compat
    evidence=[]
    for n in (57,88,177,299,400,500,620,700):
        case=pine_compat.run_script(body,base[:n],**opts)
        assert not case["diagnostics"] and not case["strategy"]["diagnostics"]
        horizon=base[n-1]["time"]+HOUR
        assert case["strategy"]["orders"]==[o for o in native["strategy"]["orders"] if o["time"]<horizon]
        assert case["strategy"]["trades"]==[o for o in native["strategy"]["trades"] if o["exitTime"]<horizon]
        evidence.append({"bars":n,"epoch_end_exclusive":horizon,"orders":len(case["strategy"]["orders"])})
    return evidence

def independently_join_funding(trades, tail, tape):
    events=list(tape.values())
    for fill in [*trades,*([tail] if tail else [])]:
        a=fill["entry_time"]
        b=fill.get("exit_time",STOP-1)
        value=-fill["qty"]*sum((rate*mark for t,rate,mark,src in events if a<t<=b),D(0))
        assert value==fill["funding"]
    return sum((p["funding"] for p in trades),D(0))

def economic(model,mark,tape,commission,quote_offset):
    assert all(x["id"]=="Long" for x in model[::2])
    runs=[]
    cash=SEED
    equity=[]
    position=None
    all_fees=all_fund=D(0)
    fees_done=D(0)
    held_funding=[]
    fundcount=0
    events={o["time"]:o for o in model}
    assert len(events)==len(model)
    def carry(book):
        nonlocal cash,all_fund,fundcount
        if position:
            ts,rate,reference,src=book
            amt=-position["qty"]*rate*reference
            cash+=amt
            all_fund+=amt
            position["funding"]+=amt
            fundcount+=1
            held_funding.append([ts,amt,src])
    for t in range(START,STOP,HOUR):
        due=tape.get(t)
        if due and due[0]==t:
            carry(due)
        if t in events:
            row=events[t]
            size=row["size"]
            value=row["open"]
            if row["id"]=="Long":
                assert position is None
                entry=value+quote_offset
                pxfee=commission*entry*size
                position={"entry_time":t,"entry":entry,"qty":size,"funding":D(0),"entry_fee":pxfee}
                all_fees+=pxfee
                cash-=pxfee
            else:
                assert position["qty"]==size
                px=value-quote_offset
                new_fee=px*commission*size
                total_fees=new_fee+position["entry_fee"]
                gross=(px-position["entry"])*size
                runs.append({**position,"exit_time":t,"exit":px,"id":row["id"],"gross":gross,
                             "fees":total_fees,"after":gross-total_fees,"net":gross-total_fees+position["funding"]})
                cash+=gross-new_fee
                fees_done+=total_fees
                all_fees+=new_fee
                position=None
        if due and due[0]>t:
            carry(due)
        net=cash+(mark[t][3]-position["entry"])*position["qty"] if position else cash
        equity.append([t+HOUR,net])
    closed={name:sum((x[name] for x in runs),D(0)) for name in ("gross","fees","after","funding","net")}
    assert closed["fees"]==fees_done and closed["net"]==closed["after"]+closed["funding"]
    assert all_fees==closed["fees"]+(position["entry_fee"] if position else 0)
    assert all_fund==closed["funding"]+(position["funding"] if position else 0)
    dd={}
    wins={}
    for k in ("gross","after","net"):
        values=[x[k] for x in runs]
        wins[k]=len([y for y in values if y>0])
        dd[k]=down([SEED+sum(values[:i+1],D(0)) for i in range(len(values))])
    terminal=equity[-1][1]-SEED
    return {"closed":closed,"trades":runs,"win_count":wins,"closed_dd":dd,"held_funding":held_funding,
            "fund_events":fundcount,"marked_dd":down([x[1] for x in equity]),"terminal_marked_net":terminal,
            "terminal_position":position,"native_final_quote_mark":mark[STOP-HOUR][3],"equity_marked":equity}

def main():
    assert hash_(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_SHA
    sys.path.insert(0,str(RUNTIME))
    src=source()
    journal={}
    for pair in ("BTCUSDT","ETHUSDT"):
        data,a=files(pair,"trades")
        mark,b=files(pair,"mark")
        quarter,c=files(pair,"quarter")
        rates,receipt=settle_rates(pair,mark)
        f,open_position,points,guards=model_fills(pair,data,decision_series(data))
        native,base,opts=engine(pair,data,src)
        audit_engine(f,native,points)
        for o in f:
            assert o["open"]==quarter[o["time"]][0] and quarter[o["time"]][4]>=o["size"]
        proposal=economic(f,mark,rates,FEE,TICK)
        alt=economic(f,mark,rates,D(".0005"),TICK)
        closed_funding=independently_join_funding(proposal["trades"],proposal["terminal_position"],rates)
        assert proposal["closed"]["funding"]==closed_funding
        proof=prefixes(src,base,opts,native)
        market_notes={}
        if pair=="BTCUSDT":
            from_archive=json.loads((ROOT/"fmz-native-round83-4699-publisher-clock-evidence.json").read_bytes())
            native_arrows=from_archive["publisher_terminal_and_arrows_unscored"]["raster_long_and_close_arrows"]
            model_arrows={(o["time"],"long" if o["id"]=="Long" else "close") for o in f}
            assert all((x["utc_ms"],x["kind"]) in model_arrows for x in native_arrows)
            assert proposal["closed"]["gross"]==D("1373.01286")
            assert abs(proposal["closed"]["fees"]-D("20.11295836"))<=D(".00000001")
            assert len(proposal["trades"])==10 and len(f)==21
            assert round(100*proposal["closed_dd"]["net"]["start_fraction"],3)==D(".510")
            op=proposal["terminal_position"]
            margin=op["qty"]*op["entry"]*D(".1")
            bal=SEED+proposal["closed"]["net"]-op["entry_fee"]+op["funding"]-margin
            assert round(bal,1)==D("50349.4")
            market_notes={"author_reported_closed_gross":"1373.01286",
                          "author_reported_fees":"20.11295836",
                          "author_reported_estimated_return":"1348.750452223001",
                          "author_reported_free_usdt_1dp":"50349.4","fitted_10pct_margin_at_open":margin,
                          "calculated_free_usdt":bal,
                          "source_funding_reconciliation_difference":proposal["closed"]["net"]-D("1348.750452223001"),
                          "native_marker_matches":len(native_arrows)}
        assert len(f)==2*len(proposal["trades"])+(proposal["terminal_position"] is not None)
        journal[pair]={"manifest":a+b+c+[receipt],"fill_clocks":f,"trigger_log":guards,
                       "base_quote_model":proposal,"regular_taker_cost_control":alt,"independent_checks":{"prefixes":proof,"source_marked":market_notes}}
        print(pair,"orders",len(f),"closed",len(proposal["trades"]),"amounts",proposal["closed"],
              "ending",proposal["terminal_position"],flush=True)
    save("r91-4699-verified-fallback-ledger.json",journal)

if __name__=="__main__":
    main()
