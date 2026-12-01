"""Replay the public FMZ prose specification and preserve literal-code diagnostics."""
import csv
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal as D
from hashlib import sha256
import json
from math import exp, tanh
import os
from pathlib import Path
import sys
from zipfile import ZipFile

sys.dont_write_bytecode = True
from fetch_fmz5530_r88 import API, BASE, MONTHS, PAIRS, ROOT, stamp

HOUR=3_600_000
DAY=24*HOUR
START=stamp(2022,11,13,16)
STOP=stamp(2023,11,19,16)
FIRST_FULL=stamp(2022,11,14)
FIRST_CUTOFF=stamp(2023,5,14)
SEED=D(50000)
FEE=D(".0005")
WARMUP=30
SOURCE_SHA="5c125dea008e6af98abbb053d77d3da81f93e9ba5ff5a6492a7816e2455d522a"
PNG_SHA="20a7a47679fae66bc5de54f6d45308231b4acd32d92d4f3a659a9255a8fd5653"
TRADES=Path(os.environ.get("FMZ5530_HOURLY_ARCHIVES","E:/coding/code/.pine-research/round11-pine-refs/public"))

def h(p):
    return sha256(p.read_bytes()).hexdigest()

def write(name,obj):
    (ROOT/name).write_text(json.dumps(obj,ensure_ascii=False,default=str,separators=(",",":"))+"\n",encoding="utf8",newline="\n")

def read_source():
    file=ROOT/"fmz5530-publisher.md"
    assert h(file)==SOURCE_SHA
    s=file.read_text(encoding="utf8")
    assert "A sell signal is generated when the indicator line breaks below -0.8 from above." in s
    assert s.count("crossunder(v,b)")==2
    assert all(x in s for x in (
        "RSI_pm = input(5", "RSI_ps = input(1", "raw_RSI=0.1*(rsi(close,RSI_pm)-50)",
        "wma_RSI=wma(raw_RSI,RSI_ps)*100","IF_RSI = IF(wma_RSI)",
        "IF(input)=>(exp(2*input)-1)/(exp(2*input)+1)","b=v<-0.8",
        'strategy.entry("Sell",strategy.short,when = goshort)',
        'start: 2022-11-14 00:00:00','end: 2023-11-20 00:00:00',
    ))
    return s

def archives(pair,kind):
    out={}
    receipts=[]
    months=(*MONTHS,"2023-02-24") if kind=="mark" else ("2022-10",*MONTHS)
    for mo in months:
        file=f"{pair}-1h-{mo}.zip"
        url=f"https://data.binance.vision/data/futures/um/monthly/klines/{pair}/1h/{file}"
        p=TRADES/file
        if kind=="mark":
            url=f"{BASE if len(mo)==7 else BASE.replace('/monthly/','/daily/')}/{pair}/1h/{file}"
            p=ROOT/f"mark-{file}"
        witness=p.with_suffix(".zip.CHECKSUM").read_text().split()
        assert witness[0]==h(p) and witness[-1].endswith(file)
        with ZipFile(p) as z:
            n,=z.namelist()
            for r in csv.reader(z.read(n).decode().splitlines()):
                if not r[0].isdigit():
                    continue
                t=int(r[0])
                assert t not in out and int(r[6])==t+HOUR-1
                o,hg,l,c,v=map(D,r[1:6])
                assert l<=min(o,c)<=max(o,c)<=hg
                out[t]=(o,hg,l,c,v)
        receipts.append({"filename":p.name,"sha256":witness[0],"url":url,"kind":kind})
    assert sorted(out)==list(range(min(out),max(out)+HOUR,HOUR))
    return out,receipts

def funding(pair,marks):
    fees={}
    receipts=[]
    for a,b in ((START,FIRST_CUTOFF),(FIRST_CUTOFF,STOP)):
        url=f"{API}?symbol={pair}&startTime={a}&endTime={b-1}&limit=1000"
        p=ROOT/f"funding-{pair}-{a}.json"
        rows=json.loads(p.read_bytes())
        for row in rows:
            t=row["fundingTime"]
            slot=t//HOUR*HOUR
            assert row["symbol"]==pair and a<=t<b
            assert 0 <= t-slot < 100 and t not in fees
            tape_mark=row.get("markPrice","")
            px=D(tape_mark) if tape_mark else marks[slot][0]
            assert px>0
            fees[t]=(D(row["fundingRate"]),px,"settlement_api" if tape_mark else "archived_hour_open_mark",marks[slot][0])
        receipts.append({"filename":p.name,"sha256":h(p),"url":url,"kind":"funding"})
    assert [t//HOUR*HOUR for t in sorted(fees)]==list(range(START,STOP,8*HOUR))
    return fees,receipts

def aggregate(rows,start,stop):
    ans={}
    for t in range(start//DAY*DAY,stop,DAY):
        visible=[rows[q] for q in range(max(t,start),min(t+DAY,stop),HOUR)]
        o,hg,l,c,v=zip(*visible,strict=True)
        ans[t]=(o[0],max(hg),min(l),c[-1],sum(v,D(0)),len(visible))
    return ans

def series(chart):
    rsis={}
    vals={}
    exact={}
    previous=None
    gains=[]
    losses=[]
    for t,r in chart.items():
        c=r[3]
        if previous is not None:
            move=c-previous
            gains.append(max(D(0),move))
            losses.append(max(D(0),-move))
        previous=c
        if len(gains)==5:
            up=sum(gains,D(0))/5
            dn=sum(losses,D(0))/5
        elif len(gains)>5:
            up=(up*4+gains[-1])/5
            dn=(dn*4+losses[-1])/5
        else:
            continue
        rsi=D(100)-D(100)/(1+up/dn) if dn else D(100)
        rsis[t]=rsi
        x=float((rsi-D(50))*10)
        vals[t]=tanh(x)
        try:
            e=exp(2*x)
        except OverflowError:
            exact[t]=None
        else:
            exact[t]=(e-1)/(e+1)
    return rsis,vals,exact

def identify(v,mode):
    signal={}
    for t,current in v.items():
        prev=v.get(t-DAY)
        if prev is None or current is None:
            continue
        long=current>.8 and prev<=.8
        if mode=="boolean_1_0":
            short=current<float(current<-.8) and prev>=float(prev<-.8)
        else:
            short=current<-.8 and prev>=-.8
        assert not (long and short)
        if long or short:
            signal[t]=1 if long else -1
    return signal

def threshold_dw(curve):
    peak=SEED
    maximum=D(0)
    for val in curve:
        peak=max(peak,val)
        maximum=max(maximum,peak-val)
    return maximum

def local_ledger(pair,chart,signals,tape,hour,mark,fee=FEE,delay=0,slip=0,fixed_slip=D(0)):
    orders=[]
    trades=[]
    funded=[]
    marked=[]
    position=None
    cash=D(SEED)
    all_commissions=D(0)
    all_funding=D(0)
    win_keys=("gross","after","net")
    realized={k:D(0) for k in win_keys}
    curves={k:[] for k in win_keys}
    tick=D(".1") if pair=="BTCUSDT" else D(".01")
    reversals={}
    for t,side in signals.items():
        if t not in chart:
            continue
        decision=t+DAY
        if chart[t][-1]==24 and START<=decision+delay*HOUR<STOP:
            reversals[decision+delay*HOUR]=(side,decision)
    funding_keys=list(sorted(tape))
    settled_by_slot={t//HOUR*HOUR:t for t in funding_keys}
    assert len(settled_by_slot)==len(tape)
    def settle(ts):
        nonlocal cash,all_funding
        if position is not None and ts is not None:
            rate,px,kind,proxy=tape[ts]
            settled=-position["side"]*px*rate
            position["funding"]+=settled
            all_funding+=settled
            cash+=settled
            funded.append({"timestamp":ts,"side":position["side"],"rate":rate,"price":px,"cash":settled,"price_kind":kind})
    for t in range(START,STOP,HOUR):
        settlement=settled_by_slot.get(t)
        if settlement==t:
            settle(settlement)
        if t in reversals:
            side,decision=reversals[t]
            if position is None or side!=position["side"]:
                raw=hour[t][0]
                rounding=ROUND_CEILING if side>0 else ROUND_FLOOR
                fill=(raw*(1+side*D(slip)/10000)/tick).to_integral_value(rounding=rounding)*tick if slip else raw
                assert not (slip and fixed_slip)
                fill+=fixed_slip*side
                charge=fill*fee
                qty=1 if position is None else 2
                if position is not None:
                    gross=(fill-position["entry"])*position["side"]
                    fees=charge+position["fee"]
                    record={
                        "side":position["side"],"entry_time":position["time"],"exit_time":t,"entry":position["entry"],
                        "exit":fill,"gross":gross,"fees":fees,"after":gross-fees,
                        "funding":position["funding"],"net":gross-fees+position["funding"],
                        "adverse_price_cost":position["adverse_price_cost"]+abs(fill-raw),
                    }
                    cash+=gross
                    trades.append(record)
                    for k in win_keys:
                        realized[k]+=record[k]
                        curves[k].append(SEED+realized[k])
                position={"side":side,"time":t,"entry":fill,"fee":charge,"funding":D(0),"adverse_price_cost":abs(fill-raw)}
                orders.append({"time":t,"signal_end":decision,"side":side,"qty":qty,"price":fill,"raw_price":raw})
                cash-=qty*charge
                all_commissions+=qty*charge
        if settlement is not None and settlement>t:
            settle(settlement)
        price=mark[t][3]
        marked_pnl=(price-position["entry"])*position["side"] if position else D(0)
        gross_notional=price if position else D(0)
        low=mark[t][2] if position and position["side"]==1 else mark[t][1]
        worst_mark=(low-position["entry"])*position["side"] if position else D(0)
        marked.append((t+HOUR,cash+marked_pnl,price,gross_notional,cash+worst_mark-mark[t][1] if position else cash))
    total={k:sum((r[k] for r in trades),D(0)) for k in ("gross","fees","after","funding","net","adverse_price_cost")}
    assert total["gross"]-total["fees"]==total["after"] and total["after"]+total["funding"]==total["net"]
    assert len(orders)==len(trades)+1 and position
    assert total["fees"]+position["fee"]==all_commissions
    assert total["funding"]+position["funding"]==all_funding
    assert cash==SEED+total["net"]-position["fee"]+position["funding"]
    stat={
        **total,"trades":len(trades),"lot_fill_events":sum(o["qty"] for o in orders),"orders":len(orders),
        "wins":{k:sum(x[k]>0 for x in trades) for k in win_keys},
        "closed_drawdown":{k:threshold_dw(curves[k]) for k in win_keys},
        "marked_drawdown_hourly":threshold_dw([x[1] for x in marked]),
        "minimum_hourly_conservative_margin_surplus_at_unlevered_notional":min(x[4] for x in marked),
        "end_position":position,"terminal_unrealized_at_mark":marked_pnl,"terminal_mark":price,
        "terminal_realized_all_cash_net_of_open_commission":cash-SEED,
        "terminal_marked_net":marked[-1][1]-SEED,"end_daily_trace_is_partial":chart[max(chart)][-1]<24,
        "all_commissions_positive":all_commissions,"all_funding_signed":all_funding,
        "funding_mark_proxy_events":sum(o["price_kind"]=="archived_hour_open_mark" for o in funded),
    }
    return {"stats":stat,"orders":orders,"trades":trades,"funding":funded,"marked":marked}


def main():
    read_source()
    manifest=[]
    market={}
    for pair in PAIRS:
        data,data_receipt=archives(pair,"trades")
        mark,mark_receipt=archives(pair,"mark")
        tape,funding_receipt=funding(pair,mark)
        manifest.extend(data_receipt+mark_receipt+funding_receipt)
        chart=aggregate(data,FIRST_FULL,STOP)
        assert len(chart)==371 and chart[max(chart)][-1]==16
        if pair=="BTCUSDT":
            assert chart[max(chart)]==tuple(map(D,("36580.90","36720.90","36380.00","36575.10","67761.394","16")))
        warm_chart=aggregate(data,FIRST_FULL-WARMUP*DAY,STOP)
        rsi,v,strict=series(warm_chart)
        diagnostics={"exact_exponent_nan_dates":[t for t,y in strict.items() if y is None and t>=FIRST_FULL]}
        spec=identify(v,"numeric")
        bool_signals=identify(v,"boolean_1_0")
        strict_spec=identify(strict,"numeric")
        diagnostics["changed_signal_for_stable_transform"] = sorted(t for t in set(spec)|set(strict_spec) if t>=FIRST_FULL and spec.get(t)!=strict_spec.get(t))
        diagnostics["literal_bool_numeric_coercion_signal_differences"] = sorted(t for t in set(spec)|set(bool_signals) if t>=FIRST_FULL and spec.get(t)!=bool_signals.get(t))
        assert not diagnostics["changed_signal_for_stable_transform"] and not diagnostics["literal_bool_numeric_coercion_signal_differences"]
        primary=local_ledger(pair,chart,spec,tape,data,mark)
        other={}
        for name,flags in (
            ("explicit_boolean_numeric_diagnostic",bool_signals),
            ("literal_exp_overflow_diagnostic",strict_spec),
            ("first_full_day_cold",identify(series(chart)[1],"numeric")),
            ("initial_8h_candle_cold",identify(series(aggregate(data,START,STOP))[1],"numeric")),
        ):
            other[name]=local_ledger(pair,chart,flags,tape,data,mark)
        for bps in (1,5):
            other[f"slippage_{bps}bp"]=local_ledger(pair,chart,spec,tape,data,mark,slip=bps)
        other["delay_1h"]=local_ledger(pair,chart,spec,tape,data,mark,delay=1)
        if pair=="BTCUSDT":
            host=local_ledger(pair,chart,spec,tape,data,mark,fee=D(".0001"),fixed_slip=D(".001"))
            z=host["stats"]
            assert (z["lot_fill_events"],z["gross"],z["all_commissions_positive"])==(133,D("5072.968"),D("353.7891601"))
            assert z["end_position"]["entry"]*D(".1")==D("3662.1901")
            status_snapshot=data[STOP-DAY][0]
            assert status_snapshot==D("36672") and status_snapshot-z["end_position"]["entry"]==D("50.099")
            z["publisher_position_pnl_price_witness"]=status_snapshot
            z["publisher_position_pnl_price_witness_utc"]=STOP-DAY
            z["publisher_native_estimated_returns"]=D("4249.329682961004")
            z["publisher_residual_vs_gross_open_pnl_and_fees"]=D("4249.329682961004")-D("5072.968")-D("50.099")+D("353.7891601")
            other["host_simulated_quote_as_recovered"]=host
        diagnostics["funding_api_mark_vs_hourly_mark_open_max_overlap_diff"]=max(abs(x[1]-x[3]) for x in tape.values() if x[2]=="settlement_api")
        diagnostics["warmup_signal_path_days_matching_30"]=[]
        common={t:y for t,y in spec.items() if t>=FIRST_FULL}
        for warm_days in range(1,45):
            alt=identify(series(aggregate(data,FIRST_FULL-warm_days*DAY,STOP))[1],"numeric")
            if {t:y for t,y in alt.items() if t>=FIRST_FULL}==common:
                diagnostics["warmup_signal_path_days_matching_30"].append(warm_days)
        market[pair]={"primary":primary,"other":other,"chart":chart,"warm_chart":warm_chart,
                      "rsi":rsi,"transformed":v,"signals":spec,"diagnostics":diagnostics}
        for name,case in [("primary",primary),*other.items()]:
            z=case["stats"]
            print(pair,name,z["trades"],z["gross"],z["fees"],z["funding"],z["net"],z["marked_drawdown_hourly"],flush=True)
        print(pair,diagnostics,flush=True)
    write("fmz5530-replay.json",{"manifest":manifest,"market":market})

if __name__=="__main__":
    main()
