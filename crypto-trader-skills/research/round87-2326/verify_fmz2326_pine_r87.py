"""Run the chart-evidenced rule in an independent pinned Pine compiler and broker."""
from decimal import Decimal as D
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from digitize_fmz2326_r87 import DAY, HOUR, ROOT, START, STOP, bars, digest
from replay_fmz2326_r87 import FEE, SEED, SOURCE_SHA, cost_funding

RUNTIME=Path(os.environ.get("FMZ2326_PINE_RUNTIME","E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
RUNTIME_SHA="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
FIELDS=("time","open","high","low","close","volume")

def build():
    source=ROOT/"fmz2326-publisher.md"
    assert digest(source)==SOURCE_SHA
    md=source.read_text(encoding="utf8")
    pine=re.search(r"(?ms)^\x60{3} pinescript\n(.+?)^\x60{3}",md)[1]
    original=re.sub(r"(?ms)^/\*backtest\n.*?^\*/\s*", "", pine)
    block="\n".join(next(x for x in original.splitlines() if re.match(rf"^{key}\s*=",x)) for key in (
        "udc","upl","ube","ubh","upb","pctP","pctCp","range",
        "pBarDn","pBarUp","dcc","pln","beh","blh","bee","ble","bullcnd","bearcnd",
    ))
    block=re.sub(r"\brange\b","candleRange",block)
    block=re.sub(r"\babs\(","math.abs(",block)
    block=block.replace(" or blfr","").replace(" or befr","").replace("pctP = input(66", "pctP = input.int(66")
    body=original.split("if(true )",1)[1].split(chr(10)+"barAlertDn =",1)[0]
    body="\n".join(x for x in body.splitlines() if x.strip() and not x.lstrip().startswith("//"))
    assert len(body.splitlines())==6
    body=body.replace("crossover(", "ta.crossover(").replace("crossunder(", "ta.crossunder(")
    source=(
        '//@version=5\nstrategy("FMZ 2326 chart-clock execution witness", overlay=true, initial_capital=50000, '
        'default_qty_type=strategy.fixed, default_qty_value=1, pyramiding=0, '
        'commission_type=strategy.commission.percent, commission_value=0.05)\n'
        'out1 = request.security(syminfo.tickerid, "1440", open, lookahead=barmerge.lookahead_on)\n'
        'out2 = request.security(syminfo.tickerid, "60", close, lookahead=barmerge.lookahead_off)\n'
        + block + f"\nif time >= {START}\n" + body
        + '\nplot(out1, "UTC daily open")\nplot(out2, "Hourly close")\nplot(bullcnd ? 1 : 0, "Bull pattern")\nplot(bearcnd ? 1 : 0, "Bear pattern")\n'
    )
    return original, source

def object_row(t,v):
    return dict(zip(FIELDS,[t,*map(float,v)], strict=True))

def main():
    assert digest(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_SHA
    sys.path.insert(0,str(RUNTIME))
    import pine_compat
    original, program=build()
    try:
        pine_compat.compile_script(original)
    except ValueError as e:
        original_failure=str(e).splitlines()[0]
    else:
        raise AssertionError("Expected the original mixed version to reject native compilation.")
    (ROOT/"fmz2326-clock-normalized.pine").write_text(program, encoding="utf8", newline="\n")
    engine={}
    replay=json.loads((ROOT/"fmz2326-replay-ledger.json").read_text(encoding="utf8"))
    for pair in ("BTCUSDT","ETHUSDT"):
        source=bars(pair,"1h")
        times=list(range(START-HOUR,STOP,HOUR))
        chart=[object_row(t,source[t]) for t in times]
        day_rows=[]
        for t in range(START//DAY*DAY,STOP,DAY):
            hh=[source[u] for u in range(t,t+DAY,HOUR)]
            data=(hh[0][0],max(x[1] for x in hh),min(x[2] for x in hh),hh[-1][3],sum(x[4] for x in hh))
            day_rows.append(object_row(t,data))
        symbol="BINANCE:"+pair
        request={
            "$chart":{"priceScale": 10 if pair=="BTCUSDT" else 100, "minMove":1, "pointValue":1,
                      "currency":"USDT","minContract":"0.001","quantityStep":"0.001"},
            f"{symbol}:1440":day_rows,
            f"{symbol}:60":chart,
        }
        result=pine_compat.run_script(program,chart,chart_symbol=symbol,chart_timeframe="60",request_bars=request)
        assert not result["diagnostics"] and not result["strategy"]["diagnostics"]
        plots={item["title"]:item["values"] for item in result["plots"]}
        for i,t in enumerate(times):
            assert plots["UTC daily open"][i]==float(source[t//DAY*DAY][0])
            assert plots["Hourly close"][i]==float(source[t][3])
        native=result["strategy"]
        independent=replay[pair]["hourly"]
        assert len(native["trades"])==len(independent["trades"]), (pair,len(native["trades"]),len(independent["trades"]))
        for closed,event in zip(native["trades"],independent["trades"],strict=True):
            assert (closed["entryTime"],closed["exitTime"])==(event["entry_time"],event["exit_time"]), (closed,event)
            assert closed["qty"]==event["side"] and closed["entryPrice"]==float(event["entry"]) and closed["exitPrice"]==float(event["exit"]), (closed,event)
            assert abs(D(str(closed["profit"]))-D(event["after"])) < D(".0000001"), (closed,event)
        realized=sum((D(str(e["profit"])) for e in native["trades"]),D(0))
        assert abs(realized-D(independent["stat"]["after"])) < D(".000001")
        assert len(native["orders"])==len(independent["orders"])
        for accepted, event in zip(native["orders"],independent["orders"],strict=True):
            side = "strategy.long" if event["side"] == 1 else "strategy.short"
            assert (accepted["time"],accepted["direction"],accepted["qty"],accepted["price"])==(
                event["fill_time"],side,event["qty"],float(event["price"])
            )
        assert native["position"][-1]["size"]==independent["stat"]["end_open"]["position"]["side"]
        assert native["position"][-1]["avgPrice"]==float(independent["stat"]["end_open"]["position"]["entry"])
        mark_by_index={m["barIndex"]:D(str(m["equity"])) for m in native["equity"]}
        for i, (bar_end, equity, *_) in enumerate(independent["marked"],1):
            assert bar_end==times[i]+HOUR
            funding_so_far=sum((D(c) for t,side,rate,mark,c in independent["funding"] if t<bar_end),D(0))
            assert abs(mark_by_index[i]+funding_so_far-D(equity)) < D(".000001")

        # Join the independent broker's position changes against native Binance settlement times.
        # At an exact timestamp tie the modeled settlement is processed first.
        tape = list(cost_funding(pair).values())
        all_expired = []
        for i, accepted in enumerate(native["orders"]):
            close = native["orders"][i+1]["time"] if i+1<len(native["orders"]) else STOP-1
            side = 1 if accepted["direction"] == "strategy.long" else -1
            charge = -side*sum((rate*mark for t,rate,mark in tape if accepted["time"]<t<=close),D(0))
            all_expired.append(charge)
        paid = [D(y["funding"]) for y in independent["trades"]]
        assert paid==all_expired[:-1]
        assert D(independent["stat"]["end_open"]["position"]["funding"])==all_expired[-1]
        assert sum(all_expired,D(0))==D(independent["stat"]["total_funding_charged_signed"])
        final_equity=mark_by_index[len(times)-1]+sum(all_expired,D(0))
        assert abs(final_equity-SEED-D(independent["stat"]["end_total_net_marked"]))<D(".000001")
        signed_transaction_fee=sum((D(str(y["qty"]))*D(str(y["price"]))*FEE for y in native["orders"]),D(0))
        assert signed_transaction_fee==D(independent["stat"]["total_fees_charged"])
        verified_prefixes = []
        for cutoff in (12,24,89,161,300,521,707,720):
            prefix=chart[:cutoff]
            horizon=prefix[-1]["time"]+HOUR
            # The last daily bar is intentionally clipped to the actual decision horizon.
            partial=[]
            for date_open in range(START//DAY*DAY,horizon,DAY):
                hh=[source[u] for u in range(date_open,min(date_open+DAY,horizon),HOUR)]
                data=(hh[0][0],max(x[1] for x in hh),min(x[2] for x in hh),hh[-1][3],sum(x[4] for x in hh))
                partial.append(object_row(date_open,data))
            options = {**request,f"{symbol}:1440":partial,f"{symbol}:60":prefix}
            reduced=pine_compat.run_script(program,prefix,chart_symbol=symbol,chart_timeframe="60",request_bars=options)
            assert not reduced["diagnostics"] and not reduced["strategy"]["diagnostics"]
            for item in reduced["plots"]:
                assert item["values"]==plots[item["title"]][:cutoff]
            assert reduced["strategy"]["orders"]==[e for e in native["orders"] if e["time"]<horizon]
            assert reduced["strategy"]["trades"]==[e for e in native["trades"] if e["exitTime"]<horizon]
            verified_prefixes.append({"hours_including_one_warmup":cutoff,"end":horizon,
                                      "orders":len(reduced["strategy"]["orders"])})
        engine[pair]={"orders":native["orders"],"trades":native["trades"],"plots":plots,
                      "program_sha256":digest(ROOT/"fmz2326-clock-normalized.pine"),
                      "fees_only_realized":str(realized),"end_position":native["position"][-1],
                      "end_equity_without_funding":native["equity"][-1],
                      "independent_closed_funding_signed":str(sum(paid,D(0))),
                      "independent_open_funding_signed":str(all_expired[-1]),
                      "independent_all_fees_positive":str(signed_transaction_fee),
                      "all_hour_end_equity_rows_reconciled":len(independent["marked"]), "causally_clipped_independent_prefixes":verified_prefixes}
        print(pair,"verified independent Pine trades",len(native["trades"]),"orders",len(native["orders"]),
              "net",independent["stat"]["net"],"signed closed funding",sum(paid,D(0)),flush=True)
    engine["strict_original_compile_error"]=original_failure
    engine["native_pine_runtime_sha256"]=RUNTIME_SHA
    (ROOT/"fmz2326-pine-independent.json").write_text(json.dumps(engine,separators=(",",":"))+"\n",encoding="utf8",newline="\n")

if __name__=="__main__":
    main()
