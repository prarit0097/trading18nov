"""Delta public five-coin observations and fixed-vs-rotated eligibility. Never submits orders."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import time

from basket_forward import PRODUCT_FIELDS
from basket_replay import CASH, DRAG, reserve
from crypto_skills.delta_plan import plan_batch
from forward_scan import BASE, public_result
from replay import valid
from round2_forward import quote
from round6_live import delta_tail
from round6_live_status import check

HERE = Path(__file__).resolve().parent
ORIGINAL = Path("F:/codex-temp/round6-live-forward-20261203")
FIXED = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
ALL = FIXED + ("DOGEUSD",)
COMBOS = tuple(combinations(ALL, 4))
SOURCE = HERE / "rotation_five_receipts.json"
OUT = HERE / "rotation_five_results.json"


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf8")


def product(symbol):
    raw = public_result("/products/" + symbol)
    row = {k: raw[k] for k in PRODUCT_FIELDS}
    for field in ("underlying_asset", "quoting_asset", "settling_asset"):
        row[field] = {"symbol": row[field]["symbol"]}
    if (row["symbol"] != symbol or row["state"] != "live" or row["contract_type"] != "perpetual_futures"
        or row["notional_type"] != "vanilla" or row["is_quanto"] is not False
        or row["contract_unit_currency"] != symbol[:-3] or D(str(row["contract_value"])) <= 0):
        raise ValueError("Invalid product identity")
    return row


def capture():
    if SOURCE.exists():
        raise FileExistsError("Public inputs already sealed; use replay")
    now = time.time()
    slot = int(now // 300) * 300
    schedule = json.loads((ORIGINAL / "schedule.json").read_bytes())
    doge_query = dict(symbol="DOGEUSD", resolution="5m", start=schedule["first"]-7200, end=schedule["last"]-1)
    with ThreadPoolExecutor(max_workers=12) as pool:
        histories = {s: pool.submit(delta_tail, s, slot, public_result) for s in ALL}
        products = {s: pool.submit(product, s) for s in ALL}
        previous = pool.submit(public_result, "/history/candles", **doge_query)
        hist = {s: f.result() for s, f in histories.items()}
        terms = {s: f.result() for s, f in products.items()}
        hist_doge = previous.result()
        ready = time.time()
        quotes = {s: pool.submit(quote, s, public_result, time.time) for s in ALL}
        books = {s: f.result() for s, f in quotes.items()}
        decision = time.time()
    save(SOURCE, dict(venue=BASE,history_close_slot=slot,started=now,public_inputs_available=ready,
        decision=decision,current_history=hist,current_products=terms,current_books=books,
        historic_doge_query=doge_query,historic_doge=hist_doge,
        frozen_protocol_sha256=sha256((HERE/"rotation_five_protocol.md").read_bytes()).hexdigest()))


def quality(bars, slot, value):
    expected = list(range(slot-7200,slot,300))
    if any(not valid(b) for b in bars) or [b["time"] for b in bars] != expected:
        return dict(status="missing_history",rows=len(bars))
    positive = sum(D(str(b["volume"])) > 0 for b in bars)
    total = sum(D(str(b["volume"]))*D(str(b["close"]))*D(str(value)) for b in bars)
    return dict(status="eligible" if positive==24 else "inactive_bars",rows=24,positive=positive,
                turnover_usd=str(total))


def planner(names, terms, quality_by_coin, bids, asks, quote_times, now):
    items = []
    for s in names:
        ticker = dict(product_id=terms[s]["id"],timestamp=int(quote_times[s]*1_000_000),
                      turnover_usd=quality_by_coin[s]["turnover_usd"],quotes=dict(best_bid=bids[s],best_ask=asks[s]))
        items.append((terms[s],ticker,dict(side=1)))
    batch = plan_batch(items,now,CASH,D(0),contracts=3)
    if batch["status"] != "planned":
        return batch["status"]
    entries = batch["entries"]
    if set(names) != {e["symbol"] for e in entries}:
        raise ValueError("Incomplete cohort")
    padded = {e["symbol"]:max(D(str(asks[e["symbol"]])),D(str(e["limit"]))) for e in entries}
    return "passed" if reserve(entries,padded,dict.fromkeys(names,1),terms,CASH,D(0)) else "reserve_veto"


def evaluate(slot, decision, hist, books, terms):
    metrics = {s:quality(hist.get(s,[]),slot,terms[s]["contract_value"]) for s in ALL}
    order = sorted((s for s in ALL if metrics[s]["status"]=="eligible"),
                   key=lambda s:(-D(metrics[s]["turnover_usd"]),s))
    selected = sorted(order[:4]) if len(order)>=4 else None
    observable = {}
    for s in ALL:
        if s not in books:
            observable[s] = None
            continue
        b = books[s]
        observable[s] = bool(slot <= b["received_at"] <= decision and b["exchange_at"] <= b["received_at"]
            and decision-b["exchange_at"] <= 3 and decision-b["received_at"] <= 3
            and 0 < b["bid"] < b["ask"] and min(b["bid_contracts"],b["ask_contracts"]) >= 3)
    results = {}
    for names in COMBOS:
        tag = "+".join(sorted(names))
        if any(metrics[s]["status"]!="eligible" for s in names):
            results[tag] = {"status":"history_veto"}
            continue
        mids = {s:D(str(hist[s][-1]["close"])) for s in names}
        lag = planner(names,terms,metrics,{s:mids[s]*(1-DRAG) for s in names},
                      {s:mids[s]*(1+DRAG) for s in names},dict.fromkeys(names,slot),slot)
        if lag != "passed":
            status = "lagged_"+lag
        elif any(s not in books for s in names):
            status = "book_missing"
        elif decision//3600 != (decision+600)//3600 or slot%3600==0:
            status = "funding_veto"
        elif not all(observable[s] for s in names):
            status = "book_veto"
        else:
            status = planner(names,terms,metrics,{s:books[s]["bid"] for s in names},
                {s:books[s]["ask"] for s in names},{s:books[s]["exchange_at"] for s in names},decision)
        results[tag] = {"lagged_plan":lag,"status":status}
    fixed = results["+".join(sorted(FIXED))]["status"]
    rotated = results["+".join(selected)]["status"] if selected else "history_veto"
    return dict(slot=slot,observed_at=decision,eligible_rank=order,selected=selected,observed_book_pass=observable,
                fixed_status=fixed,rotation_status=rotated,coin_histories=metrics,combinations=results)


def replay():
    raw=json.loads(SOURCE.read_bytes())
    if raw["venue"]!=BASE or sha256((HERE/"rotation_five_protocol.md").read_bytes()).hexdigest()!=raw["frozen_protocol_sha256"]:
        raise ValueError("Protocol or venue differs")
    current=evaluate(raw["history_close_slot"],raw["decision"],raw["current_history"],raw["current_books"],raw["current_products"])
    archive=raw["historic_doge"]
    indexed = {r["time"]:r for r in archive}
    if len(indexed)!=len(archive) or any(not valid(r) for r in archive):
        raise ValueError("Invalid historical DOGE candles")
    original=[]
    for path in sorted(ORIGINAL.glob("*.json")):
        if not path.stem.isdigit():
            continue
        payload=path.read_bytes()
        data=json.loads(payload)
        check(data)
        slot=data["slot"]
        doge=[indexed[t] for t in range(slot-7200,slot,300) if t in indexed]
        h=dict(data["history"],DOGEUSD=doge)
        terms=dict(data["products"],DOGEUSD=raw["current_products"]["DOGEUSD"])
        r=evaluate(slot,data["observed_at"],h,data["books"],terms)
        original.append(dict(r,source_receipt_sha256=sha256(payload).hexdigest()))
    if len(original)!=18:
        raise ValueError("Original 18 decisions required")
    return dict(source_sha256=sha256(SOURCE.read_bytes()).hexdigest(),historic=original,current=current,
                historic_counts={k:dict(Counter(r[k] for r in original)) for k in ("fixed_status","rotation_status")},
                historic_doge_book_available=False,live_clock_views=1,new_private_orders=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture",action="store_true")
    args=parser.parse_args()
    if args.capture:
        capture()
    result=replay()
    save(OUT,result)
    print(result["historic_counts"])
    print(result["current"]["eligible_rank"],result["current"]["fixed_status"],result["current"]["rotation_status"])
