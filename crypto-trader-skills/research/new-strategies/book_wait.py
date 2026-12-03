"""Evaluate a bounded wait for fresh public quotes on fixed R6 decisions."""
from bisect import bisect_left
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from basket_replay import CASH, DRAG, FEE, PRODUCTS, reserve
from book_transport_audit import DECEMBER_2, DECEMBER_3, SOURCE, candidate_run
from executable_ceiling import AGE, HOLD, SYMBOLS, US, micros
from passive_print_audit import Archive
from round6_live_status import check

ROOT = Path(__file__).resolve().parent


def top(tape, symbol, now, tolerance):
    bucket = now // 1000 * 1000
    times = tape.book_times.get(symbol, [])
    ix = bisect_left(times, bucket)
    if (ix < len(times) and times[ix] == bucket) or (ix >= 2 and times[ix - 1] == times[ix - 2]):
        return None, "ambiguous_local_order"
    if not ix:
        return None, "no_quote"
    if tape.coverage(symbol, "ob_l1", now - AGE, now):
        return None, "coverage_gap"
    receipt, update, pub, fresh, bid, bs, ask, az = tape.books[symbol][ix - 1]
    if not (0 < update <= pub <= now and pub <= receipt + tolerance):
        return None, "timestamp_order"
    if max(now - update, now - pub, now - receipt) > AGE or not fresh:
        return None, "stale_or_flagged"
    if not (0 < D(bid) < D(ask)) or min(D(bs), D(az)) < 3:
        return None, "price_or_depth"
    return dict(receipt=receipt, exchange=update, published=pub, bid=bid, ask=ask,
                bid_size=bs, ask_size=az), None


def snapshot(tape, now, tolerance):
    quotes, errors = {}, {}
    for s in SYMBOLS:
        quote, reason = top(tape,s,now,tolerance)
        if reason:
            errors[s] = reason
        else:
            quotes[s] = quote
    return quotes, errors


def endpoint(tape, decision, tolerance, sides, products):
    entry = decision+250000
    end = entry+HOLD
    if decision//(3600*US) != end//(3600*US):
        return dict(status="funding_veto")
    opening, errors = snapshot(tape, entry, tolerance)
    if errors:
        return dict(status="activation_veto",issues=errors)
    prices = {s:D(opening[s]["ask" if sides[s] == 1 else "bid"]) for s in SYMBOLS}
    sizes = {s:3*D(products[s]["contract_value"]) for s in SYMBOLS}
    orders = [dict(symbol=s, quantity=sizes[s], leverage=5) for s in SYMBOLS]
    budget = reserve(orders,prices,sides,products,CASH,D(0))
    if not budget:
        return dict(status="illustrative_budget_veto",opening=opening)
    closing, errors = snapshot(tape,end,tolerance)
    if errors:
        return dict(status="endpoint_unknown",issues=errors,opening=opening,reserve=budget)
    gross = turnover = D(0)
    for s in SYMBOLS:
        close = D(closing[s]["bid" if sides[s] == 1 else "ask"])
        gross += sizes[s]*sides[s]*(close-prices[s])
        turnover += sizes[s]*(close+prices[s])
    fee, drag = turnover*FEE, turnover*DRAG
    return dict(status="endpoint_estimate",opening=opening,closing=closing,reserve=budget,
                gross=float(gross),commission=float(fee),drag=float(drag),net=float(gross-fee-drag),
                stressed_net=float(gross-D("1.5")*(fee+drag)))


def evaluate(folder):
    manifest = (folder/"schedule.json").read_bytes()
    setup = json.loads(manifest)
    if setup["slots"]!=18 or setup["last"]-setup["first"]!=17*300:
        raise ValueError("Unexpected decision schedule")
    rows, archives, hashes = [], {}, {}
    products = json.loads(PRODUCTS.read_bytes())["products"]
    for slot in range(setup["first"],setup["last"]+1,300):
        raw = (folder/f"{slot}.json").read_bytes()
        data = json.loads(raw)
        if data["slot"] != slot:
            raise ValueError("Slot mismatch")
        record = dict(slot=slot,receipt_sha256=sha256(raw).hexdigest())
        rows.append(record)
        if "external" not in data:
            record["status"]="no_decision_observation"
            continue
        check(data)
        clock = micros(data["observed_at"])
        direction = data["findings"]["large_trader_divergence"]["sides"]
        record.update(utc=data["slot_utc"],clock_us=clock,direction=direction)
        path = candidate_run(folder,slot)
        if path is None:
            record["status"]="no_archive"
            continue
        if path not in archives:
            status=json.loads((path/"status.json").read_bytes())
            if not status["terminal"] or status["source"]!=SOURCE:
                raise ValueError("Missing terminal native tape")
            archives[path]=Archive(path)
            hashes[path.name]=archives[path].chunks
        tape=archives[path]
        for name,tolerance in [("strict",0),("bounded_clock_difference",100000)]:
            issues=Counter()
            result=dict(first_delay_ms=None)
            for ms in range(0,2001,100):
                now=clock+ms*1000
                quotes, bad=snapshot(tape,now,tolerance)
                if bad:
                    issues.update(bad.values())
                    continue
                result.update(first_delay_ms=ms,quotes=quotes)
                if direction:
                    result["signal_evaluation"]=endpoint(tape,now,tolerance,direction,products)
                break
            result["failed_symbol_checks_before_first_pass"]=issues
            record[name]=result
    counts = {name:{stage:sum(
        r.get(name,{}).get("first_delay_ms") is not None and (stage=="any" or r[name]["first_delay_ms"]==0)
        for r in rows) for stage in ("instant","any")} for name in ("strict","bounded_clock_difference")}
    return dict(schedule_hash=sha256(manifest).hexdigest(),native_sources=hashes,
                registered=setup["slots"],counts=counts,signals=sum(bool(r.get("direction")) for r in rows),rows=rows)


if __name__=="__main__":
    report=dict(original=evaluate(DECEMBER_2),replication=evaluate(DECEMBER_3),actual_fills=0,orders=0)
    (ROOT/"book_wait_results.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    for name in ("original","replication"):
        print(name,report[name]["counts"],report[name]["signals"])
