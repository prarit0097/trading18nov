"""Read-only, protected Delta quote evaluation for the fixed reopening roster."""
from collections import defaultdict
from decimal import Decimal as D, InvalidOperation
from hashlib import sha256
from itertools import chain, product
import json
from pathlib import Path

from aligned_pair_checks import COINS, options, provider_bounds
from basket_replay import CASH, levels, reserve
from roster_books_ioc import inspect
from vol_queue_path import after_trigger, lower_at_host, one_leg, sequence_bad

PIN = "37e327c178e6508a36966c5b47ab1f1b67e1930f7e9e4645ad49717379bb5307"
BASE = D(".00089")
STRESS = D(".001335")


def normalize(wire, reference):
    """Project the original public packets to the existing mark-path row format."""
    books, marks, controls = defaultdict(list), defaultdict(list), []
    rows = wire.splitlines()
    if not rows or not wire.endswith(b"\n"):
        raise ValueError("No complete public callback tape")
    previous = None
    for i, line in enumerate(rows):
        q = json.loads(line)
        if q["seq"] != i or previous is not None and (
                q["ms"] < previous["ms"] or q["mono_us"] < previous["mono_us"]):
            raise ValueError("Missing or unordered public callbacks")
        if abs((q["ms"]*10**6-reference[0])-(q["mono_us"]*1000-reference[1])) > 10**7:
            raise ValueError("Public callback wall/monotonic clock discontinuity")
        previous = q
        if q["e"] != "delta":
            continue
        m, kind = q["msg"], q["kind"]
        base = dict(received_ms=q["ms"], observation_seq=i, connection=1)
        if kind == "open":
            controls.append(dict(base, event="connection_open"))
        elif kind in ("close","error","parse_error"):
            controls.append(dict(base, event="connection_end"))
        elif kind == "message":
            channel = m.get("type")
            if channel == "subscriptions":
                controls.append(dict(base,event="subscribed",channels=m["channels"]))
                continue
            if channel == "error":
                controls.append(dict(base,event="subscription_error"))
                continue
            if channel not in ("ob_l1","mark_price"):
                continue
            if "raw" in q and json.loads(q["raw"]) != m:
                raise ValueError("Delta message differs from original packet")
            symbol = (m.get("sy") or "").removeprefix("MARK:")
            if symbol not in COINS:
                continue
            try:
                pub = m["ts"]
                update = m["lts"] if channel=="ob_l1" else pub
                assert type(pub) is int and type(update) is int and 0 < update <= pub
                data = dict(base,symbol=symbol,publish_us=pub,exchange_us=update)
                if channel == "mark_price":
                    price = D(str(m["p"]))
                    assert price.is_finite() and price > 0
                    marks[symbol].append(dict(data,price=str(price)))
                else:
                    bid,ask,size_bid,size_ask = (D(str(m[k])) for k in ("bp","ap","bs","as"))
                    assert all(v.is_finite() and v > 0 for v in (bid,ask,size_bid,size_ask))
                    assert bid < ask
                    books[symbol].append(dict(data,bid=str(bid),ask=str(ask),
                                              bid_contracts=str(size_bid),ask_contracts=str(size_ask)))
            except (AssertionError,KeyError,InvalidOperation):
                controls.append(dict(base,event="invalid_market_message",channel=channel,symbol=symbol))
    return books,marks,controls,previous["ms"]


def possible_book(symbol, rows, controls, where, bounds):
    lo,hi = bounds
    upper_host = where*1000-lo
    if sequence_bad(controls,symbol,upper_host,"ob_l1"):
        return []
    confirmed_acks = [
        r["observation_seq"] for r in controls
        if r["event"]=="subscribed" and r["received_ms"]+1+hi<where*1000
        and any(c["name"]=="ob_l1" and symbol in c["symbols"] for c in r["channels"])
    ]
    if not confirmed_acks:
        return []
    candidates = [r for r in rows if r["observation_seq"]>max(confirmed_acks) and r["received_ms"]<=upper_host]
    if any(a["publish_us"]>b["publish_us"] or a["exchange_us"]>b["exchange_us"]
           for a,b in zip(candidates,candidates[1:])):
        return []
    selected = options(candidates,where,lo,hi)
    if any(not (0<=where*10**6-r["exchange_us"]<=3_000_000
                and r["publish_us"]<=1000*(r["received_ms"]+lo)
                and 0<=where*1000-r["received_ms"]-lo<=3000) for r in selected):
        return []
    return selected


def net_bounds(prices, closes, unit, side):
    return {tag:[str(fn(unit*(side*(out-in_)-fee*(out+in_)) for in_,out in product(prices,closes)))
                 for fn in (min,max)] for tag,fee in (("base",BASE),("stress",STRESS))}


def exit_quote_ok(book, tick, side):
    bid,ask = D(book["bid"]),D(book["ask"])
    size = D(book["bid_contracts"] if side>0 else book["ask_contracts"])
    return size >= 3 and not bid%tick and not ask%tick and ask-bid <= bid*D(".003")


def protected_prices(symbol, mark, rows, controls, clock_bounds, deadline, side, tick):
    prices = after_trigger(symbol,mark,rows,controls,clock_bounds,deadline,side)
    if not prices:
        return None
    start = mark["received_ms"]+1000
    earliest = max(r["observation_seq"] for r in rows if r["received_ms"]+1<start)
    possible = [r for r in rows if r["observation_seq"]>=earliest and r["received_ms"]<=start+1]
    return prices if all(exit_quote_ok(r,tick,side) for r in possible) else None


def aggregate(legs):
    if any(v is None for v in legs.values()):
        return None
    return {k:[str(sum(D(v[k][i]) for v in legs.values())) for i in range(2)] for k in ("base","stress")}


def latest_host_bounds(probes, reference, clocks):
    usable = sorted((probes[str(cut)] for cut in clocks),key=lambda p:p["finish"][0])
    proof = [(p["finish"][0],lower_at_host(dict(start=reference,probes={"entry":p}))) for p in usable]

    def for_host(ms):
        for finish,bounds in reversed(proof):
            if finish < ms*10**6:
                return bounds(ms)
        raise ValueError("No earlier clock proof for a protected-path callback")

    return for_host


def score_delta(handoff_raw, spot_verdict, tape, reference, probes, products):
    """Score using a spot verdict whose pre-entry witness was already independently verified."""
    h = json.loads(handoff_raw)
    t,d,e,x = (h[k] for k in ("T","D","E","X"))
    if (h["version"] != 1 or h["event_id"] != "1561zfr44xdp" or h["protocol_sha256"] != PIN
            or tuple(map(type,(t,d,e,x))) != (int,int,int,int) or (d,e,x) != (t+118,t+120,t+720)
            or h["receipt_utc_ns"][1] >= t*10**9 or h["receipt_utc_ns"][1] < (t-1)*10**9):
        raise ValueError("Changed auction cohort or exact decision clocks")
    digest = sha256(handoff_raw).hexdigest()
    if (spot_verdict["handoff_sha256"] != digest or spot_verdict["protocol_sha256"] != PIN
            or any(spot_verdict[k]!=h[k] for k in ("T","D","E","X"))):
        raise ValueError("Spot witness does not match the registered auction")
    result = dict(handoff_sha256=digest,entry=e,deadline=x,arms={},orders=0,actual_pnl=None)
    if spot_verdict["status"]!="qualified":
        return dict(result,status="spot_witness_unqualified")
    side = spot_verdict["direction"]
    if type(side) is not int or side not in (-1,1):
        raise ValueError("Unverified direction")
    if set(products) != set(COINS) or len({p["id"] for p in products.values()})!=len(COINS):
        raise ValueError("Changed fixed Delta roster")
    for p in products.values():
        if p["state"]!="live" or p["trading_status"]!="operational" or p["notional_type"]!="vanilla":
            return dict(result,status="product_unavailable")
        if not 0 < D(str(p["initial_margin"])) <= 20 or D(str(p["initial_margin_scaling_factor"])) != 0:
            return dict(result,status="unsupported_five_times_leverage")
        interval = int(p["product_specs"]["rate_exchange_interval"])
        if interval <= 0 or e%interval==0 or e//interval != x//interval:
            return dict(result,status="funding_boundary")

    limits = {}
    for u in (d,*range(e,x+1,60)):
        try:
            limits[u] = provider_bounds(probes[str(u)],reference,u,True)
        except (AssertionError,KeyError,ValueError,TypeError,ZeroDivisionError):
            return dict(result,status="missing_causal_clock",clock=u)
    books,marks,controls,watermark = normalize(tape,reference)
    if watermark + limits[x][0] <= x*1000:
        return dict(result,status="missing_terminal_watermark")
    run = dict(start=reference,probes={"entry":probes[str(e)],"exit":probes[str(x)]})
    clock_bounds = latest_host_bounds(probes,reference,limits)
    entries = {s:possible_book(s,books[s],controls,e,limits[e]) for s in COINS}
    opening_marks = {s:options(marks[s],e,*limits[e]) for s in COINS}
    deadlines = {s:possible_book(s,books[s],controls,x,limits[x]) for s in COINS}
    for label,direction in (("candidate",side),("reversed",-side),("all_long",1)):
        result["arms"][label] = score_arm(direction,e,x,products,books,marks,controls,
                                           entries,opening_marks,deadlines,run,clock_bounds)
    return dict(result,status="protected_public_comparison")


def score_arm(side,e,x,products,books,marks,controls,entries,opening_marks,deadlines,run,clock_bounds):
    bids = {}
    caps = {}
    plans = []
    for s in COINS:
        u = D(str(products[s]["contract_value"]))*3
        m = opening_marks[s]
        lo,_ = provider_bounds(run["probes"]["entry"],run["start"],e,True)
        if not m or any(not 0<=e*10**6-r["publish_us"]<=3_000_000
                        or r["publish_us"]>1000*(r["received_ms"]+lo)
                        or e*1000-r["received_ms"]-lo>3000 for r in m):
            return dict(status="opening_mark_missing",symbol=s,net=None)
        q = entries[s]
        if not q:
            return dict(status="opening_book_missing",symbol=s,net=None)
        reason = ["depth"] if any(min(D(r["bid_contracts"]),D(r["ask_contracts"]))<3 for r in q) else []
        check = inspect(s,side,dict(books=q,reasons=reason),m,products[s])
        if check["reasons"]:
            return dict(status="opening_market_veto",symbol=s,reason=check["reasons"],net=None)
        bids[s] = sorted({D(r["ask"] if side>0 else r["bid"]) for r in q})
        caps[s] = list(map(D,check["caps"]))
        plans.append(dict(symbol=s,leverage=5,quantity=str(u)))
    directions = dict.fromkeys(COINS,side)
    for prices in chain(product(*(caps[s] for s in COINS)),product(*(bids[s] for s in COINS))):
        if reserve(plans,dict(zip(COINS,prices)),directions,products,CASH,D(0)) is None:
            return dict(status="risk_or_margin_veto",net=None)
    legs, costs = {}, {}
    for s in COINS:
        unit = D(str(products[s]["contract_value"]))*3
        tick = D(str(products[s]["tick_size"]))
        try:
            path = one_leg(s,marks[s],books[s],controls,run,e,x,bids[s],products,side,
                           bounds_for_host=clock_bounds)
        except ValueError:
            legs[s] = "path_clock_missing"
            costs[s] = None
            continue
        state = path["state"]
        if state in ("observed_stop","observed_target"):
            seq,hit = path["possible_first"][0]
            if seq in path["initial"]:
                legs[s] = "ambiguous_opening_trigger"
                costs[s] = None
                continue
            touch=next(r for r in marks[s] if r["observation_seq"]==seq)
            possible = protected_prices(s,touch,books[s],controls,clock_bounds,x,side,tick)
            if not possible:
                output = None
            else:
                # A simulated take-profit may not improve on its known protective target.
                output = {}
                for key,fee in (("base",BASE),("stress",STRESS)):
                    values = []
                    for start,close in product(bids[s],possible):
                        if hit=="target":
                            target = levels(start,tick,side)[1]
                            close = min(close,target) if side>0 else max(close,target)
                        values.append(unit*(side*(close-start)-fee*(close+start)))
                    output[key] = [str(min(values)),str(max(values))]
        elif state=="no_published_touch_with_coverage":
            close_side = "bid" if side>0 else "ask"
            end = deadlines[s]
            usable = all(exit_quote_ok(r,tick,side) for r in end)
            output = net_bounds(bids[s],[D(r[close_side]) for r in end],unit,side) if end and usable else None
        else:
            output = None
        legs[s] = state
        costs[s] = output
    net = aggregate(costs)
    closed_drawdown = ([str(max(D(0),-D(v))) for v in reversed(net["base"])]
                       if net else None)
    return dict(status="priced_public_path" if net else "unresolved_public_path",
                legs=legs,per_leg_net=costs,net=net,closed_drawdown_base=closed_drawdown)


def classify_result(arms):
    planned = arms.get("candidate",{})
    if planned.get("status") in ("opening_market_veto","risk_or_margin_veto"):
        return planned["status"]
    candidate,reversed_ = planned.get("net"),arms.get("reversed",{}).get("net")
    if not candidate:
        return "delta_outcome_unresolved"
    if D(candidate["stress"][1]) < 0:
        return "negative_stressed_return"
    if reversed_ and D(candidate["stress"][0]) > max(0,D(reversed_["stress"][1])):
        return "second_independent_event_warranted"
    return "repeat_condition_not_established"


def score_saved(base):
    """Rebuild both public comparisons from the verified original local receipt chain."""
    from auction_reopen_capture import PRODUCTS_URL
    from auction_reopen_detector import verify_handoff
    from auction_reopen_spot import inputs, score as score_spot, verify_seal

    base = Path(base)
    cap = base/"capture"
    if not (base/"detector"/"handoff.json").exists():
        return dict(status="no_verified_handoff",orders=0,actual_pnl=None)
    handoff = verify_handoff(base/"detector")
    load = lambda path: json.loads(path.read_bytes())
    if not (cap/"end.json").exists():
        return dict(status="capture_terminal_missing",orders=0,actual_pnl=None)
    ending = load(cap/"end.json")
    if ending["status"] != "tape_sealed" or ending["child_code"] != 0:
        return dict(status="capture_incomplete",reason=ending["status"],orders=0,actual_pnl=None)
    folder, h, evidence = inputs(base)
    if json.loads(h) != handoff:
        raise ValueError("Handoff changed after validating the detector")
    socket_end_raw = (folder/"socket-end.json").read_bytes()
    terminal = json.loads(socket_end_raw)
    lines = (folder/"wire.jsonl").read_bytes()
    if (ending["socket_end_sha256"] != sha256(socket_end_raw).hexdigest()
            or terminal["reason"] != "deadline" or terminal["sha256"] != sha256(lines).hexdigest()
            or terminal["bytes"] != len(lines) or terminal["records"] != lines.count(b"\n")):
        raise ValueError("Public wire does not match the normal terminal receipt")
    head = json.loads(lines.split(b"\n",1)[0])
    trailer = json.loads(lines.rstrip(b"\n").rsplit(b"\n",1)[-1])
    start = head["msg"]
    if (head["kind"]!="start" or trailer["kind"]!="terminal" or trailer["msg"]["reason"]!="deadline"
            or start["event_id"]!=handoff["event_id"] or start["reference"]!=evidence["reference"]
            or start["endpoints"]["delta"]!="wss://socket-ind-pub.testnet.deltaex.org"
            or {c["name"]:set(c["symbols"]) for c in start["requests"]["delta"]["payload"]["channels"]}
                != {"ob_l1":set(COINS),"mark_price":{"MARK:"+s for s in COINS}}):
        raise ValueError("Unregistered public source or channel set")
    if not all((folder/n).is_file() for n in ("spot-witness.json","spot-witness-receipt.json")):
        return dict(status="before_entry_witness_missing",orders=0,actual_pnl=None)
    witness = (folder/"spot-witness.json").read_bytes()
    receipt = load(folder/"spot-witness-receipt.json")
    spot = verify_seal(h,evidence,witness,receipt)
    comparison = score_spot(h,evidence,witness,receipt)
    if spot["status"] != "qualified":
        return dict(status="spot_witness_unqualified",spot=comparison,orders=0,actual_pnl=None)

    if not all((folder/n).is_file() for n in ("products.json","products.raw")):
        return dict(status="delta_catalog_missing",spot=comparison,orders=0,actual_pnl=None)
    metadata, product_wire = load(folder/"products.json"), (folder/"products.raw").read_bytes()
    original = json.loads(product_wire)
    if (sha256(product_wire).hexdigest()!=metadata["sha256"]
            or metadata["url"] != PRODUCTS_URL
            or original.get("success") is not True or original["meta"]["after"]
            or original["meta"]["total_count"] != len(original["result"])):
        raise ValueError("Delta product catalogue does not match the public receipt")
    if not evidence["reference"][1] <= metadata["begin"][1] <= metadata["finish"][1] < receipt["write_complete"][1]:
        return dict(status="delta_catalog_unavailable_before_witness",spot=comparison,orders=0,actual_pnl=None)
    by_symbol = {p["symbol"]:p for p in original["result"]}
    products = {s:metadata["products"][s] for s in COINS}
    for symbol, product in products.items():
        p = by_symbol[symbol]
        if (p["quoting_asset"]["symbol"] != "USD" or p["settling_asset"]["symbol"] != "USD"
                or p["contract_type"] != "perpetual_futures" or p["underlying_asset"]["symbol"]+"USD" != symbol
                or any(value!=p[key] for key,value in product.items())):
            raise ValueError("Delta contract terms do not match the original catalogue")
    probes = {path.stem.removeprefix("probe-"):load(path) for path in folder.glob("probe-*.json")}
    delta = score_delta(h,spot,lines,evidence["reference"],probes,products)
    return dict(status=classify_result(delta["arms"]),spot=comparison,delta=delta,
                callback_sha256=terminal["sha256"],orders=0,actual_pnl=None)


if __name__=="__main__":
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--base",type=Path,required=True)
    print(json.dumps(score_saved(cli.parse_args().base),indent=2,allow_nan=False))
