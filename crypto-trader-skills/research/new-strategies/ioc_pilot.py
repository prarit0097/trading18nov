"""Offline R6 prospective test. No network transport, exchange writes or scheduler.

The supervisor must supply coherent authenticated observations and a durable
single-use registration. These pure checks cannot prove a private receipt.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from basket_replay import levels, reserve
from pilot_lifecycle import SYMBOLS, VALUES, exclusive, number, opposite, order_id, require
from pilot_supervisor import ACCOUNT_MUTEX, IOC_DIRECTORY, IOC_JOURNAL, JOURNAL as PASSIVE_JOURNAL, previous
from round6_rules import propose
from round6_live import BINANCE, PATHS, decode, digest
from crypto_skills.delta_execution import verified_protection

ROOT=Path(__file__).resolve().parent
RULE="large_trader_divergence"
RULE_HASH="b869ebc48f133c44e87e1d2b88ca8a8ec2d568c669374b02a0b6ad06d4e1bf3d"
PROTOCOL_HASH="6d3bb7297d93393f2b4dea30209fe85c35206f98767ada76f6cb87d1ded12e78"
FIRST=int(datetime(2026,12,2,20,40,tzinfo=timezone.utc).timestamp())


@contextmanager
def single_enrollment(account):
    """Acquire the passive supervisor's actual file lock across both journal reads.

    Caller must keep this context open until a durable reservation exists.
    Reopening a completed IOC cohort as a fresh experiment is forbidden.
    This function itself reserves nothing and cannot send orders.
    """
    require(ACCOUNT_MUTEX.parent.is_dir(),"Shared account lock directory unavailable")
    with exclusive(ACCOUNT_MUTEX):
        old=previous(PASSIVE_JOURNAL)
        require(old is None or (old["account"]==account and old["phase"]=="complete"),
                "Earlier passive pilot unresolved or differently owned")
        require(not IOC_JOURNAL.exists(),"Prior IOC reservation requires audited recovery")
        yield


def registration(account,slot):
    require(type(account) is str and account.startswith("delta-demo-") and type(slot) is int and
            slot>=FIRST and slot%300==0 and slot%3600 and slot//3600==(slot+600)//3600,
            "Invalid demo registration")
    require(sha256((ROOT/"round6_rules.py").read_bytes()).hexdigest()==RULE_HASH and
            sha256((ROOT/"round6-execution-study.md").read_bytes()).hexdigest()==PROTOCOL_HASH,
            "Study or frozen rule changed")
    return dict(study=PROTOCOL_HASH,rule=RULE_HASH,family=RULE,account=account,slot=slot,environment="india_testnet")


def stable_batch_id(binding):
    require(binding==registration(binding["account"],binding["slot"]),"Unverified study registration")
    material=f"{PROTOCOL_HASH}/{RULE_HASH}/{binding['account']}/{binding['slot']}"
    return f"r6-ioc-v1-{binding['slot']}-{sha256(material.encode()).hexdigest()[:16]}"


def observed_signal(row,binding,now):
    """Recompute the selected rule from recorded raw, already received Binance rows."""
    slot=binding["slot"];stable_batch_id(binding)
    require(row["slot"]==slot and slot<=row["started"]<=row["observed_at"]<=now<slot+60
            and not row["reasons"] and not row["revisions"] and all(not v for v in row["errors"].values()),
            "Incomplete, revised or expired decision")
    ext=row["external"]
    require(slot-60<=ext["started"]<=ext["finished"]<=slot and not ext["errors"],
            "Inputs absent in the registered prefetch window")
    features={};history={}
    for s in SYMBOLS:
        merged={t:dict(time=t) for t in range(slot-2400,slot-300,300)}
        received=[]
        for kind,endpoint in PATHS.items():
            raw=ext["receipts"][s+"/"+kind]
            url=urlsplit(raw["url"])
            expected=dict(symbol=[s+"T"],startTime=[str((slot-2400)*1000)],
                          endTime=[str((slot-300)*1000-1)],limit=["7"])
            expected["interval" if kind=="kline" else "period"]=["5m"]
            require(url.scheme+"://"+url.netloc+url.path==BINANCE+endpoint and not url.fragment and
                    parse_qs(url.query,strict_parsing=True,keep_blank_values=True)==expected and
                    ext["started"]<=raw["requested_at"]<=raw["received_at"]<=ext["finished"] and
                    raw["rows_sha256"]==digest(raw["rows"]),"Public input receipt mismatch")
            received.append(raw["received_at"])
            for t,fields in decode(kind,s,raw,slot-2400,7).items():
                require(ext["fingerprints"][f"{s}/{kind}/{t}"]==digest(fields),"Input fingerprint mismatch")
                merged[t].update(fields)
        require(list(merged.values())==ext["features"][s],"Derived feature mismatch")
        features[s]=[dict(r,received=max(received)) for r in merged.values()]
        history[s]=[dict(r,received=row["observed_at"]) for r in row["history"][s]]
        require([r["time"] for r in history[s]]==list(range(slot-7200,slot,300)) and
                all(0<number(r["low"])<=min(number(r["open"]),number(r["close"]))<=
                    max(number(r["open"]),number(r["close"]))<=number(r["high"]) and
                    number(r["volume"])>=0 for r in history[s]) and number(history[s][-1]["volume"])>0,
                "Registered Delta warm-up bars incomplete")
    require(digest([ext["features"],row["history"],row["products"],row["books"]])==row["market_input_sha256"],
            "Changed public market inputs")
    finding=row["findings"][RULE]
    sides=propose(ext["features"],{s:history[s][-1]["close"] for s in SYMBOLS})[RULE]
    require(sides and finding["sides"]==sides and finding["status"] in
            ("illustrative_budget_pass","prior_diagnostic_hold_window","lagged_planning_veto",
             "fresh_batch_plan_veto","combined_margin_or_risk_veto"),"Registered signal or inputs unverified")
    at=row["observed_at"]
    for s in SYMBOLS:
        q=row["books"][s]
        require(q["fresh"] is True and 0<=at-q["exchange_at"]<=3 and
                slot<=q["received_at"]<=at and q["exchange_at"]<=q["received_at"] and
                0<number(q["bid"])<number(q["ask"]) and
                number(q["ask_contracts"] if sides[s]>0 else q["bid_contracts"])>=3,
                "Original depth or freshness insufficient")
    return features,history


def price_cap(direction,bid,ask,tick):
    bid,ask,tick=map(number,(bid,ask,tick))
    require(direction in (-1,1) and tick>0 and 0<bid<=ask and bid%tick==ask%tick==0,"Invalid executable prices")
    price=ask*(1+D(".0003")) if direction==1 else bid*(1-D(".0003"))
    rounding=ROUND_FLOOR if direction==1 else ROUND_CEILING
    return (price/tick).to_integral_value(rounding=rounding)*tick


def plan(binding,features,bars,signal_received,markets,account_view,now):
    """Preview fixed signed price limits only when every causal input passes."""
    slot=binding["slot"]
    require(binding==registration(account_view["account"],slot) and account_view["environment"]=="india_testnet",
            "Wrong account or study")
    require(slot<=signal_received<=now<=slot+60 and 0<=now-account_view["asof"]<=3 and
            account_view["complete"] is True and account_view["flat_and_order_free"] is True and
            account_view["verified_daily_postings"] is True and account_view["legacy_holds"] is True,
            "Private or prospective observation missing")
    require(set(features)==set(bars)==set(markets)==set(SYMBOLS), "Incomplete portfolio")
    for s in SYMBOLS:
        require([r["time"] for r in features[s]]==list(range(slot-2400,slot-300,300)) and
                all(r["time"]+300<=r["received"]<=signal_received for r in features[s]) and
                [r["time"] for r in bars[s]]==list(range(slot-7200,slot,300)) and
                all(r["time"]+300<=r["received"]<=signal_received and number(r["close"])>0 for r in bars[s])
                and number(bars[s][-1]["volume"])>0,"Feature or Delta bar unavailable at signal receipt")
    sides=propose(features,{s:float(bars[s][-1]["close"]) for s in SYMBOLS})[RULE]
    require(sides and set(sides)==set(SYMBOLS),"Frozen rule has no complete four-direction signal")
    orders=[];prices={};terms={};products={}
    for s in SYMBOLS:
        m=markets[s];side=sides[s]
        bid,ask,tick,mark=map(number,(m["bid"],m["ask"],m["tick_size"],m["mark"]))
        require(m["symbol"]==s and m["operational"] is True and m["linear_usd"] is True and
                type(m["product_id"]) is int and m["product_id"]>0 and number(m["contract_value"])==VALUES[s]
                and m["leverage"] in (1,2,5) and type(m["leverage"]) is int and
                0<=number(m["taker_commission_rate"])<D(".01") and
                all(0<=now-m[t]<=3 for t in ("exchange_at","received_at","mark_at")) and
                m["exchange_at"]<=m["received_at"] and (ask-bid)/bid<=D(".003")
                and number(m["ask_size"] if side==1 else m["bid_size"])>=3,"Unknown, stale or thin product")
        cap=price_cap(side,bid,ask,tick)
        stop,target=levels(cap,tick,side)
        require(min(stop,target)<mark<max(stop,target),"Mark outside protective bracket")
        products[s]=m;prices[s]=cap
        orders.append(dict(symbol=s,quantity=str(3*VALUES[s]),leverage=m["leverage"]))
        cid=order_id(stable_batch_id(binding),"entry",s,0)
        terms[s]=dict(client_order_id=cid,symbol=s,product_id=m["product_id"],side="buy" if side==1 else "sell",
                      contracts=3,cap=str(cap),stop=str(stop),target=str(target))
    require(len({v["product_id"] for v in terms.values()})==4,"Duplicate product")
    loss=number(account_view["day_loss"]);cash=number(account_view["available"])
    require(cash>0 and loss>=0 and reserve(orders,prices,sides,products,cash,loss) is not None,
            "Cash or loss reserve insufficient")
    return dict(binding=binding,terms=terms,outcome="offline_preview",signal_received=signal_received)


def assess_leg(term,order,fills,position,brackets,owned_exit_fills=()):
    """Classify one exact entry with supplied *owned* immutable exit fills.

    Missing receipts remain unknown. Caller proves the provenance of reducing
    order IDs, private account identity and authoritative page completeness.
    """
    if order is None:return dict(outcome="unknown",remaining=None)
    side=term["side"];sign=1 if side=="buy" else -1
    require(order["client_order_id"]==term["client_order_id"] and order["product_id"]==term["product_id"]
            and order["product_symbol"]==term["symbol"] and order["side"]==side and order["size"]==3 and
            order["order_type"]=="limit_order" and order["time_in_force"]=="ioc" and order["reduce_only"] is False
            and number(order["limit_price"])==number(term["cap"])
            and number(order["bracket_stop_loss_price"])==number(term["stop"])
            and number(order["bracket_take_profit_price"])==number(term["target"])
            and (order.get("meta_data") or {}).get("bracket_stop_trigger_method")=="mark_price",
            "Different entry receipt")
    if order["state"] not in ("closed","cancelled","rejected"):return dict(outcome="unknown",remaining=None)
    seen=set();qty=0
    for f in fills:
        require(f["id"] not in seen and f["id"] is not None and str(f["order_id"])==str(order["id"]) and
                f["side"]==side and f["product_id"]==term["product_id"] and type(f["size"]) is int and
                f["size"]>0 and number(f["price"])>0 and sign*(number(f["price"])-number(term["cap"]))<=0,
                "Fill identity, side or price bound failed")
        seen.add(f["id"]);qty+=f["size"]
    require(0<=qty<=3 and qty==3-order["unfilled_size"] and (order["state"]!="rejected" or qty==0),
            "Unreconciled cumulative IOC quantity")
    exited=0
    for f in owned_exit_fills:
        require(f["id"] not in seen and f["id"] is not None and f["side"]==opposite(side) and
                f["product_id"]==term["product_id"] and type(f["size"]) is int and f["size"]>0 and
                f.get("verified_parent_client_id")==term["client_order_id"],"Exit ownership unverified")
        seen.add(f["id"]);exited+=f["size"]
    remain=qty-exited
    require(0<=remain<=3 and type(position) is int and position==sign*remain,"Unexplained signed inventory")
    trade=dict(product_id=term["product_id"],remaining_contracts=remain,position="long" if sign==1 else "short",
               stop_loss=term["stop"],target=term["target"])
    protected=bool(remain and all(b.get("parent_client_id")==term["client_order_id"] for b in brackets)
                   and verified_protection(trade,brackets))
    outcome=("rejected" if order["state"]=="rejected" else "unfilled") if not qty else "full" if qty==3 else "partial"
    return dict(outcome=outcome,filled=qty,remaining=remain,protected=protected,
                first_fill=min((number(f["time"]) for f in fills),default=None))


def phase(legs,now):
    """Read-only proposed portfolio phase; this intentionally emits no order payload."""
    require(set(legs)==set(SYMBOLS),"Missing symbol")
    if any(v["outcome"]=="unknown" for v in legs.values()):return "reconcile_unknown_and_protect_owned_residuals"
    if not any(v["remaining"] for v in legs.values()):return "verify_flat_and_reconcile_wallet"
    if any(v["outcome"]!="full" or v["remaining"]!=3 or not v["protected"] for v in legs.values()):
        return "verify_and_reduce_only_owned_residuals"
    first=min(v["first_fill"] for v in legs.values())
    require(0<first<=number(now),"Future or invalid first fill")
    return "verify_and_reduce_only_owned_residuals" if number(now)>=first+600 else "monitor_protection"
