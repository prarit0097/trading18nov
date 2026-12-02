"""Read-only accounting for the first registered four-bid Delta India demo cohort.

Run on demand in the pinned Delta MCP Python environment. Only the normalized
stdout summary is shareable. All journals and account payloads stay local.
"""
import asyncio
from collections import Counter
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from pilot_delta_broker import PinnedMCP, demo, integer, pages, result, stamp, wallet_identity
from pilot_lifecycle import SYMBOLS, VALUES, number, opposite, order_id, require
from pilot_supervisor import JOURNAL, RECEIPTS, RULE, VERSION, previous
from crypto_skills.delta_ledger import reconcile_trade

FINAL = {"cancelled", "closed", "rejected"}
VERIFIED = {"rejected_by_exchange", "never_submitted", "accepted_unfilled", "settled"}


def read_receipts(path, account):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT account FROM owner").fetchall()==[(account,)], "Receipt owner mismatch")
        return ({key:json.loads(value) for key,value in db.execute("SELECT id,request FROM attempts")},
                {key:(parent,product) for key,parent,product in db.execute("SELECT id,parent,product FROM children")})


def validate_batch(batch, attempts):
    require(batch["candidate"]==RULE and batch["version"]==VERSION and
            set(batch["terms"])==set(batch["quotes"])==set(SYMBOLS), "Unexpected registration")
    slot=batch["registered_expiry"]-120
    prefix=f"peer-dip-v1-{slot}-"
    suffix=batch["id"][len(prefix):]
    require(batch["id"].startswith(prefix) and len(suffix)==16 and
            all(c in "0123456789abcdef" for c in suffix), "Unexpected cohort ID")
    require(len({t["product_id"] for t in batch["terms"].values()})==4,"Repeated product binding")
    for symbol,q in batch["quotes"].items():
        t=batch["terms"][symbol]
        require(q["scheduled_slot"]==slot and q["side"]==t["side"]=="buy" and
                q["contracts"]==t["size"]==3 and t["symbol"]==symbol, "Different proposal")
    counters=Counter()
    ids=set()
    for cmd in batch["commands"]:
        kind,s=cmd["kind"],cmd["symbol"]
        require(s in SYMBOLS and cmd["account"]==batch["account"] and cmd["batch"]==batch["id"] and
                cmd["environment"]=="india_testnet" and cmd["product_id"]==batch["terms"][s]["product_id"]
                and cmd["id"]==order_id(batch["id"],kind,s,counters[kind,s]),"Invalid durable action")
        counters[kind,s]+=1
        ids.add(cmd["id"])
    require(set(attempts)<=ids and all(counters["entry",s]<=1 for s in SYMBOLS),
            "Receipt or entry outside registered cohort")


async def evidence(call, batch):
    await demo(call)
    since=int(batch["start"]*1e6)-1
    until=int(batch["last_step"]*1e6)+30_000_000
    async def collect():
        limits=dict(start_time_us=since,end_time_us=until)
        return await asyncio.gather(result(call,"get_wallet_balances",{}),
            result(call,"get_margined_positions",{}),pages(call,"get_open_orders",dict(states=["open","pending"]),"id"),
            pages(call,"get_order_history",limits,"id"),pages(call,"get_fills",limits,"id"),
            pages(call,"get_wallet_transactions",limits,"uuid"))
    first=await collect()
    second=await collect()
    await demo(call)
    for data in (first,second):
        require(wallet_identity(data[0])==batch["account"],"Unexpected private account")
    # Raw fills, order state and wallet events must agree across both paginated reads.
    def fingerprint(snapshot):
        _, pos, opened, history, fills, cash=snapshot
        return (sorted((str(r["product_id"]),integer(r["size"])) for r in pos),
                *(sorted(json.dumps(r,sort_keys=True) for r in rows) for rows in (opened,history,fills,cash)))
    require(fingerprint(first)==fingerprint(second),"Private evidence changed during review")
    return second


def leg_report(s,b,attempts,children,private, *, ioc=False):
    wallets,positions,open_orders,history,fills,cash=private
    usd,=(w for w in wallets if w["asset_symbol"]=="USD")
    owner,asset=usd["user_id"],usd["asset_id"]
    pid=b["terms"][s]["product_id"]
    entry=order_id(b["id"],"entry",s,0)
    require(not any(r["product_id"]==pid and integer(r["size"]) for r in positions)
            and not any(r["product_id"]==pid for r in open_orders),"Inventory not settled")
    by_client={}
    exits=set()
    owned_fills=[f for f in fills if f["product_id"]==pid and stamp(f["created_at"])>=b["start"]]
    orders=[o for o in history if o["product_id"]==pid]
    tx=[t for t in cash if t.get("product_id")==pid]
    require(all(t["user_id"]==owner and t["asset_id"]==asset for t in tx),"Wrong wallet asset or owner")
    require(all(o["user_id"]==owner and o["product_symbol"]==s and o["state"] in FINAL for o in orders),
            "Unknown order owner or state")
    commands={c["id"]:c for c in b["commands"] if c["symbol"]==s and c["kind"] in ("entry","close")}
    for o in orders:
        cid=o.get("client_order_id")
        if cid not in commands: continue
        c=commands[cid]
        receipt=attempts.get(cid,{})
        require(cid not in by_client and receipt.get("client_order_id")==cid and
                receipt["product_id"]==pid and receipt["side"]==c["side"]==o["side"]
                and receipt["size"]==c["size"]==o["size"] and
                o["reduce_only"] is (c["kind"]=="close"), "Order binding mismatch")
        by_client[cid]=o
        if c["kind"]=="close": exits.add(str(o["id"]))
    require(all(cid in by_client for cid in commands if cid in attempts),
            "Attempt lacks an authoritative terminal order")
    seen=b["seen"][s]
    if entry not in by_client:
        require(entry not in attempts and not owned_fills and seen["filled"]==seen["exited"]==0
                and not orders and not tx,"Unresolved entry receipt")
        return dict(status="never_submitted",net_usd=None)
    parent=by_client[entry]
    entry_oid=str(parent["id"])
    p=b["terms"][s]
    side=p["side"]
    require(side in ("buy","sell") and parent["order_type"]=="limit_order" and parent["side"]==side and
            number(parent["limit_price"])==number(p["limit"]), "Entry side or limit mismatch")
    if ioc:
        req=attempts[entry]
        require(req["time_in_force"]==parent["time_in_force"]=="ioc" and req["post_only"] is False and
                parent.get("post_only") is not True and number(req["limit_price"])==number(p["limit"])
                and number(parent["bracket_stop_loss_price"])==number(p["stop"])
                and number(parent["bracket_take_profit_price"])==number(p["target"])
                and (parent.get("meta_data") or {}).get("bracket_stop_trigger_method",parent.get("bracket_stop_trigger_method"))=="mark_price",
                "Unknown IOC order terms")
    else:
        require(side=="buy" and attempts[entry]["post_only"] is True,"Invalid original passive buy")
    tracked={str(o["id"]) for o in by_client.values()}
    for o in orders:
        oid=str(o["id"])
        if oid in tracked: continue
        meta=o.get("meta_data") or {}
        linked=(children.get(oid)==(entry,pid) or
                (meta.get("parent_type")=="order" and str(meta.get("parent_id"))==entry_oid))
        kind=o.get("stop_order_type")
        price=p["stop"] if kind=="stop_loss_order" else p["target"]
        require(linked and o.get("bracket_order") is True and o.get("reduce_only") is True
                and o["side"]==opposite(p["side"]) and kind in ("stop_loss_order","take_profit_order")
                and o.get("stop_trigger_method")=="mark_price" and number(o["stop_price"])==number(price),
                "Unattributable order on registered product")
        exits.add(oid)
    totals=Counter()
    for f in owned_fills:
        oid=str(f["order_id"])
        require(f.get("user_id",owner)==owner and f.get("settling_asset_id")==asset and
                integer(f["size"])>0 and number(f["price"])>0 and number(f["commission"]).is_finite() and
                ((oid==entry_oid and f["side"]==side and f["role"]==("taker" if ioc else "maker") and
                  (number(f["price"])-number(p["limit"]))*(1 if side=="buy" else -1)<=0)
                 or (oid in exits and f["side"]==opposite(side))),
                "Foreign execution or wrong asset/side")
        totals[oid]+=integer(f["size"])
    require(all(totals[str(o["id"])]==integer(o["size"])-integer(o["unfilled_size"]) for o in orders),
            "Order and fill sizes differ")
    n=totals[entry_oid]
    require(0<=n<=3 and n==sum(totals[x] for x in exits)==seen["filled"]==seen["exited"],
            "Lifecycle and account quantities differ")
    if not n:
        require(not tx and parent["state"] in ("rejected","cancelled"),"Unfilled state unverified")
        status="rejected_by_exchange" if parent["state"]=="rejected" else "accepted_unfilled"
        return dict(status=status,filled_contracts=0,net_usd=None)
    require(parent["state"] in ("closed","cancelled"),"Invalid filled order state")
    fees={str(f["id"]):number(f["commission"]) for f in owned_fills}
    postings=[(str((t.get("meta_data") or {}).get("fill_uuid")),-number(t["amount"]))
              for t in tx if t["transaction_type"]=="commission"]
    require(len(fees)==len(owned_fills)==len(postings) and dict(postings)==fees,"Fee-to-fill linkage incomplete")
    trade=dict(order_id=entry_oid,contracts=n,position="long" if side=="buy" else "short",product_id=pid,contract_value=str(VALUES[s]))
    row=reconcile_trade(trade,owned_fills,cash,positions,entry_contracts={entry_oid:n})
    require(row["status"]=="closed" and set(row["fill_ids"])=={f["id"] for f in owned_fills},
            "Fill, cashflow or funding reconciliation incomplete")
    fee,net,funding=map(number,(row["actual_commission"],row["net_pnl"],row["funding"]))
    return dict(status="settled",filled_contracts=n,gross_usd=str(net+fee-funding),fees_usd=str(fee),
                funding_usd=str(funding),net_usd=str(net))


def report(batch, attempts, children, private):
    validate_batch(batch,attempts)
    require(batch["phase"]=="complete" and wallet_identity(private[0])==batch["account"],"Pending or wrong account")
    legs={}
    for symbol in SYMBOLS:
        try:
            legs[symbol]=leg_report(symbol,batch,attempts,children,private)
        except (ValueError,TypeError,KeyError,ArithmeticError,IndexError):
            legs[symbol]=dict(status="unverified",net_usd=None)
    settled=[r for r in legs.values() if r["status"]=="settled"]
    complete=all(r["status"] in VERIFIED for r in legs.values())
    return dict(status="verified" if complete else "reconciliation_pending",family=RULE,legs=legs,
                verified_roundtrips=len(settled),net_usd=str(sum((Decimal(r["net_usd"]) for r in settled),
                Decimal(0))) if complete and settled else None)


async def run():
    batch=previous(JOURNAL)
    if batch is None:
        return dict(status="no_registered_cohort",verified_roundtrips=0,net_usd=None)
    if batch["phase"]!="complete":
        return dict(status="lifecycle_in_progress",verified_roundtrips=0,net_usd=None)
    attempts,children=read_receipts(RECEIPTS,batch["account"])
    validate_batch(batch,attempts)
    private=await asyncio.wait_for(PinnedMCP().run(lambda call:evidence(call,batch)),40)
    return report(batch,attempts,children,private)


if __name__=="__main__":
    try:
        out=asyncio.run(run())
    except (Exception,KeyboardInterrupt) as err:
        out=dict(status="reconciliation_pending",reason=type(err).__name__,net_usd=None)
    print(json.dumps(out,sort_keys=True,allow_nan=False))
