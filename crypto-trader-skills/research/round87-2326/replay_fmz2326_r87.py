"""Deterministic cash ledger for the FMZ screenshot-clock breakout witness."""
from datetime import UTC, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal as D
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from digitize_fmz2326_r87 import DAY, HOUR, MINUTE, ROOT, START, STOP, bars, digest, htf_events

SEED = D("50000")
FEE = D("0.0005")
SOURCE_SHA = "6f5756b59524762720aa7f5c760f4f3e56d7042059e9597081d639750e45f62c"


def instant(t):
    return datetime.fromtimestamp(t / 1000, UTC).isoformat()


def patterns(current, previous):
    o, h, l, c, _ = current
    po, ph, pl, pc, _ = previous
    wick = D(".66") * (h-l)
    inside = h < ph and l > pl
    long_body = abs(c-o) * 10 >= D(7) * (h-l) and h > l
    prev_long = abs(pc-po) * 10 >= D(7) * (ph-pl) and ph > pl
    midpoint = (po+pc)/2
    bull = (
        o > l+wick and c > l+wick,
        pc < po and prev_long and c > o and long_body and o <= pc and midpoint < c < po,
        po > pc and c > o and c <= po and h <= po and c-o < po-pc and inside,
        pc < po and c > o and c >= ph and o <= pc,
    )
    bear = (
        o < h-wick and c < h-wick,
        pc > po and prev_long and c < o and long_body and o >= pc and po < c < midpoint,
        pc > po and o > c and o <= pc and l >= po and o-c < pc-po and inside,
        pc > po and c < o and c <= pl and o >= pc,
    )
    return any(bull), any(bear)


def verify_active_source():
    p = ROOT/"fmz2326-publisher.md"
    assert digest(p) == SOURCE_SHA
    s = p.read_text(encoding="utf8")
    for guard in (
        "tim=input('1440')", "sim=input('370')",
        "request.security(syminfo.tickerid, tim, open)", 
        "request.security(syminfo.tickerid, sim, close)",
        'bullcnd = pBarUp or pln or blh or ble or blfr',
        'bearcnd = pBarDn or dcc or beh or bee or befr',
        'longCondition = crossover(out2,out1)',
        'shortCondition = crossunder(out2,out1)',
        "longCondition or close > out1 and bullcnd and strategy.position_size == 0",
        "shortCondition or close < out1 and bearcnd and strategy.position_size == 0",
        'ufb  = input(false', 'pctP = input(66',
    ):
        assert s.count(guard) == 1, guard
    block = s.split('bullcnd = pBarUp',1)[1]
    active = [x.strip() for x in block.splitlines() if x.strip() and not x.lstrip().startswith("//")]
    assert [x for x in active if "strategy.entry(" in x] == [
        'strategy.entry("long", strategy.long)', 'strategy.entry("short", strategy.short)'
    ]
    assert not any("strategy.close(" in x or "strategy.exit(" in x for x in active)


def cost_funding(pair):
    rows = json.loads((ROOT / f"funding-{pair}.json").read_text(encoding="utf8"))
    assert all(r["symbol"] == pair and D(r["markPrice"]) > 0 for r in rows)
    booking = {}
    for r in rows:
        ts = r["fundingTime"]
        slot = ts//HOUR*HOUR
        assert ts-slot in (0, 1) and slot not in booking
        booking[slot] = (ts, D(r["fundingRate"]), D(r["markPrice"]))
    assert sorted(booking) == list(range(START, STOP, 8*HOUR))
    return booking


def request_clock(hourly, base, span):
    if span == "hourly":
        return {t:r[3] for t,r in hourly.items()}
    return {t:r[span] for t,r in htf_events(base,hourly).items()}


def dd(curve):
    peak = SEED
    maximum = D(0)
    for val in curve:
        peak = max(peak, val)
        maximum = max(maximum, peak-val)
    return maximum


def run_case(pair, hourly, series, funding, fee=FEE, daily_shift=0, run_mode="next_open",
             starting_warm=True, funding_before_fill=True, delayed_quotes=None, slippage_bps=D(0)):
    assert all(t in hourly for t in range(START-HOUR, STOP, HOUR))
    position = pending = None
    orders, trades, marked, curve, conflict, realized_funding = [], [], [], [], [], []
    def daily(t):
        t -= daily_shift * HOUR
        return hourly[t//DAY*DAY+daily_shift*HOUR][0]
    prev = series[START-HOUR]-daily(START-HOUR) if starting_warm else None
    gross_total = fees_paid = funding_total = D(0)
    raw_all_cost = D(0)
    tick = D(".1") if pair == "BTCUSDT" else D(".01")

    def fill(side, signal_time, fill_time, price):
        nonlocal position, gross_total, fees_paid, raw_all_cost
        raw_quote = price
        if slippage_bps:
            rounding = ROUND_CEILING if side > 0 else ROUND_FLOOR
            price = (price * (1 + side*slippage_bps/10000)/tick).to_integral_value(rounding=rounding)*tick
        raw_entry_cost = abs(price-raw_quote)
        raw_all_cost += raw_entry_cost*(1 if position is None else 2)
        entry_fee = price*fee
        if position:
            closes = (price-position["entry"])*position["side"]
            fees = position["entry_fee"]+entry_fee
            carried = position["funding"]
            assert position["side"] == -side
            event = {
                "side": position["side"], "entry": position["entry"], "entry_time": position["entry_time"],
                "exit":price,"exit_time":fill_time,"gross":closes,"fees":fees,
                "after":closes-fees,"funding":carried,"net":closes-fees+carried,
                "adverse_price_cost":position["entry_price_cost"]+raw_entry_cost,
            }
            trades.append(event)
            gross_total += closes
            fees_paid += entry_fee
            cumulative = [sum((y[field] for y in trades),D(0)) for field in ("gross","after","net")]
            curve.append([SEED+x for x in cumulative])
        qty = 2 if position else 1
        fees_paid += entry_fee
        position = {"side": side,"entry_time": fill_time,"signal_time": signal_time,
                    "entry":price,"entry_fee":entry_fee,"funding":D(0),"entry_price_cost":raw_entry_cost}
        orders.append({"side":side,"qty":qty,"price":price,
                       "signal_time":signal_time,"fill_time":fill_time,"raw_price":raw_quote})

    def funding_mark(t):
        nonlocal funding_total
        if position and t in funding:
            actual_time, rate, mark = funding[t]
            charge = -position["side"] * rate * mark
            position["funding"] += charge
            funding_total += charge
            realized_funding.append([actual_time,position["side"],rate,mark,charge])

    for t in range(START, STOP, HOUR):
        candle = hourly[t]
        settle_before = t in funding and (delayed_quotes is not None or (funding[t][0] == t and funding_before_fill))
        if settle_before:
            funding_mark(t)
        if pending:
            if delayed_quotes is None:
                fill(*pending,t,candle[0])
            else:
                time = t+5*MINUTE
                fill(*pending,time,delayed_quotes[time][0])
        pending = None
        if not settle_before:
            funding_mark(t)
        level = daily(t)
        now = series[t]-level
        cross_up = prev is not None and now > 0 >= prev
        cross_down = prev is not None and now < 0 <= prev
        bull, bear = patterns(candle,hourly[t-HOUR]) if starting_warm or t>START else (False,False)
        c = candle[3]
        go_long = cross_up or (position is None and c > level and bull)
        go_short = cross_down or (position is None and c < level and bear)
        if go_long and go_short:
            conflict.append(t)
        else:
            side = 1 if go_long else -1 if go_short else 0
            if side and (position is None or position["side"] != side):
                if run_mode == "same_close":
                    fill(side,t+HOUR,t+HOUR-1,c)
                else:
                    pending = (side,t+HOUR)
        prev = now
        marked_pnl = (c-position["entry"])*position["side"] if position else D(0)
        equity = SEED+gross_total-fees_paid+funding_total+marked_pnl
        marked.append([t+HOUR, equity, c, abs(c) if position else D(0)])

    assert not conflict
    total = {field:sum((r[field] for r in trades),D(0)) for field in ("gross","fees","after","funding","net","adverse_price_cost")}
    assert total["net"] == total["after"]+total["funding"]
    assert total["after"] == total["gross"]-total["fees"]
    assert len(orders) == len(trades)+(position is not None)
    assert total["fees"]+(position["entry_fee"] if position else D(0)) == fees_paid
    assert total["funding"]+(position["funding"] if position else D(0)) == funding_total
    assert position and fees_paid+total["after"]-position["entry_fee"] == total["gross"]
    assert total["adverse_price_cost"]+position["entry_price_cost"] == raw_all_cost
    stat = {
        **total, "closed":len(trades), "fill_events":sum(x["qty"] for x in orders),
        "order_fills":len(orders), "first":instant(orders[0]["fill_time"]),
        "last":instant(orders[-1]["fill_time"]),
        "gross_wins":sum(r["gross"]>0 for r in trades),"fee_wins":sum(r["after"]>0 for r in trades),
        "net_wins":sum(r["net"]>0 for r in trades),
        "closed_dd":{key:dd([c[i] for c in curve]) for i,key in enumerate(("gross","fee","net"))},
        "end_open":{"position":position,"unrealized":marked_pnl,"unfilled_signal":pending},
        "worst_close_margin_surplus_at_unlevered_notional":min(e-exposure for t,e,p,exposure in marked),
        "marked_close_dd":dd([x[1] for x in marked]),"total_fees_charged":fees_paid,
        "total_funding_charged_signed":funding_total,"end_total_net_marked":marked[-1][1]-SEED,
        "exit_reason_counts":{"signal_reversal":len(trades)}, "marked_at":"last hourly candle close"
    }
    return {"stat":stat,"orders":orders,"trades":trades,"marked":marked,"funding":realized_funding}


def main():
    verify_active_source()
    results = {}
    for pair in ("BTCUSDT", "ETHUSDT"):
        hourly=bars(pair,"1h")
        sub=bars(pair,"5m")
        funding=cost_funding(pair)
        primary = run_case(pair,hourly,request_clock(hourly,sub,"hourly"),funding)
        profiles = {"hourly":primary}
        cases = [
            ("confirmed_370","confirmed",0,"next_open",True,FEE,True),
            ("projected_370_diagnostic","projected",0,"next_open",True,FEE,True),
            ("hourly_no_warm_start","hourly",0,"next_open",False,FEE,True),
            ("hourly_close_fill_diagnostic","hourly",0,"same_close",True,FEE,True),
            ("hourly_low_fee","hourly",0,"next_open",True,D(".0001"),True),
            ("hourly_funding_tie_post","hourly",0,"next_open",True,FEE,False),
            ("hourly_daily_utc8_boundary","hourly",-8,"next_open",True,FEE,True),
        ]
        for name,span,shift,mode,warm,fee,tie in cases:
            try:
                profiles[name]=run_case(pair,hourly,request_clock(hourly,sub,span),funding,fee,shift,mode,warm,tie)
            except AssertionError:
                if name!="projected_370_diagnostic" and name!="confirmed_370":
                    raise
                profiles[name]={"stat":{"unscored":"Conflicting first-position signal under this diagnostic request policy."}}
        for bps in (D(1),D(5)):
            profiles[f"hourly_slippage_{bps}bp"]=run_case(pair,hourly,request_clock(hourly,sub,"hourly"),funding,slippage_bps=bps)
        profiles["hourly_delayed_5m"]=run_case(pair,hourly,request_clock(hourly,sub,"hourly"),funding,delayed_quotes=sub)
        assert all(hourly[t][0]==sub[t][0] for t in range(START,STOP,HOUR))
        results[pair]=profiles
        for key,result in profiles.items():
            row=result["stat"]
            print(pair,key,*(str(row.get(x,"")) for x in ("closed","fill_events","gross","fees","funding","net","end_total_net_marked","unscored")),flush=True)
    (ROOT/"fmz2326-replay-ledger.json").write_text(json.dumps(results,separators=(",",":"),default=str)+"\n",encoding="utf8",newline="\n")


if __name__ == "__main__":
    main()
