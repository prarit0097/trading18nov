"""Finite prospective observation of frozen Round 6 signals. Public GETs only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from basket_forward import check_budget, product
from basket_replay import CASH
from forward_scan import public_result
from replay import valid
from round2_forward import EXPECTED_ERRORS, quote
import round6_rules
from round6_rules import NAMES, SYMBOLS, propose

BINANCE = "https://fapi.binance.com"
PATHS = {"kline": "/fapi/v1/klines", "oi": "/futures/data/openInterestHist",
         "top": "/futures/data/topLongShortPositionRatio", "crowd": "/futures/data/globalLongShortAccountRatio"}
ROOT = Path(__file__).resolve().parent
SLOTS = 18


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def source(kind, sym, first, count, clock=time.time):
    pair = sym + "T"
    last = first + 300*(count-1)
    params = dict(symbol=pair, startTime=first*1000, endTime=(last+300)*1000-1, limit=count)
    params["interval" if kind=="kline" else "period"] = "5m"
    url = BINANCE + PATHS[kind] + "?" + urlencode(params)
    started = clock()
    with urlopen(url, timeout=8) as response:
        content = response.read()
    received = clock()
    rows = json.loads(content)
    return dict(url=url, requested_at=started, received_at=received, body_sha256=sha256(content).hexdigest(),
                rows_sha256=digest(rows), rows=rows)


def decode(kind, symbol, data, first, count):
    index = {}
    for row in data["rows"]:
        if kind == "kline":
            ms = int(row[0])
            if row[6] != ms+299999:
                raise ValueError("incorrect kline close time")
            fields = dict(close=float(row[4]), volume=float(row[5]), buy=float(row[9]))
            if not 0 <= fields["buy"] <= fields["volume"] or fields["close"] <= 0:
                raise ValueError("invalid kline price or base volume")
        else:
            ms = int(row["timestamp"])
            if row["symbol"] != symbol+"T":
                raise ValueError("Binance symbol mismatch")
            value = float(row["sumOpenInterest"] if kind == "oi" else row["longShortRatio"])
            if value <= 0:
                raise ValueError("invalid metric")
            fields = {kind:value}
        if any(not isfinite(x) for x in fields.values()) or ms%300000 or ms//1000 in index:
            raise ValueError("nonfinite data, duplicate or off-grid Binance timestamp")
        index[ms//1000] = fields
    expected = set(range(first,first+300*count,300))
    if set(index) != expected:
        raise ValueError(f"missing {sorted(expected-index.keys())}; unexpected {sorted(index.keys()-expected)}")
    return index


def delta_tail(sym, slot, fetch):
    wanted = set(range(slot-7200, slot, 300))
    rows = fetch("/history/candles", symbol=sym, resolution="5m", start=slot-7500, end=slot-1)
    index = {}
    for row in rows:
        t = int(row["time"])
        if t not in wanted:
            continue
        if t in index or not valid(row):
            raise ValueError("invalid or duplicate Delta candle")
        index[t] = row
    return [index[t] for t in sorted(index)]


def gather(jobs):
    values, errors = {}, {}
    for key, job in jobs.items():
        try:
            values[key] = job.result()
        except EXPECTED_ERRORS as e:
            errors[key] = f"{type(e).__name__}: {e}"
    return values, errors


def prefetch(slot, fetch=source, clock=time.time):
    captured = clock()
    first = slot-2400
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = {s+"/"+k:pool.submit(fetch,k,s,first,7) for s in SYMBOLS for k in PATHS}
        receipts, errors = gather(jobs)
    features, fingerprints = {}, {}
    for s in SYMBOLS:
        merged = {t:{"time":t} for t in range(first,slot-300,300)}
        for k in PATHS:
            key = s+"/"+k
            if key not in receipts:
                continue
            try:
                subset = decode(k,s,receipts[key],first,7)
                for t, fields in subset.items():
                    merged[t].update(fields)
                    fingerprints[f"{key}/{t}"] = digest(fields)
            except EXPECTED_ERRORS as e:
                errors[key] = str(e)
        if all(len(r)==7 for r in merged.values()):
            features[s] = list(merged.values())
    return dict(started=captured, finished=clock(), receipts=receipts, errors=errors,
                features=features, fingerprints=fingerprints)


def capture(slot, external, prior, fetch=public_result, clock=time.time, reserved=None):
    started = clock()
    with ThreadPoolExecutor(max_workers=8) as pool:
        hist, hist_errors = gather({s:pool.submit(delta_tail,s,slot,fetch) for s in SYMBOLS})
        products, prod_errors = gather({s:pool.submit(product,s,fetch) for s in SYMBOLS})
        books, book_errors = gather({s:pool.submit(quote,s,fetch,clock) for s in SYMBOLS})
    now = clock()
    reasons = []
    if external["finished"] > slot or external["started"] < slot-60:
        reasons.append("external_inputs_not_observed_in_prior_minute")
    if not slot <= started <= now <= slot+60:
        reasons.append("outside_slot_receipt_deadline")
    changes = [k for k,v in external["fingerprints"].items() if k in prior and prior[k]!=v]
    if changes:
        reasons.append("previously_observed_input_revised")
    if len(external["features"]) != 4:
        reasons.append("missing_binance_features")
    if not all(len(hist.get(s,[]))==24 for s in SYMBOLS):
        reasons.append("incomplete_delta_history")
    latest = {s:bars[-1] for s,bars in hist.items() if bars and bars[-1]["time"] == slot-300}
    if len(latest)!=4 or any(r["volume"]<=0 for r in latest.values()):
        reasons.append("missing_or_inactive_preceding_delta_candle")
    if len(products)!=4:
        reasons.append("missing_current_product_metadata")
    if slot%3600==0 or slot//3600 != (int(now)+600)//3600:
        reasons.append("hourly_funding_boundary")
    for b in books.values():
        b["exchange_age_at_decision"] = now-b["exchange_at"]
        b["receipt_age_at_decision"] = now-b["received_at"]
        b["fresh"] = (0<=b["exchange_age_at_decision"]<=3 and 0<=b["receipt_age_at_decision"]<=3
                      and b["exchange_at"]<=b["received_at"]<=now and slot<=b["received_at"] and b["bid"]<b["ask"])
    if len(books)!=4 or not all(b["fresh"] for b in books.values()):
        reasons.append("incomplete_or_stale_delta_books")
    proposals = (propose(external["features"],{s:r["close"] for s,r in latest.items()})
                 if len(latest)==4 and len(external["features"])==4 else None)
    findings = {}
    for name in NAMES:
        sides = proposals[name] if proposals else None
        check = {"status":"no_signal" if proposals is not None else "cannot_evaluate"}
        if sides:
            if reasons:
                check = {"status":"evidence_veto"}
            elif reserved and now < reserved.get(name,0):
                check = {"status":"prior_diagnostic_hold_window","available_after":reserved[name]}
            else:
                try:
                    check = check_budget(hist,books,products,sides,slot,now,CASH,Decimal(0))
                except EXPECTED_ERRORS as e:
                    check = {"status":"current_risk_inputs_invalid","error":str(e)}
        findings[name] = dict(sides=sides, **check)
    return dict(slot=slot, slot_utc=utc(slot), observed_at=now, started=started, seconds_after_slot=now-slot,
                reasons=reasons, revisions=changes, external=external, history=hist, products=products, books=books,
                latest_external_stamp=slot-600, latest_external_kline_close_ms=(slot-300)*1000-1,
                latest_metric_label_age_seconds=now-(slot-600), newest_delta_close_age_seconds=now-slot,
                errors=dict(history=hist_errors,products=prod_errors,books=book_errors),
                market_input_sha256=digest([external["features"],hist,products,books]), findings=findings,
                source_precision="Public API ratio precision differs from historical archive.",
                cash_assumption_usd=str(CASH), daily_loss_assumption_usd="0", real_fills=0, orders=0)


def save(path, value):
    tmp=path.with_suffix(".partial")
    with tmp.open("w",encoding="utf8") as f:
        json.dump(value,f,sort_keys=True,allow_nan=False,separators=(",",":"))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def until(t):
    while True:
        delay=t-time.time()
        if delay<=0:
            return
        time.sleep(min(delay,30))


def run(folder):
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/"schedule.json"
    verification = json.loads((ROOT/"round6_live-calibration.json").read_bytes())
    if not verification["alignment_verified"]:
        raise ValueError("Public archive/REST alignment unverified")
    versions = {name:file_hash(ROOT/name) for name in ("round6_live.py","round6_rules.py","basket_forward.py",
                 "basket_replay.py","round6_live-calibration.json","round6-protocol.md","round2_forward.py")}
    if path.exists():
        setup=json.loads(path.read_bytes())
        if setup["versions"]!=versions or setup["slots"]!=SLOTS:
            raise ValueError("Schedule or implementation version changed")
    else:
        start=(int((time.time()+30)//300)+1)*300
        setup=dict(first=start,last=start+(SLOTS-1)*300,slots=SLOTS,versions=versions,created_at=time.time())
        save(path,setup)
    prior, reserved = {}, {}
    for slot in range(setup["first"],setup["last"]+1,300):
        receipt=folder/f"{slot}.json"
        if receipt.exists():
            row=json.loads(receipt.read_bytes())
        elif time.time()>=slot:
            row=dict(slot=slot,status="missed_prefetch",observed_at=time.time())
            save(receipt,row)
        else:
            until(slot-25)
            external=prefetch(slot)
            until(slot+2)
            row=capture(slot,external,prior,reserved=reserved)
            save(receipt,row)
        prior.update(row.get("external",{}).get("fingerprints",{}))
        for name,check in row.get("findings",{}).items():
            if check["status"]=="illustrative_budget_pass":
                reserved[name]=row["observed_at"]+600
        print(utc(slot),row.get("reasons",row.get("status")),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    run(parser.parse_args().directory)
