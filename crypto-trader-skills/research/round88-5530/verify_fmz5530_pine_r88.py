"""Cross-check the dated R88 portable replay with an independent Pine broker and accounting joins."""
from bisect import bisect_right
from decimal import Decimal as D
import json
from math import isclose
from pathlib import Path
import os
import re
import sys

sys.dont_write_bytecode=True
from replay_fmz5530_r88 import DAY, FEE, FIRST_FULL, HOUR, PAIRS, ROOT, SEED, START, STOP, archives, funding, h, read_source, threshold_dw, write

RUNTIME=Path(os.environ.get("FMZ5530_PINE_RUNTIME", "E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
RUNTIME_HASH="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
FIELDS=("time","open","high","low","close","volume")

def build():
    raw=read_source()
    block=re.search(r"(?ms)^\x60{3} pinescript\n(.+?)^\x60{3}",raw)[1]
    original=re.sub(r"(?ms)^/\*backtest\n.*?^\*/\s*","",block)
    seq=[next(x for x in original.splitlines() if x.startswith(q)) for q in ("RSI_pm = ","RSI_ps = ","raw_RSI=","wma_RSI=","IF_RSI = ","resCustom = ","v=request.security")]
    source=(
        '//@version=5\nstrategy("FMZ 5530 documented rule", overlay=true, initial_capital=50000, '
        'default_qty_type=strategy.fixed, default_qty_value=1, pyramiding=0, '
        'commission_type=strategy.commission.percent, commission_value=0.05)\n'
        'IF(x) => math.sign(x) * (1-math.exp(-2*math.abs(x))) / (1+math.exp(-2*math.abs(x)))\n'
        +"\n".join(seq) + "\n"
        'golong = ta.crossover(v,0.8)\n'
        'goshort = ta.crossunder(v,-0.8)\n'
        f'if time >= {FIRST_FULL}\n'
        '    if golong\n'
        '        strategy.entry("Buy",strategy.long)\n'
        '    if goshort\n'
        '        strategy.entry("Sell",strategy.short)\n'
        'plot(v,"scope value")\nplot(ta.rsi(close,RSI_pm),"scope RSI")\nplot(golong ? 1 : 0,"scope buy")\nplot(goshort ? 1 : 0,"scope sell")\n'
    )
    source=source.replace('input(5,','input.int(5,').replace('input(1,','input.int(1,')
    source=source.replace('*(rsi(', '*(ta.rsi(').replace('=wma(', '=ta.wma(')
    source=source.replace('resCustom = input(title=', 'resCustom = input.timeframe(title=')
    return original,source

def main():
    assert h(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_HASH
    sys.path.insert(0,str(RUNTIME))
    import pine_compat
    original,program=build()
    diagnostic={}
    for name,source in [
        ("literal",original),
        ("v4_function_vocabulary_only",original.replace("request.security(","security(").replace("color=red","color=color.red").replace("color=green","color=color.green")),
    ]:
        try:
            pine_compat.compile_script(source)
        except ValueError as error:
            diagnostic[name]=str(error).splitlines()
        else:
            raise AssertionError("Literal Boolean operand must not silently become a numeric value.")
    assert all("numeric" in msg and "bool" in msg for msg in diagnostic["v4_function_vocabulary_only"]), diagnostic
    ref=ROOT/"fmz5530-normalized.pine"
    ref.write_text(program,encoding="utf8",newline="\n")
    package=json.loads((ROOT/"fmz5530-replay.json").read_bytes())["market"]
    all_runs={}
    for pair in PAIRS:
        independent=package[pair]
        chart=[]
        timestamps=[]
        for ts,items in independent["warm_chart"].items():
            t=int(ts)
            chart.append(dict(zip(FIELDS,[t,*map(float,items[:5])],strict=True)))
            timestamps.append(t)
        assert timestamps==list(range(FIRST_FULL-30*DAY,STOP,DAY))
        symbol="BINANCE:"+pair
        meta={"priceScale":10 if pair=="BTCUSDT" else 100,"minMove":1,"pointValue":1,
              "currency":"USDT","minContract":"0.001","quantityStep":"0.001"}
        def launch(src,data):
            keys={"$chart":meta,f"{symbol}:1440":data,f"{symbol}:D":data}
            out=pine_compat.run_script(src,data,chart_symbol=symbol,chart_timeframe="D",request_bars=keys)
            assert not out["diagnostics"] and not out["strategy"]["diagnostics"]
            return out
        report=launch(program,chart)
        literal_control=program.replace("ta.crossunder(v,-0.8)", "ta.crossunder(v,v < -0.8 ? 1.0 : 0.0)")
        bool_result=launch(literal_control,chart)
        assert report["strategy"]==bool_result["strategy"]
        values={o["title"]:o["values"] for o in report["plots"]}
        for i,t in enumerate(timestamps):
            s=str(t)
            expected=independent["rsi"].get(s)
            if expected is None:
                assert values["scope RSI"][i] is None and values["scope value"][i] is None
            else:
                assert isclose(values["scope RSI"][i],float(expected),rel_tol=1e-10,abs_tol=1e-10)
                assert isclose(values["scope value"][i],independent["transformed"][s],rel_tol=1e-10,abs_tol=1e-10)
            signal=independent["signals"].get(s,0)
            assert values["scope buy"][i]==(1 if signal==1 else 0)
            assert values["scope sell"][i]==(1 if signal==-1 else 0)
        broker=report["strategy"]
        model=independent["primary"]
        assert len(broker["trades"])==len(model["trades"])
        assert len(broker["orders"])==len(model["orders"])
        for a,b in zip(broker["orders"],model["orders"],strict=True):
            assert a["time"]==b["time"] and a["qty"]==b["qty"] and a["price"]==float(b["price"])
            assert a["direction"]==("strategy.long" if b["side"]>0 else "strategy.short")
        p=broker["position"][-1]
        assert p["size"]==model["stats"]["end_position"]["side"]
        assert p["avgPrice"]==float(model["stats"]["end_position"]["entry"])
        for a,b in zip(broker["trades"],model["trades"],strict=True):
            assert (a["entryTime"],a["exitTime"],a["qty"])==(b["entry_time"],b["exit_time"],b["side"])
            assert a["entryPrice"]==float(b["entry"]) and a["exitPrice"]==float(b["exit"])
            assert abs(D(str(a["profit"]))-D(b["after"]))<D(".0000001")
        marks,_=archives(pair,"mark")
        events,_=funding(pair,marks)
        exact=[]
        for i,a in enumerate(broker["orders"]):
            side=1 if a["direction"]=="strategy.long" else -1
            out=broker["orders"][i+1]["time"] if i+1<len(broker["orders"]) else STOP-1
            value=-side*sum((v[0]*v[1] for t,v in events.items() if a["time"]<t<=out),D(0))
            exact.append(value)
        assert exact[:-1]==[D(b["funding"]) for b in model["trades"]]
        assert exact[-1]==D(model["stats"]["end_position"]["funding"])
        comm=sum((D(str(a["qty"]))*D(str(a["price"]))*FEE for a in broker["orders"]),D(0))
        assert comm==D(model["stats"]["all_commissions_positive"])
        assert sum(exact,D(0))==D(model["stats"]["all_funding_signed"])
        fullfund=[D(a["cash"]) for a in model["funding"]]
        assert sum(fullfund,D(0))==sum(exact,D(0))
        ord_t=[a["time"] for a in broker["orders"]]
        equity_from_orders=[]
        position=0
        entry=None
        previous_order_time=None
        balance=SEED
        cursor=0
        funding_by_hour={}
        for t,e in events.items():
            due=t//HOUR*HOUR
            order_at=bisect_right(ord_t,t-1)-1
            if order_at>=0:
                side=1 if broker["orders"][order_at]["direction"]=="strategy.long" else -1
                funding_by_hour[due]=-side*e[0]*e[1]
        for t in range(START,STOP,HOUR):
            if cursor<len(ord_t) and ord_t[cursor]==t:
                receipt=broker["orders"][cursor]
                new_price=D(str(receipt["price"]))
                if position:
                    balance+=(new_price-entry)*position
                position=1 if receipt["direction"]=="strategy.long" else -1
                entry=new_price
                balance-=new_price*FEE*D(str(receipt["qty"]))
                cursor+=1
            balance+=funding_by_hour.get(t,D(0))
            price=marks[t][3]
            equity=balance+(price-entry)*position if position else balance
            equity_from_orders.append(equity)
        assert equity_from_orders==[D(r[1]) for r in model["marked"]]
        assert threshold_dw(equity_from_orders)==D(model["stats"]["marked_drawdown_hourly"])
        captures=[]
        for length in (42,58,93,141,182,256,312,397):
            subset=chart[:length]
            prefix=launch(program,subset)
            horizon=subset[-1]["time"]+DAY
            for plot in prefix["plots"]:
                assert plot["values"]==values[plot["title"]][:length]
            assert prefix["strategy"]["orders"]==[o for o in broker["orders"] if o["time"]<horizon]
            assert prefix["strategy"]["trades"]==[o for o in broker["trades"] if o["exitTime"]<horizon]
            captures.append([length,len(prefix["strategy"]["orders"]),horizon])
        host_witness = None
        if pair=="BTCUSDT":
            native_orders = [(D(str(a["price"]))+(D(".001") if a["direction"]=="strategy.long" else D("-.001")), D(str(a["qty"]))) for a in broker["orders"]]
            gross=sum(((b-a)*D(1 if broker["orders"][i]["direction"]=="strategy.long" else -1)
                       for i,((a,qa),(b,qb)) in enumerate(zip(native_orders,native_orders[1:]))),D(0))
            fees=sum((x*y*D(".0001") for x,y in native_orders),D(0))
            assert sum(qty for px,qty in native_orders)==133
            assert gross==D("5072.968") and fees==D("353.7891601") and native_orders[-1][0]*D(".1")==D("3662.1901")
            host_witness = {"closed_gross":gross,"fees_including_final_open":fees,"final_margin_10pct":native_orders[-1][0]*D(".1"),"fill_legs":133}
        all_runs[pair]={"orders":broker["orders"],"closed":broker["trades"],"prefixes":captures,
                       "same_scored_tape_for_explicit_bool_coercion":True,"hourly_equity_rows_compared":len(equity_from_orders),
                       "host_btc_witness":host_witness,"full_fees":comm,"closed_funding":sum(exact[:-1],D(0)),"unclosed_funding":exact[-1]}
        print(pair,"independent fills",len(broker["orders"]), "closed",len(broker["trades"]),
              "hourly equity",len(equity_from_orders),"prefixes",len(captures),flush=True)
    write("fmz5530-pine-independent.json",{"runtime":RUNTIME_HASH,"normalized_source_sha256":h(ref),
                                         "legacy_compile_diagnostic":diagnostic,"market":all_runs})
if __name__=="__main__":
    main()
