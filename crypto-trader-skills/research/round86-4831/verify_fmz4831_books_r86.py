"""Independently verify fills, margin, commissions, and historical funding."""
from collections import defaultdict, deque
from decimal import Decimal as D, ROUND_DOWN
import json
from pathlib import Path
from verify_fmz4831_prints_r86 import ROOT,HOUR,START,STOP,aggregate,get_bars,sha

INITIAL=D(50_000)
RATE=D("0.0005")
STEP=D("0.001")
MARGIN=D("0.10")
EPS=D("0.0000001")
LONG_IDS={"Enter Long","Buy","BUY"}
SHORT_IDS={"Enter Short","Sell","SELL"}
BRACKET_IDS={"TP/SL BUY","TP/SL SELL"}


def dec(value):
    return D(str(value))


def qb(value):
    amount=dec(value).quantize(STEP)
    assert abs(amount-dec(value))<EPS,(value,amount)
    return amount


def near(a,b):
    return abs(a-b)<EPS


def data(mkt):
    h,m={},{}
    for mo in ("2024-12","2025-01","2025-02","2025-03"):
        h.update(get_bars(mkt,mo,"1h")[0])
        m.update(get_bars(mkt,mo,"1m")[0])
    return {i:h[i] for i in range(START,STOP,HOUR)},m


def needed(fifo, price, realized):
    gross=sum((x["qty"]*(price-x["price"]) for x in fifo),D(0))
    fees=sum((abs(x["qty"])*x["price"]*RATE for x in fifo),D(0))
    exposure=sum((abs(x["qty"])*price for x in fifo),D(0))
    return INITIAL+realized+gross-fees,exposure


def direction(order,current):
    key=order["id"]
    if key in LONG_IDS:return D(1)
    if key in SHORT_IDS:return D(-1)
    assert key.startswith("Close entry(s) order ") or key in BRACKET_IDS,order
    assert current
    return D(-1 if current>0 else 1)


def gross_at(*, p, x, q):
    return (x-p)*q


def book(mkt, res):
    native=res["outputs"]
    assert res["name"]=="hourly-local-basis"
    h,min1=data(mkt)
    orders=defaultdict(list)
    for order in native["orders"]:
        t=order["time"]
        assert START<=t<STOP and t%HOUR==0
        orders[t].append(order)
    chart=list(h.values())
    conditional_history, prefix_gates, unconditional_short = [], [], []
    for i, candle in enumerate(chart):
        history = chart[max(0,i-5):i]
        long_gate = i>=4 and candle[1]>max(row[1] for row in history)
        conditional_history.append(chart[i-1][2] if i and not long_gate else None)
        sampled = [p for p in conditional_history[max(0,i-4):i+1] if p is not None]
        local_short = i>=4 and not long_gate and bool(sampled) and candle[2]<min(sampled)
        full_short = i>=4 and not long_gate and candle[2]<min(row[2] for row in history)
        prefix_gates.append((long_gate,local_short))
        unconditional_short.append(full_short)
    hypothetical_full_window_misses = 0
    fill_checks=[]
    fifo=deque()
    trades=[]
    realized=D(0)
    min_headroom=INITIAL
    quantity_matches=0
    metrics=defaultdict(int)
    for ix,(t,candle) in enumerate(h.items()):
        def check():
            if fifo:
                for p in (candle[1],candle[2]):
                    e,n=needed(fifo,p,realized)
                    assert e-n*MARGIN>0,(mkt,t,p,e,n)
                    yield e-n*MARGIN
        for x in check():
            min_headroom=min(min_headroom,x)
        for order in orders[t]:
            assert order["barIndex"]==ix
            code=order["id"]
            price=dec(order["price"])
            grid=D("0.1") if mkt=="BTCUSDT" else D("0.01")
            assert near(price,price.quantize(grid))
            price=price.quantize(grid)
            current=sum((x["qty"] for x in fifo),D(0))
            side=direction(order,current)
            n=qb(order["qty"])
            assert n>0
            if code not in BRACKET_IDS:
                assert price==candle[0],(mkt,code,t,price,candle)
                actual_minute=t
            else:
                cells=[(s,v) for s,v in min1.items() if t<=s<t+HOUR and v[2]<=price<=v[1]]
                assert cells,(mkt,code,t,price,candle)
                actual_minute=cells[0][0]
            if code.startswith("Enter "):
                enterlong,entershort=prefix_gates[ix-1]
                assert enterlong if code=="Enter Long" else entershort,(t,code)
                hypothetical_full_window_misses+=code=="Enter Short" and not unconditional_short[ix-1]
            before,_=needed(fifo,price,realized)
            remainder=n
            opened=D(0)
            closed=D(0)
            while remainder>0 and fifo and fifo[0]["qty"]*side<0:
                first=fifo[0]
                quantity=min(remainder,abs(first["qty"]))
                signed=quantity if first["qty"]>0 else -quantity
                gross=gross_at(p=first["price"],x=price,q=signed)
                fees=quantity*(first["price"]+price)*RATE
                after=gross-fees
                realized+=after
                trades.append({
                    "entry_bar_index":first["index"],"entry_clock_ms":first["clock"],"entry_price":str(first["price"]),
                    "exit_bar_index":ix,"exit_clock_ms":actual_minute,"exit_parent_hour_ms":t,"exit_price":str(price),
                    "entry_id":first["id"],"exit_id":code,"qty":str(signed),"gross":str(gross),
                    "fee":str(fees),"after_fees":str(after),
                })
                first["qty"]-=signed
                remainder-=quantity
                closed+=quantity
                if not first["qty"]:
                    fifo.popleft()
            if remainder:
                assert code in LONG_IDS|SHORT_IDS,order
                # Use immediately pre-order equity for the cash-to-quantity check.
                target=(before/(price*(1+RATE))).quantize(STEP,rounding=ROUND_DOWN)
                quantity_matches+=target==remainder
                fifo.append({"qty":side*remainder,"price":price,"clock":actual_minute,"index":ix,"id":code})
                opened=remainder
            fill_checks.append({"clock_ms":actual_minute,"source_id":code,"qty":str(n),"opened":str(opened),
                                "closed":str(closed),"price":str(price),"reference":"hourly archive open" if code not in BRACKET_IDS else "public minute touched"})
            metrics[code]+=1
            for x in check():
                min_headroom=min(min_headroom,x)
    assert len(trades)==len(native["trades"]),(len(trades),len(native["trades"]))
    for a,b in zip(trades,native["trades"],strict=True):
        assert (a["entry_bar_index"],a["exit_bar_index"],a["entry_id"])==(b["entryBarIndex"],b["exitBarIndex"],b["id"]),(a,b)
        for v,q in [("entry_price","entryPrice"),("exit_price","exitPrice"),("qty","qty"),("after_fees","profit")]:
            assert near(D(a[v]),dec(b[q])),(a,b,v,q)
    last_mark=chart[-1][3]
    last_equity,ex=needed(fifo,last_mark,realized)
    assert near(last_equity,dec(native["equity"][-1]["equity"]))
    size=sum((x["qty"] for x in fifo),D(0))
    assert near(size,dec(native["position"][-1]["size"]))
    unrl=last_equity-INITIAL-realized
    return {"closed":trades,"unsettled":list(fifo),"fills":fill_checks,
            "checked_margin_headroom_minimum":str(min_headroom),"terminal_fee_only_equity":str(last_equity),
            "terminal_unrealized_after_entry_fee":str(unrl),"terminal_mark":str(last_mark),
            "source_full_size_formula_match_count":quantity_matches,"unconditional_prefix_short_gate_misses":hypothetical_full_window_misses,"counts":dict(metrics)}


def encode(val):
    if isinstance(val,D):return str(val)
    raise TypeError(type(val).__name__)


def main():
    model=json.loads((ROOT/"fmz4831-r86-replay.json").read_bytes())
    case={}
    for market,r in model.items():
        x=book(market,r["runs"][0])
        case[market]=x
        print(market,len(x["fills"]),len(x["closed"]),len(x["unsettled"]),"min free margin",x["checked_margin_headroom_minimum"],
              "exact quote sizing",x["source_full_size_formula_match_count"],"counts",x["counts"],flush=True)
    (ROOT/"fmz4831-r86-independent-books.json").write_text(json.dumps(case,default=encode,indent=2)+"\n",encoding="utf8",newline="\n")

if __name__=="__main__":
    main()
