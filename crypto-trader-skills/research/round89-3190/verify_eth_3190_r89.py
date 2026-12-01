"""Run the exact upstream script on the separately defined Bitstamp ETH transfer."""
from decimal import Decimal as D
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode=True
from replay_decimal_3190_r89 import cdd
from verify_primary_3190_r89 import DAY, FEE, ROOT, SOURCE_SHA, digest, write

RUNTIME=Path(os.environ.get("FMZ3190_PINE_RUNTIME","E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
RUNTIME_SHA="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"

def approx(a,b,tol=D(".00000005")):
    assert abs(D(str(a))-D(str(b)))<tol,(a,b)

def main():
    assert digest(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_SHA
    sys.path.insert(0,str(RUNTIME))
    import pine_compat
    source=ROOT/"tradingview-author.pine"
    assert digest(source)==SOURCE_SHA
    src=source.read_text(encoding="utf8")
    book=cdd("ethusd")
    fields=("time","open","high","low","close","volume")
    chart=[dict(zip(fields,(t,*map(float,book[t])),strict=True)) for t in sorted(book)]
    opts={"chart_symbol":"BITSTAMP:ETHUSD","chart_timeframe":"1D","request_bars":{
        "$chart":{"priceScale":100,"minMove":1,"pointValue":1,"currency":"USD","quantityStep":".000001","minContract":".000001"}}}
    def run(bars):
        full=pine_compat.run_script(src,bars,**opts)
        assert not full["diagnostics"] and not full["strategy"]["diagnostics"]
        return full["strategy"]
    w=run(chart)
    replay=json.loads((ROOT/"r89-3190-causal-replay.json").read_bytes())["eth"]["0.01"]
    net=0
    for observed,independent in zip(w["trades"],replay["closed"],strict=True):
        assert (observed["entryTime"],observed["exitTime"])==(independent["day"],independent["exit_day"])
        for a,b in (("entryPrice","fill"),("exitPrice","exit_fill")):
            approx(observed[a],independent[b])
        approx(observed["qty"],independent["side"]*D(independent["qty"]))
        approx(observed["profit"],independent["net"])
        net+=observed["profit"]
    for observed,independent in zip(w["orders"],replay["orders"],strict=True):
        assert (observed["time"],observed["id"])==tuple(independent[:2])
        approx(observed["qty"],independent[-1])
        approx(observed["price"],independent[-2])
    approx(net,replay["stats"]["net"])
    ending=replay["stats"]["end_open"]
    pos=w["position"][-1]
    approx(pos["size"],ending["side"]*D(ending["qty"]))
    approx(pos["avgPrice"],ending["fill"])
    approx(w["equity"][-1]["netProfit"],replay["stats"]["marked_net"])
    for eq,line in zip(w["equity"],replay["daily_equity"],strict=True):
        assert chart[eq["barIndex"]]["time"]==line[0]
        approx(eq["equity"],line[1])
    phases=[]
    for count in (410,530,707,885,1024,1803,2101):
        partial=run(chart[:count])
        horizon=chart[count-1]["time"]+DAY
        assert partial["orders"]==[row for row in w["orders"] if row["time"]<horizon]
        assert partial["trades"]==[row for row in w["trades"] if row["exitTime"]<horizon]
        phases.append({"size":count,"end_ms_exclusive":horizon,"order_count":len(partial["orders"])})
    write("r89-3190-eth-pine-independent.json",{
        "source_sha256":SOURCE_SHA,"runtime_sha256":RUNTIME_SHA,"candles_day_count":len(chart),
        "first_archived_day":chart[0]["time"],"last_archived_day":chart[-1]["time"],
        "orders":w["orders"],"closed_trades":w["trades"],"closed_count":len(w["trades"]),"net":replay["stats"]["net"],
        "all_daily_equity_rows":len(w["equity"]),"causal_prefix_checks":phases,
        "same_day_multiple_opposing_order_date_ms":replay["opposing_same_day_tickets"],
        "terminal_position":pos,"terminal_equity":w["equity"][-1],
    })
    print("Independent ETH normalized tape",len(w["orders"]),"orders",len(w["trades"]),"closed",len(w["equity"]),"equity rows",len(phases),"causal prefixes",flush=True)
if __name__=="__main__":
    main()
