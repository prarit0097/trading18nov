"""Read-only reconciliation for a resolved, independently bound flexible demo cohort."""
from collections import Counter
from hashlib import sha256

from basket_replay import D
from pilot_lifecycle import number, order_id, opposite, require
from pilot_settlement import FINAL, integer, reconcile_trade, stamp, wallet_identity
from roster_books import FIVE, blob


def balanced_leg(symbol, record, cohort, observation, asset, owner):
    _,positions,opened,history,fills,cash = observation
    pid, side = record["product_id"], record["side"]
    require(side in ("buy","sell") and number(record["contract_value"])>0,"Unbound side or contract size")
    require(not any(x["product_id"]==pid and integer(x["size"]) for x in positions)
            and not any(x["product_id"]==pid for x in opened),"Residual inventory or order")
    start=cohort["start"]
    orders=[r for r in history if r["product_id"]==pid]
    events=[r for r in fills if r["product_id"]==pid]
    wallet=[r for r in cash if r.get("product_id")==pid]
    require(all(r["user_id"]==owner and r["asset_id"]==asset for r in wallet),
            "Incorrect wallet asset or account")
    require(all(start<=stamp(r["created_at"])<=cohort["settled_at"] for r in events),
            "Execution outside bound cohort")
    ids={str(r["id"]):r for r in orders}
    require(len(ids)==len(orders) and all(r["user_id"]==owner and r["product_symbol"]==symbol
                and r["state"] in FINAL for r in orders),"Unverified order identity or terminal state")
    known={str(r["id"]):r for r in record["exit_orders"]}
    require(len(known)==len(record["exit_orders"]),"Duplicate close order binding")
    entry=record.get("entry_order")
    if entry is None:
        require(not orders and not events and not wallet and not known,"Unattributed activity")
        return dict(status="never_submitted",filled_contracts=0,net_usd=None)
    parent=str(entry)
    require(parent not in known and set(ids)==set(known)|{parent},"Foreign or missing order")
    begin=ids[parent]
    require(begin["client_order_id"]==order_id(cohort["id"],"entry",symbol,0)
            and begin["order_type"]=="limit_order" and begin["time_in_force"]=="ioc"
            and begin["reduce_only"] is False and begin["side"]==side
            and integer(begin["size"])==3 and number(begin["limit_price"])==number(record["limit"])
            and number(begin["bracket_stop_loss_price"])==number(record["stop"])
            and number(begin["bracket_take_profit_price"])==number(record["target"])
            and (begin.get("meta_data") or {}).get("bracket_stop_trigger_method",
                 begin.get("bracket_stop_trigger_method"))=="mark_price","Incorrect original IOC entry")
    for oid,expected in known.items():
        ending=ids[oid]
        require(ending["side"]==opposite(side) and ending["reduce_only"] is True,
                "Closing order cannot reverse the position")
        if expected["kind"]=="close":
            require(ending["client_order_id"]==order_id(cohort["id"],"close",symbol,expected["index"]),
                    "Wrong closing intent")
        else:
            meta=ending.get("meta_data") or {}
            kind=expected["kind"]
            require(kind in ("stop_loss_order","take_profit_order") and ending["bracket_order"] is True
                    and ending["stop_order_type"]==kind and ending["stop_trigger_method"]=="mark_price"
                    and meta.get("parent_type")=="order" and str(meta.get("parent_id"))==parent
                    and number(ending["stop_price"])==number(record["stop" if kind=="stop_loss_order" else "target"]),
                    "Unauthenticated protection order")
    totals=Counter()
    fees={}
    direction=1 if side=="buy" else -1
    for r in events:
        oid=str(r["order_id"]);fid=str(r["id"])
        require(oid in ids and fid not in fees and r.get("user_id",owner)==owner
                and r["settling_asset_id"]==asset and r["side"]==ids[oid]["side"]
                and integer(r["size"])>0 and number(r["price"])>0
                and (oid!=parent or r["role"]=="taker" and direction*(number(r["price"])-number(record["limit"]))<=0),
                "Misattributed, duplicate or beyond-cap fill")
        totals[oid]+=integer(r["size"])
        fees[fid]=number(r["commission"])
    require(all(totals[oid]==integer(o["size"])-integer(o["unfilled_size"]) for oid,o in ids.items()),
            "Order sizes do not match fills")
    size=totals[parent]
    require(0<=size<=3 and size==sum(totals[oid] for oid in known),"Entry/exit quantities do not balance")
    if not size:
        require(not wallet and begin["state"] in ("cancelled","rejected"),"Unproved no-fill result")
        return dict(status="unfilled",filled_contracts=0,net_usd=None)
    require(begin["state"] in ("closed","cancelled"),"Invalid terminal filled entry")
    mapped=[(str((x.get("meta_data") or {}).get("fill_uuid")),-number(x["amount"])) for x in wallet
            if x["transaction_type"]=="commission"]
    require(len(mapped)==len(fees) and dict(mapped)==fees,"Commission postings do not match fills")
    trade=dict(order_id=parent,contracts=size,position="long" if side=="buy" else "short",
               product_id=pid,contract_value=record["contract_value"])
    row=reconcile_trade(trade,events,cash,positions,entry_contracts={parent:size})
    require(row["status"]=="closed" and set(row["fill_ids"])=={x["id"] for x in events},
            "Unreconciled funding, fees or proceeds")
    net,commission,funding=map(number,(row["net_pnl"],row["actual_commission"],row["funding"]))
    return dict(status="settled" if size==3 else "partial_recovered",filled_contracts=size,
                gross_usd=str(net+commission-funding),fees_usd=str(commission),funding_usd=str(funding),net_usd=str(net))


def reconcile(cohort, expected_sha256, observation):
    """Evaluate already authenticated, stable receipt snapshots without an account transport."""
    require(sha256(blob(cohort)).hexdigest()==expected_sha256 and cohort["environment"]=="india_testnet"
            and cohort["phase"]=="complete","Changed, unresolved or wrong-environment cohort")
    wallets,positions,opened,history,fills,cash=observation
    require(wallet_identity(wallets)==cohort["account"],"Unknown demo account")
    usd,=(r for r in wallets if r["asset_symbol"]=="USD")
    roster=cohort["roster"]
    products={r["product_id"] for r in cohort["legs"].values()}
    require(len(roster)==len(set(roster))==len(products)==4 and set(roster)<=set(FIVE)
            and set(roster)==set(cohort["legs"]) and all(type(x) is int and x>0 for x in products),
            "Invalid registered four-product set")
    require(all(r["product_id"] in products for r in history+fills) and
            all(r.get("product_id") in products for r in cash),"Foreign order, fill or wallet posting")
    for identities in ([r["id"] for r in history], [r["id"] for r in fills],
                       [r.get("uuid") or r.get("id") for r in cash]):
        require(all(i is not None and str(i).strip() for i in identities)
                and len(set(map(str, identities))) == len(identities),
                "Repeated exchange receipt or missing identity")
    legs={s:balanced_leg(s,cohort["legs"][s],cohort,observation,usd["asset_id"],usd["user_id"]) for s in roster}
    closed=[r for r in legs.values() if r["net_usd"] is not None]
    full=sum(r["status"]=="settled" for r in closed)
    times=[stamp(row["created_at"]) for row in fills]
    duration=max(times)-min(times) if times else None
    return dict(status="reconciled",legs=legs,full_round_trips=full,
                partial_recoveries=len(closed)-full,full_basket_completed=full==4,
                first_to_last_fill_seconds=duration,within_ten_minutes=duration<=600 if duration is not None else None,
                net_usd=str(sum(D(r["net_usd"]) for r in closed)) if closed else None)
