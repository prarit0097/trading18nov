"""Public-only, prospective observation of the registered round-3 limit quotes.

--once records the presently observable phase; --poll N observes N new
five-minute boundaries, their placement books and final shadow outcomes.
Three independent hypotheses are recorded. No account, position or exchange
fill is inferred from public quote size or a minute's trading volume.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlencode
from urllib.request import urlopen

import passive_quotes
import passive_replay as replay
from forward_scan import BAR, BASE, public_result
from round2_forward import EXPECTED_ERRORS, MAX_QUOTE_AGE, quote
from crypto_skills.delta_candidate_capture import init_store, record


def tape(symbol, start, end, fetch):
    rows = fetch("/history/candles", symbol=symbol, resolution="1m", start=start, end=end-1)
    bars = {}
    for row in rows:
        t = int(row["time"])
        if not start <= t < end:
            continue
        bar = {k: float(row[k]) for k in ("open", "high", "low", "close", "volume")}
        bar["time"] = t
        if t % 60 or t in bars or not replay.valid(bar):
            raise ValueError("Invalid or duplicate one-minute candle")
        bars[t] = bar
    return bars


def parallel(jobs):
    data, errors = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {key: pool.submit(fn, *args) for key, (fn, args) in jobs.items()}
        for key, f in futures.items():
            try:
                data[key] = f.result()
            except EXPECTED_ERRORS as exc:
                errors[key] = str(exc)
    return data, errors


def snapshot_book(symbol, fetch, clock):
    started, monotonic_start = clock(), time.monotonic()
    server_date = None

    def with_date(path, **params):
        nonlocal server_date
        if fetch is not public_result:
            result = fetch(path, **params)
            server_date = result.get("http_date_epoch")
            return result
        with urlopen(BASE+path+"?"+urlencode(params), timeout=5) as response:
            data = json.load(response)
            if data.get("success") is not True:
                raise ValueError("Delta declined the public book request")
            header = response.headers.get("Date")
            if header:
                server_date = parsedate_to_datetime(header).timestamp()
            return data["result"]

    book = quote(symbol, with_date, clock)
    book.update(requested_at=started, http_date_epoch=server_date,
                monotonic_elapsed=time.monotonic()-monotonic_start)
    return book


def freshness(book, boundary, now):
    """Verify current REST snapshot timing separately from its book update time."""
    evidence = dict(boundary=boundary, checked_at=now, maximum_age_seconds=MAX_QUOTE_AGE,
                    policy="round3_v2_bounded_update_age")
    if not book:
        return dict(evidence, fresh=False, reason="book_unavailable")
    req, recv, exchange = book["requested_at"], book["received_at"], book["exchange_at"]
    http, monotonic = book["http_date_epoch"], book["monotonic_elapsed"]
    if not all(isfinite(x) for x in (req,recv,exchange,now,boundary,monotonic)):
        return dict(evidence, fresh=False, reason="invalid_clock")
    age = recv-exchange
    evidence.update(age_at_receipt=age, age_at_check=now-exchange, update_after_boundary=exchange>=boundary)
    if not boundary <= req <= recv <= now:
        reason = "request_outside_phase_or_clock_reversed"
    elif age < 0:
        reason = "exchange_update_in_future"
    elif abs((recv-req)-monotonic) > .25 or http is None or not isfinite(http):
        reason = "clock_unverifiable"
    elif http > recv or http+1 < req:
        # HTTP Date is whole-second precision. An incompatible server/CDN clock
        # or cached response time prevents verification of this observation.
        reason = "server_response_time_inconsistent"
    elif now-exchange > MAX_QUOTE_AGE:
        reason = "stale_exchange_update"
    else:
        reason = "bounded_age_response"
    return dict(evidence, fresh=reason=="bounded_age_response", reason=reason)


def resting(side, price, book):
    return price < book["ask"] if side > 0 else price > book["bid"]


def product(symbol, fetch):
    raw = fetch("/products/"+symbol)
    return {k:raw[k] for k in ("symbol","tick_size","contract_value","state","trading_status","contract_type")}


def terms_match(symbol, terms):
    return bool(terms and terms["symbol"] == symbol and terms["state"] == "live"
                and terms["trading_status"] == "operational" and terms["contract_type"] == "perpetual_futures"
                and Decimal(terms["tick_size"]) == Decimal(str(replay.TICKS[symbol]))
                and 3*Decimal(terms["contract_value"]) == Decimal(str(replay.UNITS[symbol])))


def decision(slot, fetch=public_result, clock=time.time):
    start = slot - passive_quotes.LOOKBACK*BAR
    jobs = {}
    for s in replay.PAIRS:
        jobs["minute:"+s] = tape,(s,start,slot,fetch)
        jobs["book:"+s] = snapshot_book,(s,fetch,clock)
        jobs["product:"+s] = product,(s,fetch)
    data, errors = parallel(jobs)
    seen = clock()
    fresh = 0 <= seen-slot < 60
    funding = slot%3600 != 0 and slot//3600 == (slot+660)//3600
    books = {s:data.get("book:"+s) for s in replay.PAIRS}
    timing = {s:freshness(book,slot,seen) for s,book in books.items()}
    products = {s:data.get("product:"+s) for s in replay.PAIRS}
    bars = {s:replay.five_minute(data.get("minute:"+s,{})) for s in replay.PAIRS}
    proposals = {name:{} for name in passive_quotes.NAMES}
    for s, peer in replay.PAIRS.items():
        if not fresh or min(len(bars[s]),len(bars[peer])) != passive_quotes.LOOKBACK:
            continue
        own, other = ([bars[key][t] for t in range(start,slot,BAR)] for key in (s,peer))
        for name, candidate in passive_quotes.quotes(own,other).items():
            if not candidate:
                continue
            side, raw = candidate
            tick, qty = replay.TICKS[s], replay.UNITS[s]
            limit = replay.rounded(raw,tick,side<0)
            stop = replay.level(limit,-side,tick,side<0)
            risk = qty*(abs(limit-stop)+limit*(2.02*.001+1.02*replay.DRAG))+.50
            eligible = (funding and limit>0 and side*(own[-1]["close"]-limit)>0
                        and risk<=10 and terms_match(s, products[s]))
            fresh_book = timing[s]["fresh"]
            proposals[name][s] = dict(side=side, raw=raw, limit=limit, estimated_risk=risk,
                price_and_risk_eligible=eligible, decision_book_fresh=fresh_book,
                passive_on_decision_book=fresh_book and resting(side,limit,books[s]))
    four = [n for n,items in proposals.items() if len(items)==4 and
            all(v["price_and_risk_eligible"] and v["passive_on_decision_book"] for v in items.values())
            and sum(v["estimated_risk"] for v in items.values())<=30]
    return dict(slot=slot,seen_at=seen,fresh=fresh,funding_clear=funding,errors=errors,books=books,book_freshness=timing,
                product_terms=products, minute_counts={s:len(data.get("minute:"+s,{})) for s in replay.PAIRS},
                five_minute_bars={s:list(sorted(x.values(),key=lambda b:b["time"])) for s,x in bars.items()},
                proposals=proposals,four_price_and_book_candidates=four)


def placement(d, fetch=public_result, clock=time.time):
    slot=d["slot"]
    planned={s for items in d["proposals"].values() for s,r in items.items() if r["price_and_risk_eligible"]}
    books, errors=parallel({s:(snapshot_book,(s,fetch,clock)) for s in planned})
    seen=clock()
    timing={s:freshness(books.get(s),slot+60,seen) for s in planned}
    in_window=0<=seen-(slot+60)<=MAX_QUOTE_AGE
    eligible={n:[] for n in d["proposals"]}
    for n,items in d["proposals"].items():
        for s,r in items.items():
            if (in_window and r["price_and_risk_eligible"] and timing[s]["fresh"]
                    and resting(r["side"],r["limit"],books[s])):
                eligible[n].append(s)
    four=[n for n,syms in eligible.items() if len(syms)==4 and
          sum(d["proposals"][n][s]["estimated_risk"] for s in syms)<=30]
    return dict(seen_at=seen,books=books,errors=errors,book_freshness=timing,eligible=eligible,four_resting_quotes=four,
                status="observed" if in_window else "missed")


def settle(d, placed, fetch=public_result):
    start=d["slot"]+60
    symbols={s for items in placed["eligible"].values() for s in items}
    tapes, errors=parallel({s:(tape,(s,start,start+660,fetch)) for s in symbols})
    outcomes={}
    for name, symbols in placed["eligible"].items():
        outcomes[name]={}
        for s in symbols:
            bars=tapes.get(s,{})
            first=bars.get(start)
            q=d["proposals"][name][s]
            side,limit,tick=q["side"],q["limit"],replay.TICKS[s]
            if first is None:
                result=dict(status="missing_entry_minute")
            elif first["volume"]>0 and side*(first["open"]-limit)<=0:
                result=dict(status="opening_crossed")
            elif not replay.penetrates(first,side,limit,tick):
                result=dict(status="no_penetration_proxy")
            else:
                info=replay.outcome(bars,start,side,limit,tick)
                if info is None:
                    result=dict(status="unresolved_exit")
                else:
                    price,when,why=info
                    qty=replay.UNITS[s]
                    gross=qty*side*(price-limit)
                    fee,drag=qty*(price+limit)*replay.FEE,qty*price*replay.DRAG
                    result=dict(status="candle_proxy",exit_price=price,exit_time=when,reason=why,
                                gross=gross,fees=fee,drag=drag,net=gross-fee-drag,
                                stressed_net=gross-1.5*(fee+drag))
            outcomes[name][s]=result
    return dict(outcomes=outcomes,errors=errors,tapes={s:list(v.values()) for s,v in tapes.items()},
                caveat="Minute includes prints before book receipt. Queue, exact sequence and account fills unknown.")


def save(db,table,slot,obj):
    with db:
        db.execute(f"INSERT OR IGNORE INTO {table} VALUES (?,?)",(slot,json.dumps(obj,allow_nan=False)))


def advance(db, *, take_decision):
    now=time.time()
    slot=int(now//BAR)*BAR
    emitted=[]
    if take_decision and not db.execute("SELECT 1 FROM observations WHERE slot=?",(slot,)).fetchone():
        d=decision(slot)
        prev=db.execute("SELECT MAX(slot) FROM observations WHERE slot<?",(slot,)).fetchone()[0]
        if prev is not None and prev+BAR<slot:
            d["missed_decisions"]=[prev+BAR,slot-BAR]
        if record(db,slot,d):
            emitted.append(dict(phase="decision",slot=slot,fresh=d["fresh"],counts=d["minute_counts"],
                four=d["four_price_and_book_candidates"],proposals=d["proposals"],errors=d["errors"]))
    for t, raw in db.execute("SELECT o.slot,o.payload FROM observations o LEFT JOIN placements p ON p.slot=o.slot "
                             "WHERE p.slot IS NULL AND o.slot+60<=? ORDER BY o.slot",(time.time(),)).fetchall():
        d=json.loads(raw)
        if d["fresh"] and time.time()<=t+60+MAX_QUOTE_AGE:
            p=placement(d)
        else:
            p=dict(status="missed",eligible={},four_resting_quotes=[],books={})
        save(db,"placements",t,p)
        emitted.append(dict(phase="placement",slot=t,status=p["status"],eligible=p["eligible"],four=p["four_resting_quotes"]))
    rows=db.execute("SELECT o.slot,o.payload,p.payload FROM observations o JOIN placements p ON p.slot=o.slot "
                    "LEFT JOIN outcomes x ON x.slot=o.slot WHERE x.slot IS NULL AND o.slot+720<=? ORDER BY o.slot",
                    (time.time(),)).fetchall()
    for t,raw,place in rows:
        x=settle(json.loads(raw),json.loads(place))
        # A network outage is retryable on restart; historical candle omissions remain visible.
        if x["errors"]:
            emitted.append(dict(phase="outcome_unavailable",slot=t,errors=x["errors"]))
            continue
        save(db,"outcomes",t,x)
        emitted.append(dict(phase="shadow_settlement",slot=t,outcomes=x["outcomes"]))
    return emitted


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory",type=Path,required=True)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once",action="store_true")
    mode.add_argument("--poll",type=int,metavar="SLOTS")
    a=p.parse_args()
    if a.poll is not None and a.poll<1:
        p.error("--poll must be positive")
    a.directory.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(a.directory/"passive-forward-v2.sqlite",timeout=20)) as db:
        modules=(passive_quotes,replay)
        hashes={m.__name__:sha256(Path(m.__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for m in modules}
        init_store(db,dict(venue=BASE,version="round3-passive-forward-v2",hashes=hashes,
                           book_freshness="round3_v2_bounded_update_age"))
        for table in ("placements","outcomes"):
            db.execute(f"CREATE TABLE IF NOT EXISTS {table}(slot INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
        def observe(take):
            for item in advance(db,take_decision=take):
                print(json.dumps(item,sort_keys=True),flush=True)
        if a.once:
            observe(True)
            return
        # Recover pending settlement or a currently due placement before the next decision.
        observe(False)
        pending=db.execute("SELECT MAX(o.slot) FROM observations o LEFT JOIN placements p ON p.slot=o.slot "
                           "WHERE p.slot IS NULL").fetchone()[0]
        if pending is not None and time.time()<pending+62:
            time.sleep(max(0,pending+62-time.time()))
            observe(False)
        first=int(time.time()//BAR)*BAR+BAR
        for i in range(a.poll):
            t=first+i*BAR
            time.sleep(max(0,t+3-time.time()))
            observe(True)
            time.sleep(max(0,t+62-time.time()))
            observe(False)
        time.sleep(max(0,t+723-time.time()))
        observe(False)


if __name__=="__main__":
    main()
