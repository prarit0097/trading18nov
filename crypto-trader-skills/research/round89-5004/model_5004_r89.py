from dataclasses import dataclass
from csv import reader
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP
from pathlib import Path
from zipfile import ZipFile
import math
import json

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
H = 3600000
Q = H // 4
MIN = H // 60
CAPITAL = D(50000)
FEE = D("0.0001")
QTY_TICK = D("0.001")
LEVELS = {
    "S1": (-1, D("1.04"), 0), "S2": (-1, D("1.07"), 1), "S3": (-1, D("1.10"), 2),
    "L1": (1, D("0.96"), 0), "L2": (1, D("0.93"), 1), "L3": (1, D("0.90"), 2),
}


def ts(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1000)


def iso(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).isoformat()


START, END = ts("2023-10-22T16:00"), ts("2023-11-21T16:00")


def archived(pattern):
    for p in sorted(PUBLIC.glob(pattern)):
        with ZipFile(p) as z:
            for r in reader(z.read(z.namelist()[0]).decode().splitlines()):
                if r[0].isdigit():
                    yield int(r[0]), r


def prices(market, interval):
    return {t: tuple(D(x) for x in r[1:6]) for t, r in archived(f"{market}-{interval}-*.zip")}


def aggregate(rows):
    return rows[0][0], max(r[1] for r in rows), min(r[2] for r in rows), rows[-1][3], sum(r[4] for r in rows)


def synth(t, bar, scale):
    o, h, l, c = map(float, bar[:4])
    dots = []
    if o == h == l == c or (o == h and l == c) or (o == l and h == c):
        pass
    elif o == c and o in (l, h):
        dots.append((0.5, h if o == l else l))
    elif c in (h, l):
        dots.append((0.382, h if c == l else l))
    elif o in (h, l):
        dots.append((0.618, h if o == l else l))
    else:
        if c > o:
            vals = (o-(o-l)*.75, o-(o-l)*.5, l, l+(h-l)/3.0, l+(h-l)*(4/15.0),
                    h-(h-l)/3.0, h-(h-l)*(6/15.0), h, h-(h-c)*.75, h-(h-c)*.5)
        else:
            vals = (o+(h-o)*.75, o+(h-o)*.5, h, h-(h-l)/3.0, h-(h-l)*(4/15.0),
                    h-(h-l)*(2/3.0), h-(h-l)*(9/15.0), l, l+(c-l)*.75, l+(c-l)*.5)
        dots.extend(zip((k/30 for k in (2,4,6,10,12,16,18,23,25,27)), vals, strict=True))
    for frac, p in [(0, o), *dots, (.98, c)]:
        yield math.floor(t + Q * frac), D(math.floor(p * scale)) / scale


def tick(value, px):
    return value.quantize(px, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Order:
    id: str
    placement: int
    price: D
    size: D


def feed(market):
    official = prices(market, "1h")
    quarters = prices(market, "15m")
    schedule = {t: aggregate([quarters[t + i * Q] for i in range(4)]) for t in range(START-3*H, END, H)}
    rates = {}
    marks = prices("mark-" + market, "1h")
    for t, row in archived(f"{market}-fundingRate-*.zip"):
        at = t // H * H
        if START <= at < END:
            rates[at] = (D(row[2]), marks[at][0])
    assert len(rates) == 90
    return official, quarters, schedule, rates


def backtest(market, data, *, bar_basis="quarter", start_warmup=True, exit_mode="per_entry",
             use_fee_in_sizing=True, use_funding_in_sizing=False, round_size=ROUND_DOWN, relative_spread=D(0), touch_entry=False, touch_exit=False):
    scale = 10 if market == "BTCUSDT" else 100
    px = D(1) / scale
    native_hours, quarter, built_hours, rates = data
    chart = built_hours if bar_basis == "quarter" else native_hours
    orders, positions, queued_exits, tps = {}, {}, set(), {}
    cash_delta = D(0)
    closed_price, closed_fee, commission, funds = D(0), D(0), D(0), D(0)
    history, lots, funding = [], [], []
    period_curve = []

    def close(name, now, fill, reason):
        nonlocal closed_price, closed_fee, commission, cash_delta
        e, qty, opened = positions.pop(name)
        cost = qty * fill * FEE
        gross = LEVELS[name][0]*(fill - e)*qty
        entry_fee = qty * e * FEE
        closed_price += gross
        commission += cost
        closed_fee += cost + entry_fee
        cash_delta += gross - cost
        history.append({"action":"close", "name":name, "time":now, "price":fill,"qty":qty,"reason":reason})
        lots.append({"name":name,"entry_time":opened,"exit_time":now,"entry_price":e,
                     "exit_price":fill,"gross":gross,"qty":qty,"fees":entry_fee+cost})

    for hour in range(START, END, H):
        base = None
        if start_warmup or hour >= START + 3 * H:
            base = tick(sum(sum(chart[hour - j * H][:4]) for j in (1,2,3)) / 12, px)
        if base is not None:
            pnl_base = closed_price - (closed_fee if use_fee_in_sizing else 0) + (funds if use_funding_in_sizing else 0)
            pos_by_side = {s:sum(v[1] for k,v in positions.items() if LEVELS[k][0] == s) for s in (-1,1)}
            sizes = {s:(CAPITAL + pnl_base) / (base * (1 + s * D("-0.07"))) for s in (-1,1)}
            for name, (side, rate, gate) in LEVELS.items():
                units = (pos_by_side[side] / sizes[side]).quantize(D(1), rounding=ROUND_HALF_UP)
                if units <= gate:
                    orders[name] = Order(name,hour,tick(base*rate,px),sizes[side].quantize(QTY_TICK,rounding=round_size))
                if exit_mode == "per_entry" or name.endswith("3"):
                    tps[name] = base
                if name in positions and (chart[hour-H][3]-base)*side > 0:
                    queued_exits.add(name)

        for q in range(hour,hour+H,Q):
            for t,p in synth(q,quarter[q],scale):
                bid, ask = p - relative_spread * px, p + relative_spread * px
                if t == hour and hour in rates:
                    rate, mark = rates[hour]
                    carry = [(name, -LEVELS[name][0] * qnt * rate * mark) for name, (_,qnt,_) in positions.items()]
                    for name, change in carry:
                        cash_delta += change
                        funds += change
                        funding.append({"name":name,"time":t,"amount":change,"rate":rate,"mark":mark})

                for name in list(positions):
                    side = LEVELS[name][0]
                    if name in queued_exits:
                        close(name,t,bid if side>0 else ask,"strategy.close")
                    elif name in tps:
                        active=tps[name]
                        if side*(bid-active) >= 0 and side==1 or side*(ask-active) >=0 and side==-1:
                            close(name,t,(bid if side>0 else ask) if touch_exit else active,"attached_limit")
                queued_exits.clear()

                for name, order in list(orders.items()):
                    side = LEVELS[name][0]
                    if (side > 0 and ask > order.price) or (side < 0 and bid < order.price):
                        continue
                    orders.pop(name)
                    for previous in list(positions):
                        if LEVELS[previous][0] != side:
                            close(previous,t,bid if side < 0 else ask,"reverse")
                    if len(positions) >= 4 or name in positions:
                        continue
                    fill = (ask if side>0 else bid) if order.placement==t or touch_entry else order.price
                    exposure = float(sum(qnt*price for price,qnt,_ in positions.values()) + fill*order.size)
                    if exposure / 10 > float(CAPITAL + cash_delta):
                        raise ValueError("Margin check failed")
                    positions[name] = fill,order.size,t
                    cost = fill*order.size*FEE
                    commission+=cost
                    cash_delta-=cost
                    history.append({"action":"entry","name":name,"time":t,"price":fill,"qty":order.size,
                                    "order_price":order.price,"order_time":order.placement})
        unrealized = sum(LEVELS[name][0]*(chart[hour][3]-entry)*qty for name,(entry,qty,_) in positions.items())
        period_curve.append((hour+H-1,CAPITAL+cash_delta+unrealized))
    return {"closed_price_pnl":closed_price,"closed_fee":closed_fee,"all_fees":commission,"funding":funds,
            "gross":closed_price,"net":cash_delta,"ending_positions":positions,"fills":history,
            "orders_count":len(history),"closed_lots":lots,"funding_rows":funding,"equity_path":period_curve}


if __name__ == "__main__":
    result = {}
    for m in ("BTCUSDT","ETHUSDT"):
        inputs = feed(m)
        branches = {}
        for n, kwargs in {
            "primary": {}, "no_prehistory": {"start_warmup":False}, "venue_hour": {"bar_basis":"venue"},
            "gross_sizing": {"use_fee_in_sizing":False}, "including_funding": {"use_funding_in_sizing":True},
            "nearest_lots": {"round_size":ROUND_HALF_UP}, "last_exit_only": {"exit_mode":"last"},
            "one_tick_spread": {"relative_spread":D(1)},
            "entry_price_improvement": {"touch_entry":True},
            "exit_price_improvement": {"touch_exit":True},
            "both_price_improvements": {"touch_entry":True, "touch_exit":True},
            "gross_both_improvements": {"touch_entry":True, "touch_exit":True, "use_fee_in_sizing":False},
            "funding_both_improvements": {"touch_entry":True, "touch_exit":True, "use_funding_in_sizing":True},
            "same_id_priority_with_improvements": {"touch_entry":True, "touch_exit":True, "exit_mode":"last"},
        }.items():
            lane = backtest(m,inputs,**kwargs)
            print(m,n,{k:lane[k] for k in ("closed_price_pnl","all_fees","funding","net","orders_count","ending_positions")})
            branches[n]=lane
        result[m]=branches
    (ROOT/"r89-broker5004.json").write_bytes((json.dumps(result, separators=(",", ":"), default=str)+"\n").encode())

