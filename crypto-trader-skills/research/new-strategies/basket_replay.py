"""Simulate complete three-contract, four-market baskets on public Delta candles."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from collect import utc
from replay import day, summarize, valid

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT))
from crypto_skills.delta_plan import plan_batch

PRODUCTS = PROJECT / "runs/trade1/candidate-input-products.json"
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
RULES = ("common_discount", "relative_rotation", "trend_breadth")
PERIODS = {"may": 5, "june": 6, "july": 7, "september": 9, "october": 10, "november": 11}
CASH = D("136.80")
FEE, DRAG = D(".00059"), D(".00030")
BAR, HOLD = 300, 600


def decimal(x):
    return D(str(x))


def tick_price(value, tick, up):
    return (value / tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR) * tick


def levels(entry, tick, side):
    return (tick_price(entry * (1 - side * D(".01")), tick, side < 0),
            tick_price(entry * (1 + side * D(".02")), tick, side > 0))


def reserve(entries, prices, sides, products, cash, daily_loss):
    """Validate the fixed leverage choices with explicit side-aware loss and fees."""
    margin = risk = D(0)
    for order in entries:
        sym = order["symbol"]
        p, qty = prices[sym], D(order["quantity"])
        stop, target = levels(p, D(products[sym]["tick_size"]), sides[sym])
        conservative_fee = max(D(".001"), D(products[sym]["taker_commission_rate"]) *
                               D("1.18") + D(".0001"))
        turnover = (p + max(stop, target)) * qty
        fee_buffer = turnover * conservative_fee
        leg_risk = abs(stop - p) * qty + fee_buffer + turnover * DRAG + D(".50")
        if leg_risk > 10:
            return None
        risk += leg_risk
        margin += p * qty / order["leverage"] + fee_buffer
    if risk + daily_loss > 30 or margin > cash * D(".8"):
        return None
    return dict(planned_loss=float(risk), margin=float(margin))


def plan(history, sides, t, products, cash, daily_loss):
    """Use observed lagged closes and a modeled 3 bp half-spread for planning only."""
    if cash <= 0 or daily_loss >= 30:
        return None
    markets, prices = [], {}
    for sym in SYMBOLS:
        product = products[sym]
        bars = history[sym]
        mid = decimal(bars[-1]["close"])
        prices[sym] = mid
        value = D(product["contract_value"])
        turnover = sum(decimal(b["close"]) * decimal(b["volume"]) * value for b in bars)
        ticker = dict(product_id=product["id"], timestamp=t * 1_000_000,
                      turnover_usd=turnover, quotes=dict(best_bid=mid*(1-DRAG), best_ask=mid*(1+DRAG)))
        markets.append((product, ticker, {"side": sides[sym]}))
    batch = plan_batch(markets, t, cash, daily_loss, contracts=3)
    if batch["status"] != "planned":
        return None
    entries = batch["entries"]
    if {e["symbol"] for e in entries} != set(SYMBOLS) or len(entries) != 4:
        raise ValueError("Planner returned an incomplete cohort")
    # plan_batch is long-only. Its padded buy notional reserves leverage for both sides.
    # Apply the directional stop, both execution costs and a $0.50 contingency as well.
    padded = {e["symbol"]: max(prices[e["symbol"]], D(e["limit"])) for e in entries}
    checks = reserve(entries, padded, sides, products, cash, daily_loss)
    return (entries, checks) if checks is not None else None


def settle(tape, t, price, side, qty, tick):
    stop, target = levels(price, tick, side)
    for bar_time in (t, t+BAR):
        bar = tape.get(bar_time)
        if bar is None:
            return None
        if bar["volume"] == 0:
            continue
        first, low, high = (decimal(bar[k]) for k in ("open", "low", "high"))
        adverse, favorable = (low, high) if side > 0 else (high, low)
        if side * (first-stop) <= 0:
            px, when, reason = first, bar_time, "gap_stop"
        elif side * (first-target) >= 0:
            px, when, reason = target, bar_time, "gap_target"
        elif side * (adverse-stop) <= 0:
            px, when, reason = stop, bar_time + BAR, "stop"
        elif side * (favorable-target) >= 0:
            px, when, reason = target, bar_time + BAR, "target"
        else:
            continue
        break
    else:
        deadline = tape.get(t+HOLD)
        if deadline is None or deadline["volume"] <= 0:
            return None
        px, when, reason = decimal(deadline["open"]), t + HOLD, "deadline"
    turnover = (px + price) * qty
    return dict(entry=t, entry_price=float(price), side=side, quantity=float(qty),
                stop=float(stop), target=float(target), exit=when, reason=reason, exit_price=float(px),
                gross=float((px-price)*side*qty), fee=float(turnover*FEE), drag=float(turnover*DRAG))


def close_basket(tapes, t, orders, sides, products, cash, daily_loss):
    opening = {s: tapes[s].get(t) for s in SYMBOLS}
    missing = [s for s,b in opening.items() if b is None or b["volume"] <= 0]
    if missing:
        return "entry_unobservable", dict(symbols=missing)
    prices = {s: decimal(b["open"]) for s,b in opening.items()}
    actual = reserve(orders, prices, sides, products, cash, daily_loss)
    if actual is None:
        return "opening_budget_veto", {}
    legs, missing = [], []
    for order in orders:
        s = order["symbol"]
        leg = settle(tapes[s],t,prices[s],sides[s],D(order["quantity"]),D(products[s]["tick_size"]))
        if leg is None:
            missing.append(s)
        else:
            legs.append(dict(leg, symbol=s, leverage=order["leverage"]))
    if missing:
        return "exit_unobservable", dict(symbols=missing, observed_legs=legs, opening_reserve=actual)
    return "settled", dict(entry=t, exit=max(r["exit"] for r in legs), legs=legs, opening_reserve=actual,
                           **{k:sum(r[k] for r in legs) for k in ("gross", "fee", "drag")})


def screen(raw, first, end, products):
    from basket_rules import LOOKBACK, propose
    indexes, coverage = {}, {}
    for key in (*SYMBOLS, *("MARK:"+s for s in SYMBOLS)):
        rows = raw[key]
        normalized = [dict(r,volume=r.get("volume") or 0) if key.startswith("MARK:") else r for r in rows]
        indexes[key] = {r["time"]:r for r in normalized}
        if len(rows)!=len(indexes[key]) or any(r["time"]%BAR or not valid(r) for r in normalized):
            raise ValueError("Invalid candle series " + key)
        inside = [r for r in normalized if first <= r["time"] < end]
        coverage[key] = dict(expected=(end-first)//BAR, present=len(inside),
                             active=None if key.startswith("MARK:") else sum(r["volume"]>0 for r in inside))
    states = {k:dict(cash=CASH, busy=first, daily=defaultdict(D), counts=Counter(),
                     baskets=[], unresolved=[]) for k in RULES}
    common = Counter()
    for t in range(first,end-HOLD,BAR):
        if not t%3600 or t//3600 != (t+HOLD)//3600:
            common["funding_boundary_slots"] += 1
            continue
        tails = {s:[index.get(u) for u in range(t-LOOKBACK*BAR,t,BAR)] for s,index in indexes.items()}
        if any(None in bars for bars in tails.values()):
            common["missing_history_slots"] += 1
            continue
        history = {s:tails[s] for s in SYMBOLS}
        marks = {s:tails["MARK:"+s] for s in SYMBOLS}
        proposals = propose(history,marks)
        if set(proposals) != set(RULES):
            raise ValueError("Unexpected rule names")
        common["decision_slots"] += 1
        for name,sides in proposals.items():
            if sides is None:
                continue
            if set(sides)!=set(SYMBOLS) or any(v not in (-1,1) for v in sides.values()):
                raise ValueError("Invalid basket proposal")
            account = states[name]
            counts = account["counts"]
            counts["signals"] += 1
            if t < account["busy"]:
                counts["already_exposed_or_suspended"] += 1
                continue
            cash = account["cash"]
            daily_loss = max(D(0),-account["daily"][day(t+19800)])
            planned = plan(history,sides,t,products,cash,daily_loss)
            if planned is None:
                counts["planning_budget_or_market_veto"] += 1
                continue
            orders, pre = planned
            counts["planned_baskets"] += 1
            status, record = close_basket(indexes,t,orders,sides,products,cash,daily_loss)
            counts[status] += 1
            if status == "opening_budget_veto":
                continue
            if status != "settled":
                account["unresolved"].append(dict(record,entry=t,sides=sides,kind=status))
                if status == "exit_unobservable":
                    account["busy"] = end
                continue
            record.update(pretrade_reserve=pre, cash_before=float(cash), daily_loss_before=float(daily_loss))
            account["baskets"].append(record)
            account["busy"] = record["exit"]
            # Future accounting is never accessible until busy expires. Post each leg to its actual IST day.
            for leg in record["legs"]:
                net = decimal(leg["gross"])-decimal(leg["fee"])-decimal(leg["drag"])
                account["daily"][day(leg["exit"]+19800)] += net
                account["cash"] += net
            record["cash_after"] = float(account["cash"])
    out = {}
    for name, state in states.items():
        baskets = state["baskets"]
        legs = [leg for basket in baskets for leg in basket["legs"]]
        metrics = summarize(baskets,first,end,attempts=15)
        passes = (metrics["trades"] >= 30 and metrics["trading_days"] >= 10 and metrics["net_usd"] > 0
                  and metrics["stress_net_usd"] > 0 and metrics["lower_day_bootstrap_mean_usd"] > 0
                  and not state["unresolved"])
        out[name] = dict(basket_summary=metrics, leg_summary=summarize(legs,first,end,attempts=15),
                         cash_final=float(state["cash"]), counters=dict(state["counts"]), passes=passes,
                         baskets=baskets, unresolved=state["unresolved"])
    return dict(coverage=coverage, common=dict(common), rules=out)


def run(path):
    import basket_rules
    raw = json.loads(gzip.decompress(path.read_bytes()))
    product_data = json.loads(PRODUCTS.read_bytes())
    out = dict(capture_sha256=sha256(path.read_bytes()).hexdigest(),
               rules_sha256=sha256(Path(basket_rules.__file__).read_bytes()).hexdigest(),
               engine_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
               products_sha256=sha256(PRODUCTS.read_bytes()).hexdigest(),
               product_metadata_as_of=product_data["as_of"],
               starting_cash_usd=float(CASH), maximum_leverage=5, margin_share=.8,
               fee_each_side=float(FEE), drag_each_side=float(DRAG), blocks={})
    for label, rows in raw.items():
        start = utc(f"2026-{PERIODS[label]:02}-01")
        out["blocks"][label] = screen(rows,start,start+15*86400,product_data["products"])
    return out


def checks():
    products=json.loads(PRODUCTS.read_bytes())["products"]
    sides=dict(BTCUSD=1,ETHUSD=-1,SOLUSD=1,XRPUSD=-1)
    prices=dict(BTCUSD=50000,ETHUSD=1200,SOLUSD=30,XRPUSD=1)
    history={s:[dict(close=p,volume=100)] for s,p in prices.items()}
    t=300
    assert plan(history,sides,t,products,D("1"),D(0)) is None
    assert plan(history,sides,t,products,CASH,D("29.99")) is None
    orders,_=plan(history,sides,t,products,CASH,D(0))
    tapes={s:{u:dict(time=u,open=p,high=p,low=p,close=p,volume=3) for u in (t,t+BAR,t+HOLD)}
           for s,p in prices.items()}
    status,b=close_basket(tapes,t,orders,sides,products,CASH,D(0))
    assert status=="settled" and len(b["legs"])==4 and b["gross"]==0 and b["fee"]+b["drag"]>0
    tapes["BTCUSD"][t]["volume"]=0
    assert close_basket(tapes,t,orders,sides,products,CASH,D(0))[0]=="entry_unobservable"
    tapes["BTCUSD"][t]["volume"]=3
    del tapes["ETHUSD"][t+HOLD]
    status,b=close_basket(tapes,t,orders,sides,products,CASH,D(0))
    assert status=="exit_unobservable" and len(b["observed_legs"])==3
    assert sum(e["leverage"] > 5 for e in orders)==0
    tapes["BTCUSD"][t].update(high=52000,low=49000)
    assert settle(tapes["BTCUSD"],t,D(50000),1,D(".003"),D(".1"))["reason"]=="stop"
    tapes["ETHUSD"][t].update(high=1220,low=1150)
    assert settle(tapes["ETHUSD"],t,D(1200),-1,D(".03"),D(".05"))["reason"]=="stop"


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",type=Path,nargs="?")
    parser.add_argument("output",type=Path,nargs="?")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    if args.check:
        checks()
    elif args.capture and args.output:
        result=run(args.capture)
        args.output.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    else:
        parser.error("supply capture and output, or --check")
