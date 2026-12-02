"""Synchronous pilot_lifecycle adapter using the project's pinned Delta MCP.

Default operation is read-only. Supply a private local receipts path, the
verified account identity and an explicit write switch for supervised use.
The coordinator owns scheduling, TTL cancellation and recovery. Never retry
an uncertain private write, assume REST atomicity or adopt an unlinked child.
"""
import asyncio
from collections import Counter, defaultdict
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import time

from pilot_lifecycle import Pilot, SYMBOLS, VALUES, order_id, opposite, require, signed


def stamp(value):
    date = datetime.fromisoformat(value)
    require(date.utcoffset() is not None, "Untimed exchange evidence")
    return date.timestamp()


def integer(value):
    n = D(str(value))
    require(n.is_finite() and n == n.to_integral_value(), "Non-integral quantity")
    return int(n)


def wallet_identity(wallets):
    owners = {str(w["user_id"]) for w in wallets}
    require(len(owners) == 1 and owners.isdisjoint({"","None"}), "Account identity unavailable")
    return "delta-demo-" + sha256(("india_testnet:"+owners.pop()).encode()).hexdigest()[:24]


class PinnedMCP:
    """The pinned local client manages its own credential store."""
    async def run(self, action):
        from account_preflight import authenticated
        return await authenticated(action)


async def result(call, name, args):
    response = await call(name,args)
    # Pinned MCP strips the HTTP success envelope and raises on tool errors.
    require(response.get("success",True) is True and "result" in response, f"Incomplete response from {name}")
    return response["result"]


async def demo(call, writing=False):
    status = await call("get_connection_status",{})
    require(status.get("environment") == "india_testnet" and status.get("account_tools_available") is True,
            "Authenticated india_testnet session required")
    if writing:
        require(status.get("trading_tools_available") is True,"No demo trading permission")


async def pages(call, name, args, key):
    found, cursors, rows = set(), set(), []
    params = dict(args, page_size=100)
    for _ in range(48):
        response = await call(name,params)
        require(response.get("success",True) is True and isinstance(response.get("result"),list)
                and isinstance(response.get("meta"),dict) and "after" in response["meta"],
                f"Unverified pagination for {name}")
        for row in response["result"]:
            ident = str(row[key])
            require(ident not in found and ident not in ("None",""), "Ambiguous history page")
            found.add(ident)
            rows.append(row)
        cursor = response["meta"]["after"]
        if cursor is None or cursor == "":
            return rows
        require(isinstance(cursor,str) and cursor not in cursors, "Repeated pagination cursor")
        cursors.add(cursor)
        params = dict(params, after=cursor)
    raise ValueError("Private page limit reached")


async def market(call, symbol):
    product, ticker = await asyncio.gather(result(call,"get_product",dict(symbol=symbol)),
                                          result(call,"get_ticker",dict(symbol=symbol)))
    pid = product["id"]
    require(product["symbol"] == ticker["symbol"] == symbol and ticker["product_id"]==pid,
            "Market identity mismatch")
    leverage = await result(call,"get_product_leverage",dict(product_id=pid))
    return dict(product_id=pid,tick=product["tick_size"],contract_value=product["contract_value"],
                leverage=integer(leverage["leverage"]),bid=ticker["quotes"]["best_bid"],
                ask=ticker["quotes"]["best_ask"],mark=ticker["mark_price"],timestamp=ticker["timestamp"]/1e6,
                operational=product["trading_status"]=="operational" and product["state"]=="live",
                taker_fee=product["taker_commission_rate"],
                linear_usd=(product["notional_type"]=="vanilla" and product["is_quanto"] is False
                and product["contract_type"]=="perpetual_futures"
                and product["contract_unit_currency"]==product["underlying_asset"]["symbol"]==symbol[:-3]
                and product["quoting_asset"]["symbol"]==product["settling_asset"]["symbol"]=="USD"))


async def private(call, since, midnight):
    # Open and historical orders are independently queried; inconsistencies are rejected below.
    return await asyncio.gather(result(call,"get_wallet_balances",{}),result(call,"get_margined_positions",{}),
        pages(call,"get_open_orders",dict(states=["open","pending"]),"id"),
        pages(call,"get_order_history",dict(start_time_us=since),"id"),
        pages(call,"get_fills",dict(start_time_us=min(since,midnight)),"id"),
        pages(call,"get_wallet_transactions",dict(start_time_us=midnight),"uuid"))


def private_signature(data):
    wallet,positions,opened,closed,fills,cash=data
    def select(rows, keys):
        return sorted(tuple(str(r.get(k)) for k in keys) for r in rows)
    # Prices/UPNL drift; identity, signed inventory, cashflows, orders and fills must agree.
    order_keys=("id","user_id","product_id","side","state","size","unfilled_size","updated_at")
    return (select(wallet,("user_id","asset_id","balance")),
            select(positions,("product_id","size","id")),
            select(opened,order_keys),select(closed,order_keys),
            select(fills,("id","order_id","product_id","side","price","size")),
            select(cash,("uuid","user_id","asset_id","transaction_type","amount")))


def day_loss(cash, fills, usd_asset_id, midnight):
    loss = D(0)
    fees = defaultdict(lambda:D(0))
    posted, reduced = Counter(), Counter()
    risk_known = True
    for row in cash:
        kind = row["transaction_type"]
        if kind in ("deposit","withdrawal","transfer","sub_account_transfer"):
            continue
        if row["asset_id"] != usd_asset_id or kind not in ("commission","funding","cashflow","settlement"):
            risk_known=False
            continue
        amount=D(str(row["amount"]))
        require(amount.is_finite(),"Invalid wallet posting")
        loss -= amount
        if kind=="commission":
            fees[str((row.get("meta_data") or {}).get("fill_uuid"))] -= amount
        elif kind in ("settlement","cashflow"):
            meta=row.get("meta_data") or {}
            if meta.get("exit_price") is None or meta.get("position_size") is None:
                risk_known=False
            else:
                posted[(row["product_id"],D(str(meta["exit_price"])))] += abs(integer(meta["position_size"]))
    for f in fills:
        if stamp(f["created_at"])*1e6 < midnight: continue
        if f.get("settling_asset_id")!=usd_asset_id or abs(D(str(f["commission"]))-fees[str(f["id"])])>D(".00000001"):
            risk_known=False
        position=(f.get("meta_data") or {}).get("new_position") or {}
        if position.get("size") is None or f.get("side") not in ("buy","sell"):
            risk_known=False
            continue
        qty=integer(f["size"]); before=integer(position["size"])-signed(f["side"])*qty
        if before*signed(f["side"]) < 0:
            reduced[(f["product_id"],D(str(f["price"])))] += min(qty,abs(before))
    risk_known = risk_known and posted==reduced
    return str(max(D(0) if risk_known else D(30),loss)),risk_known


class DeltaPilotBroker:
    def __init__(self, receipts, *, account, write=False, permission=None, batch_id=None, transport=None,
                 clock=time.time, timeout=14):
        self.path=Path(receipts)
        self.account=account
        self.write=write is True
        self.permission=permission
        self.batch_id=batch_id
        self.transport=transport or PinnedMCP()
        self.clock=clock
        self.timeout=timeout
        self.batch=None
        require(0 < timeout <= 15, "Bounded private snapshot timeout required")
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS owner (id INTEGER PRIMARY KEY, account TEXT NOT NULL)")
            db.execute("INSERT OR IGNORE INTO owner VALUES (1,?)",(account,))
            require(db.execute("SELECT account FROM owner WHERE id=1").fetchone()==(account,),
                    "Receipts belong to another account")
            db.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, request TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS local_refusals (id TEXT PRIMARY KEY, batch_id TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS children (id TEXT PRIMARY KEY, parent TEXT NOT NULL, product INTEGER NOT NULL)")

    def db(self):
        db=sqlite3.connect(self.path,timeout=3)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def run(self, action):
        async def limited():
            return await asyncio.wait_for(self.transport.run(action),self.timeout)
        return asyncio.run(limited())

    def snapshot(self,batch):
        self.batch=None
        view=self.run(partial(self._snapshot,batch=batch))
        self.batch=deepcopy(batch)
        return view

    async def _snapshot(self,call,*,batch):
        require(batch["account"]==self.account,"Wrong pilot account")
        begin=self.clock()
        zone=timezone(timedelta(hours=5,minutes=30))
        midnight=int(datetime.fromtimestamp(begin,zone).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()*1e6)
        since=int(batch["start"])*1_000_000-1
        await demo(call)
        before, markets=await asyncio.gather(private(call,since,midnight),asyncio.gather(*(self.market_snapshot(call,s) for s in SYMBOLS)))
        after=await private(call,since,midnight)
        await demo(call)
        end=self.clock()
        require(0<=end-begin<=15 and wallet_identity(before[0])==wallet_identity(after[0])==self.account
                and private_signature(before)==private_signature(after),"Private account changed during observation")
        wallets,positions,opened,closed,fills,cash=after
        usd, = (w for w in wallets if w["asset_symbol"]=="USD")
        owner=usd["user_id"]
        seen_ids={r.get("client_order_id") for r in [*opened,*closed]}
        for c in batch["commands"]:
            if c["kind"] not in ("entry","close") or c["id"] in seen_ids:
                continue
            try:
                args=dict(client_order_id=c["id"])
                order=await result(call,"get_order_by_id",args)
                again=await result(call,"get_order_by_id",args)
            except RuntimeError:
                # A missing lookup, including a failed request, is not an authoritative rejection.
                continue
            require(order==again and order["client_order_id"]==c["id"] and order["state"] in
                    ("closed","cancelled","rejected"),"Direct lookup disagrees with coherent open/history pages")
            closed.append(order)
        end=self.clock()
        require(0<=end-begin<=15,"Direct lookup exceeded private observation bound")
        require(all(r.get("user_id",owner)==owner for group in (positions,opened,closed,cash) for r in group),
                "Mixed private-account evidence")
        daily,verified=day_loss(cash,fills,usd["asset_id"],midnight)
        mapping=dict(zip(SYMBOLS,markets))
        legs,status,foreign=self._owned(batch,mapping,positions,opened,closed,fills)
        first_usd, = (w for w in before[0] if w["asset_symbol"]=="USD")
        return dict(complete=True,account=self.account,environment="india_testnet",asof=end,
                    sampled_from=begin,markets=mapping,
                    daily_loss=daily,daily_postings_linked=verified,foreign_activity=foreign,
                    available=str(min(D(usd["available_balance"]),D(first_usd["available_balance"]))),
                    legs=legs,commands=status)

    market_snapshot = staticmethod(market)

    @staticmethod
    def validate_entry_order(o, c):
        require(o["order_type"]=="limit_order" and o["time_in_force"]=="gtc" and
                o.get("post_only") is not False and D(o["limit_price"])==D(c["limit"])
                and D(o["bracket_stop_loss_price"])==D(c["bracket_stop_loss_price"])
                and D(o["bracket_take_profit_price"])==D(c["bracket_take_profit_price"])
                and (o.get("meta_data") or {}).get("bracket_stop_trigger_method",
                    o.get("bracket_stop_trigger_method"))=="mark_price","Attached price/trigger mismatch")

    @staticmethod
    def validate_entry_fill(f, entry, pid):
        require(integer(f["size"])>0 and f["role"]=="maker" and f["product_id"]==pid and f["side"]==entry["side"]
                and (D(str(f["price"]))-D(entry["limit_price"]))*signed(entry["side"])<=0,
                "Entry execution deviates from confirmed passive intent")

    async def prepare_entry(self, call, batch, c, v):
        s=c["symbol"]
        leg=v["legs"][s]
        term=batch["terms"][s]
        pid=term["product_id"]
        now=self.clock()
        require(self.permission==(batch["candidate"],batch["version"]) and not any(x["kind"]=="entry" and x["symbol"]==s for x in batch["commands"]) and not v["foreign_activity"]
                and v["daily_postings_linked"] and leg["entry_state"]=="absent" and leg["position"]==0
                and c["size"]==3 and c["side"]==term["side"] and c["limit"]==term["limit"]
                and c["post_only"] is True and c["reduce_only"] is False and c["time_in_force"]=="gtc"
                and c["order_type"]=="limit" and c["bracket_stop_loss_price"]==term["stop"]
                and c["bracket_take_profit_price"]==term["target"] and c["bracket_stop_trigger_method"]=="mark_price"
                and c["cancel_at"]==c["dispatch_before"]==batch["expiry"] and now<batch["expiry"],
                "Expired, unapproved or altered entry")
        pending=[sym for sym in SYMBOLS if not any(x["kind"]=="entry" and x["symbol"]==sym for x in batch["commands"])]
        for sym in pending:
            require(Pilot.terms(batch["quotes"][sym],v["markets"][sym],D(str(now)))==batch["terms"][sym],
                    "Approved market terms changed")
        require(sum(D(batch["terms"][sym]["margin"]) for sym in pending)<=D(v["available"])*D(".8")
                and sum(D(t["risk"]) for t in batch["terms"].values())+D(v["daily_loss"])<=30,
                "Private margin/risk budget changed")
        for sym in set(SYMBOLS)-set(pending):
            other=v["legs"][sym]
            require(other["attributable"] and not other["exited"] and other["entry_state"] in ("filled","open")
                    and Pilot.protected(batch,sym,batch["terms"][sym],other),"Earlier pilot leg changed")
        return dict(product_id=pid,client_order_id=c["id"],size=3,side=c["side"],order_type="limit_order",
                  limit_price=c["limit"],time_in_force="gtc",post_only=True,reduce_only=False,
                  bracket_stop_loss_price=term["stop"],bracket_take_profit_price=term["target"],
                  bracket_stop_trigger_method="mark_price")

    def _owned(self,batch,markets,positions,opened,closed,fills):
        cmds=batch["commands"]
        ids={c["id"]:c for c in cmds}
        require(len(ids)==len(cmds),"Duplicate durable command")
        led={}; statuses={k:"unknown" for k in ids}; foreign=False
        active_positions={r["product_id"]:r for r in positions if integer(r["size"])}
        require(len(active_positions)==sum(integer(r["size"])!=0 for r in positions),"Duplicate active position")
        pids={m["product_id"] for m in markets.values()}
        foreign=any(pid not in pids for pid in active_positions)
        orders={str(o["id"]):o for o in [*opened,*closed]}
        require(len(orders)==len(opened)+len(closed),"Overlapping order pages or changing order state")
        linked={}; recognized=set()
        for k,o in orders.items():
            cid=o.get("client_order_id")
            if cid not in ids:continue
            c=ids[cid]
            require(c["kind"] in ("entry","close") and c["product_id"]==o["product_id"]
                    and c["symbol"]==o["product_symbol"] and c["side"]==o["side"] and c["size"]==o["size"]
                    and o.get("reduce_only") is (c["kind"]=="close"),"Order does not match durable intent")
            require(cid not in linked,"Repeated venue client ID")
            if c["kind"]=="entry":
                self.validate_entry_order(o,c)
            else:
                require(o["order_type"]=="market_order","Exit type mismatch")
            linked[cid]=o;recognized.add(k)
            require(o["state"] in ("open","pending","closed","cancelled","rejected"),"Unknown private order state")
            statuses[cid]="active" if o["state"] in ("open","pending") else "terminal"
        fills_by={}
        episode=[f for f in fills if stamp(f["created_at"])>=batch["start"]]
        for f in episode:
            fills_by.setdefault(str(f["order_id"]),[]).append(f)
        with closing(self.db()) as db, db:
            unsent={r[0] for r in db.execute("SELECT id FROM local_refusals WHERE batch_id=? AND "
                    "NOT EXISTS (SELECT 1 FROM attempts WHERE attempts.id=local_refusals.id)",(batch["id"],))}
            require(unsent.isdisjoint(linked),"Locally unsent action has an exchange order")
            for cid in unsent.intersection(ids):
                statuses[cid]="absent"
            for s in SYMBOLS:
                pid=markets[s]["product_id"]
                parent=order_id(batch["id"],"entry",s,0)
                entry=linked.get(parent)
                term=batch.get("terms",{}).get(s)
                position=active_positions.get(pid,{})
                qty=integer(position.get("size",0))
                entry_fills=fills_by.get(str(entry["id"]),[]) if entry else []
                for f in entry_fills:
                    self.validate_entry_fill(f,entry,pid)
                filled=sum(integer(f["size"]) for f in entry_fills)
                first=min((stamp(f["created_at"]) for f in entry_fills),default=None)
                state="unknown" if parent in ids and parent not in unsent else "absent"
                terminal=None
                if entry:
                    state={"open":"open","pending":"open","closed":"filled","cancelled":"cancelled","rejected":"rejected"}[entry["state"]]
                    require(filled==entry["size"]-entry["unfilled_size"],"Order and fill totals disagree")
                    if state=="filled":
                        terminal=max(stamp(f["created_at"]) for f in entry_fills)
                    elif state in ("cancelled","rejected"):
                        terminal=stamp(entry["updated_at"])
                brackets=[]
                close_oids={str(linked[c["id"]]["id"]) for c in cmds if c["symbol"]==s and
                            c["kind"]=="close" and c["id"] in linked}
                children=[]
                for oid,o in orders.items():
                    if o["product_id"]!=pid or o.get("bracket_order") is not True:continue
                    meta=o.get("meta_data") or {}
                    prior=db.execute("SELECT parent,product FROM children WHERE id=?",(oid,)).fetchone()
                    direct=bool(entry and meta.get("parent_type")=="order" and
                                str(meta.get("parent_id"))==str(entry["id"]))
                    native=bool(entry and filled and position.get("id") is not None and
                                meta.get("parent_type")=="position" and str(meta.get("parent_id"))==str(position["id"])
                                and first is not None and stamp(o["created_at"])>=first and
                                qty*signed(term["side"])>0 and abs(qty)<=filled)
                    if not (direct or native or prior==(parent,pid)):continue
                    typ=o.get("stop_order_type")
                    if not term or typ not in ("stop_loss_order","take_profit_order"):continue
                    price=term["stop"] if typ=="stop_loss_order" else term["target"]
                    if (o.get("reduce_only") is not True or o["side"]!=opposite(term["side"])
                            or o.get("stop_trigger_method")!="mark_price" or D(o["stop_price"])!=D(price)):continue
                    children.append((oid,o,native))
                # Position-parented children are safe to adopt only after proving this whole position episode.
                owned_exits=close_oids|{oid for oid,_,_ in children}
                reductions=[f for oid in owned_exits for f in fills_by.get(oid,[])]
                require(all(integer(f["size"])>0 and term and f["product_id"]==pid and
                            f["side"]==opposite(term["side"]) for f in reductions),
                        "Unknown reduction side or product")
                for oid in owned_exits:
                    order=orders[oid]
                    require(sum(integer(f["size"]) for f in fills_by.get(oid,[]))==
                            integer(order["size"])-integer(order["unfilled_size"]),
                            "Reduction executions disagree with order history")
                exited=sum(integer(f["size"]) for f in reductions)
                own_ids=owned_exits|({str(entry["id"])} if entry else set())
                attributable=(exited<=filled and qty==(filled-exited)*(signed(term["side"]) if term else 1)
                              and not any(f["product_id"]==pid and str(f["order_id"]) not in own_ids for f in episode))
                for oid,o,native in children:
                    if native and not attributable:continue
                    db.execute("INSERT OR IGNORE INTO children VALUES (?,?,?)",(oid,parent,pid))
                    require(db.execute("SELECT parent,product FROM children WHERE id=?",(oid,)).fetchone()==(parent,pid),
                            "Conflicting bracket ownership")
                    recognized.add(oid)
                    if o["state"] in ("pending","open"):
                        brackets.append(dict(o,parent_client_id=parent))
                led[s]=dict(entry_state=state,filled=filled,exited=exited,first_fill=first,terminal_at=terminal,
                            last_exit=max((stamp(f["created_at"]) for f in reductions),default=None),
                            position=qty,attributable=attributable,brackets=brackets)
                for c in cmds:
                    if c["symbol"]!=s:continue
                    if c["kind"]=="cancel_entry":
                        statuses[c["id"]]="terminal" if statuses.get(parent)=="terminal" else "unknown"
                    elif c["kind"].startswith("cancel_bracket_"):
                        key=str(c["target_order_id"])
                        if key in recognized and orders[key]["state"] in ("cancelled","closed","rejected"):
                            statuses[c["id"]]="terminal"
        foreign |= any(str(o["id"]) not in recognized for o in opened)
        foreign |= any(str(o["id"]) not in recognized and stamp(o["created_at"])>=batch["start"] for o in closed)
        foreign |= any(str(f["order_id"]) not in recognized for f in episode)
        return led,statuses,foreign

    def dispatch(self, command):
        require(self.write and self.batch is not None and self.batch_id==self.batch["id"],
                "Demo dispatch disabled or missing exact batch binding")
        try:
            return self.run(partial(self._dispatch,command=command,batch=self.batch))
        except Exception:
            # All venue mutations commit an attempt before sending. A local validation
            # failure can therefore be proved unsent, while a lost venue reply stays unknown.
            with closing(self.db()) as db,db:
                db.execute("INSERT OR IGNORE INTO local_refusals SELECT ?,? WHERE NOT EXISTS "
                           "(SELECT 1 FROM attempts WHERE id=?)",
                           (command["id"],self.batch_id,command["id"]))
            raise

    async def _dispatch(self,call,*,command,batch):
        c=command
        s,kind=c["symbol"],c["kind"]
        prior=[x for x in batch["commands"] if x["symbol"]==s and x["kind"]==kind]
        require(s in SYMBOLS and c["environment"]=="india_testnet" and c["account"]==self.account
                and c["batch"]==batch["id"] and c["id"]==order_id(batch["id"],kind,s,len(prior)),
                "Command identity mismatch")
        await demo(call,writing=True)
        v=await self._snapshot(call,batch=batch)
        leg=v["legs"][s]
        term=batch["terms"][s]; pid=term["product_id"]
        require(pid==c["product_id"]==v["markets"][s]["product_id"],"Changed product binding")
        name="place_order"
        if kind=="entry":
            args=await self.prepare_entry(call,batch,c,v)
        elif kind=="close":
            rem=leg["filled"]-leg["exited"]
            require(leg["entry_state"] in ("filled","cancelled") and leg["attributable"]
                    and leg["position"]==signed(term["side"])*rem and 0<rem==c["size"]<=3
                    and c["side"]==opposite(term["side"]) and c["reduce_only"] is True and c["order_type"]=="market"
                    and not any(v["commands"].get(x["id"]) not in ("absent","terminal") for x in prior),
                    "Reduction ownership unverified")
            args=dict(product_id=pid,size=rem,side=c["side"],order_type="market_order",reduce_only=True,
                      client_order_id=c["id"])
        elif kind=="cancel_entry":
            target=order_id(batch["id"],"entry",s,0)
            require(c["target_id"]==target and leg["entry_state"]=="open" and v["commands"].get(target)=="active",
                    "Unverified cancel target")
            name="cancel_order";args=dict(product_id=pid,client_order_id=target)
        else:
            target=str(c["target_order_id"])
            require(kind=="cancel_bracket_"+target and leg["attributable"] and leg["position"]==0
                    and any(str(b["id"])==target and b["parent_client_id"]==order_id(batch["id"],"entry",s,0)
                            for b in leg["brackets"]),"Unverified bracket cancel target")
            name="cancel_order";args=dict(product_id=pid,id=int(target))
        # Reserve the mutation durably before sending. A lost reply can only be recovered from reads.
        with closing(self.db()) as db,db:
            db.execute("INSERT INTO attempts VALUES (?,?)",(c["id"],json.dumps(args,sort_keys=True)))
        if kind=="entry":
            require(self.clock()<c["dispatch_before"],"Entry deadline reached before transmission")
        response=await result(call,name,args)
        require(response.get("product_id")==pid,"Unverified command receipt; reconcile")
        if name=="place_order":
            require(response.get("client_order_id")==c["id"] and response["size"]==args["size"]
                    and response["side"]==args["side"],"Unverified order receipt; reconcile")
        elif "client_order_id" in args:
            require(response.get("client_order_id")==args["client_order_id"],"Cancel acknowledgment target mismatch")
        else:
            require(str(response.get("id"))==str(args["id"]),"Bracket cancel acknowledgment target mismatch")
        # A returned ACK does not substitute for a terminal order and owned fills on the next snapshot.
        return {"acknowledged":True,"terminal_verified":False}
