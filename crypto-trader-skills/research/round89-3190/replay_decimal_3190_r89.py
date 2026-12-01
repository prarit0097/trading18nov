"""Causal Decimal source replay of the authored stop and reversal mechanics."""
import csv
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR
import json
from pathlib import Path
import sys
sys.dont_write_bytecode=True

from verify_primary_3190_r89 import DAY, FEE, INITIAL, ROOT, digest, drawdown, market_bars, publisher, write

TEST_START=1483228800000
TEST_STOP=1699920000000
DECISION_YEARS=365
QTY_STEP=D(".000001")
EXIT_FRACTION=D(".06")
CDD_BTC_SHA="ed70e575780ed850b338ee73c7b63069221e2586468afa21bdbced4989a8d517"
CDD_ETH_SHA="e579b8bfa884ba1bacd3c48ae733ae71df6d0d46a50ac059cec57a6f82cf6647"
SOURCE_WINDOW="2017-01-01 to 2023-11-14 UTC (end exclusive)"

def cdd(pair):
    p=ROOT/f"bitstamp-cdd-{pair}.csv"
    assert digest(p)=={"btcusd":CDD_BTC_SHA,"ethusd":CDD_ETH_SHA}[pair]
    with p.open(encoding="utf8",newline="") as stream:
        assert stream.readline().startswith("https://www.CryptoDataDownload.com")
        return {1000*int(r["unix"]): tuple(D(r[k]) for k in ("open","high","low","close"))+(D(0),)
                for r in csv.DictReader(stream) if int(r["unix"])*1000 < TEST_STOP}

def ordered_candles(data):
    relevant={k:v for k,v in data.items() if k<TEST_STOP}
    assert sorted(relevant)==list(range(min(relevant),TEST_STOP,DAY))
    return relevant

def level_floor(d):
    return int(d//400)

def ledger(data,tick,quantity_step=QTY_STEP):
    """Daily inputs are already closed before next daily open order processing."""
    data=ordered_candles(data)
    cash=capital_ref=INITIAL
    allocation=D(950)
    pending={}
    order_log=[]
    positions=[]
    daily_equity=[]
    position=None
    last_closed=0
    overlap=[]
    in_bubble=False
    def close(price,t,entry_class):
        nonlocal position,cash,last_closed
        entry=position
        assert entry is not None
        gross=entry["qty"]*entry["side"]*(price-entry["fill"])
        fee=entry["qty"]*FEE*price
        accumulated_fee=fee+entry["entry_fee"]
        realized=gross-accumulated_fee
        cash+=gross-fee
        positions.append({**entry,"exit_fill":price,"exit_day":t,"gross":gross,"fees":accumulated_fee,"net":realized,"exit_kind":entry_class})
        last_closed=entry["side"]
        position=None
    for day in sorted(data):
        o,h,l,c,_=data[day]
        if pending:
            if len(pending)>1:
                overlap.append(day)
            for side,(qty,stop,source) in pending.items():
                if position and side==position["side"]:
                    continue
                fill=(o/tick).to_integral_value(rounding=ROUND_HALF_UP)*tick+side*3*tick
                executed=qty+(position["qty"] if position else D(0))
                if position:
                    close(fill,day,"ROC/opposite entry")
                fee=fill*FEE*qty
                cash-=fee
                position={"day":day,"side":side,"qty":qty,"fill":fill,"entry_fee":fee,"stop":stop,"signal_cause":source}
                order_log.append([day,"Long" if side>0 else "Short",fill,executed])
            pending={}
        if position:
            sign=position["side"]
            s=position["stop"]
            hit=l<=s if sign>0 else h>=s
            if hit:
                reference=min(o,s) if sign>0 else max(o,s)
                rounding=ROUND_FLOOR if sign>0 else ROUND_CEILING
                price=(reference/tick).to_integral_value(rounding=rounding)*tick-sign*3*tick
                order_log.append([day,("Long" if sign>0 else "Short")+" Risk Managment",price,position["qty"]])
                close(price,day,"Protective stop")
        pos=position["side"] if position else 0
        daily_equity.append((day,cash+position["qty"]*pos*(c-position["fill"]) if position else cash))
        if day-372*DAY not in data:
            continue
        roc=lambda day: D(100)*(data[day][3]/data[day-DECISION_YEARS*DAY][3]-1)
        r=[roc(t) for t in (day-2*DAY,day-DAY,day)]
        if r[2]>180 and not in_bubble:
            in_bubble=True
        if r[2]<0 and in_bubble:
            in_bubble=False
        if day<TEST_START:
            continue
        if cash>capital_ref+400:
            levels=level_floor(cash-capital_ref)
            allocation+=levels*200
            capital_ref+=levels*400
        elif cash<capital_ref-400:
            levels=level_floor(capital_ref-cash)
            allocation-=levels*200
            capital_ref-=levels*400
        sides={}
        if pos<=0 and r[0]<=0<r[1] and r[2]>0:
            sides[1]="365-day positive ROC after cross"
        if pos>=0 and r[0]>=0>r[1] and r[2]<0:
            sides[-1]="365-day negative ROC after cross"
        if pos>=0 and in_bubble and r[1]>=180>r[2] and all(roc(day-i*DAY)>180 for i in range(1,8)):
            sides[-1]="Bubble reversal after seven prior closes above threshold"
        if pos==0 and last_closed:
            sides[-last_closed]="Opposite of most recent stopped position"
        for side,source in sides.items():
            assert allocation>0 and c>0
            qty=(allocation/c).quantize(quantity_step,rounding=ROUND_FLOOR)
            pending[side]=(qty,c*(1-side*EXIT_FRACTION),source)
    assert position
    val={key:sum((x[key] for x in positions),D(0)) for key in ("gross","fees","net")}
    assert val["gross"]-val["fees"]==val["net"]
    assert cash==INITIAL+val["net"]-position["entry_fee"]
    ending={**position,"mark":data[max(data)][3],"unrealized_gross":daily_equity[-1][1]-cash}
    return {"stats":{**val,"gross_wins":sum(p["gross"]>0 for p in positions),"net_wins":sum(p["net"]>0 for p in positions),
                     "gross_dd":drawdown(p["gross"] for p in positions),"net_dd":drawdown(p["net"] for p in positions),
                     "marked_dd":drawdown(row[1]-prev[1] for prev,row in zip(daily_equity,daily_equity[1:])),
                     "closed":len(positions),"end_open":ending,"marked_net":daily_equity[-1][1]-INITIAL},
            "orders":order_log,"closed":positions,"daily_equity":daily_equity,"opposing_same_day_tickets":overlap}

def main():
    btc=market_bars()
    second=cdd("btcusd")
    btc[1595808000000]=(second[1595808000000][0],*btc[1595808000000][1:])
    result=ledger(btc,D(1))
    public=publisher()
    known=json.loads((ROOT/"r89-3190-native-accounting.json").read_bytes())
    native=known["verified"]
    for actual,modeled in zip(native["trades"],result["closed"],strict=True):
        expect=(actual["entry_time"],actual["exit_time"],D(actual["entry"]),D(actual["exit"]),D(actual["qty"]),D(actual["net"]))
        truth=(modeled["day"],modeled["exit_day"],modeled["fill"],modeled["exit_fill"],modeled["qty"],modeled["net"])
        assert expect==truth,(expect,truth)
    for observed,estimated in zip(native["price_checks"]["events"],result["orders"],strict=True):
        t,order_id,price,qty=estimated
        actual=public["native_filled_orders"][observed["index"]]
        assert (observed["ts"],actual["id"],D(observed["native_price"]),D(observed["quantity"]))==(t,order_id,price,qty),(observed,estimated)
    assert not result["opposing_same_day_tickets"]
    assert result["stats"]["end_open"]["qty"]==D(native["end_open"]["qty"])
    assert (result["stats"]["end_open"]["day"],result["stats"]["end_open"]["fill"])==(native["end_open"]["entry_time"],D(native["end_open"]["entry"]))
    verdict=len(result["closed"])
    print("BTC exact author parity",verdict,"of",len(native["trades"]),"closed",len(result["orders"]),"order fills",result["stats"]["net"],flush=True)
    eth={}
    for tick in (D(".01"),D("1"),D(".0000001")):
        eth[str(tick)]=ledger(cdd("ethusd"),tick)
        p=eth[str(tick)]["stats"]
        print("ETH transfer",tick,p["closed"],p["gross"],p["fees"],p["net"],p["net_wins"],flush=True)
    write("r89-3190-causal-replay.json",{"native_comparison_exact_closed":verdict,"btc":result,"eth":eth})

if __name__=="__main__":
    main()
