"""Offline pilot coordinator. There is no exchange client, network I/O or scheduler.

The injected broker supplies a single coherent, attributable account snapshot and
accepts idempotent commands. A partial REST response is never proof of absence.
The broker must reject stale dispatch, validate the account, and enforce
post-only/server-bracket and reduce-only semantics. Each entry is GTC. The
supervisor must wake at cancel_at and obtain the actual venue terminal time.
No native 60-second expiry is assumed. A late or unconfirmed cancel is a
timing deviation and is never counted as timely.
Only this coordinator may control its dedicated demo account. Call step frequently,
including after restart; there is no background timer in this module.

snapshot(batch) returns account, environment, asof (UTC seconds), complete,
foreign_activity, available USD, realized daily_loss USD (IST), markets, legs
and commands. Each terminal entry receipt should carry terminal_at, its venue
timestamp for cancellation, rejection or full fill, and last_exit for the latest
owned reducing fill. Bracket children carry their proven parent_client_id.
Markets contain product_id, bid, ask, mark, timestamp, tick,
contract_value, leverage and taker_fee. legs are keyed by symbol and identify
this batch's entry state, filled, exited (all owned reductions), first_fill,
signed account position, attributable and actual protective orders. commands
maps durable IDs to unknown/active/terminal/absent. Absent must exclude any
in-flight acceptance of that ID. dispatch(command) sends exactly that ID.
"""
from contextlib import contextmanager
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from time import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from crypto_skills.delta_execution import verified_protection

SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
VALUES = dict(BTCUSD=D(".001"), ETHUSD=D(".01"), SOLUSD=D(1), XRPUSD=D(1))
TTL, HOLD, FRESH = 60, 600, 15


def number(value):
    n = D(str(value))
    if not n.is_finite():
        raise ValueError("Non-finite numeric input")
    return n


def require(ok, why):
    if not ok:
        raise ValueError(why)


def signed(side):
    return 1 if side == "buy" else -1


def opposite(side):
    return "sell" if side == "buy" else "buy"


def order_id(batch, kind, symbol, n):
    key = json.dumps([batch, kind, symbol, n], separators=(",", ":"))
    return "pil" + sha256(key.encode()).hexdigest()[:26]


@contextmanager
def exclusive(path):
    """Serialize reconciliation and dispatch across local processes, including restarts."""
    lock = path.with_suffix(path.suffix + ".lock")
    with lock.open("a+b") as file:
        file.seek(0, 2)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            file.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(file.fileno(), fcntl.LOCK_UN)


class Pilot:
    seconds_from_slot_to_expiry = 120

    @staticmethod
    def eligible_price(side,limit,bid,ask,market,now):
        return limit < ask if side == "buy" else limit > bid

    def bind_study(self,state):
        """Dedicated study coordinators may attach a verified source registration."""

    def __init__(self, journal, broker, *, account, permission=None, clock=time):
        self.path = Path(journal)
        self.broker = broker
        self.account = account
        self.permission = permission  # explicit (candidate, immutable version), disabled by default
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with exclusive(self.path), self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, state TEXT NOT NULL)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        try:
            db.execute("PRAGMA synchronous=FULL")
            yield db
        finally:
            db.close()

    @staticmethod
    def save(db, state):
        db.execute("INSERT OR REPLACE INTO batches VALUES (?,?)",
                   (state["id"], json.dumps(state, sort_keys=True, allow_nan=False)))
        db.commit()

    def snapshot(self, batch, now):
        view = self.broker.snapshot(batch)
        received=float(number(self.clock()))
        require(received>=now, "Clock moved backwards during reconciliation")
        require(view["complete"] is True and view["environment"] == "india_testnet" and
                view["account"] == self.account == batch["account"] and
                0 <= number(received) - number(view["asof"]) <= FRESH and
                number(view["asof"])>=number(batch.get("last_asof",0)),
                "Account snapshot stale, incomplete or mismatched")
        require(set(view["legs"]) == set(SYMBOLS), "Incomplete ownership receipt")
        return view,received

    @classmethod
    def terms(cls, quote, market, now):
        side, limit = quote["side"], number(quote["limit"])
        require(side in ("buy", "sell") and quote.get("contracts") == 3 and
                type(quote["contracts"]) is int, "Require signed three-contract quote")
        tick, value = number(market["tick"]), number(market["contract_value"])
        bid, ask, mark = (number(market[k]) for k in ("bid", "ask", "mark"))
        lev = market["leverage"]
        require(type(lev) is int and lev in (1,2,5) and market["operational"] is True
                and market["linear_usd"] is True and market["product_id"] > 0
                and 0 <= number(now)-number(market["timestamp"]) <= FRESH, "Market or leverage unverified")
        require(tick > 0 and limit > 0 and limit%tick == 0 and value == VALUES[quote["symbol"]]
                and 0 < bid < ask and (ask-bid)/bid <= D(".003") and
                cls.eligible_price(side,limit,bid,ask,market,now), "Ineligible limit price or book")
        s = signed(side)
        def rounded(p, up):
            return (p/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
        stop = rounded(limit * (1-s*D(".01")), s<0)
        target = rounded(limit * (1+s*D(".02")), s>0)
        require(min(stop,target)>0 and min(stop,target)<mark<max(stop,target),
                "Current mark outside protective levels")
        raw_fee = number(market["taker_fee"])
        require(0 <= raw_fee < D(".01"), "Invalid commission rate")
        fee = max(D(".001"), raw_fee*D("1.18")+D(".0001"))
        turnover = (limit+max(stop,target))*value*3
        risk = abs(stop-limit)*value*3 + turnover*(fee+D(".0003")) + D(".50")
        require(risk <= 10, "Per-leg risk exceeds $10")
        return dict(symbol=quote["symbol"], product_id=market["product_id"], side=side,
                    size=3, limit=str(limit), stop=str(stop), target=str(target),
                    margin=str(limit*value*3/lev+turnover*fee), risk=str(risk), leverage=lev)

    def admission(self, state, view, now, pending):
        require(self.permission == (state["candidate"],state["version"]), "Candidate/version disabled")
        require(not view["foreign_activity"] and state["start"] <= now < state["expiry"],
                "Account occupied or quotes expired")
        loss, cash = number(view["daily_loss"]), number(view["available"])
        require(loss>=0 and cash>0, "Invalid balance or daily loss")
        terms = {s:self.terms(state["quotes"][s], view["markets"][s], now) for s in pending}
        require(sum(D(x["margin"]) for x in terms.values()) <= cash*D(".8"),
                "Aggregate pending entry margin exceeds cash reserve")
        risk = sum(D(x["risk"]) for x in state.get("terms",terms).values())
        require(loss+max(risk,sum(D(x["risk"]) for x in terms.values())) <= 30,
                "Aggregate planned and realized loss exceeds $30")
        return terms

    def start(self, batch_id, candidate, version, quotes, now, *, expires_at):
        """expires_at is the frozen portfolio-wide scheduled decision slot + 120 seconds."""
        require(type(now) is int and all(isinstance(x,str) and x.strip()
                for x in (batch_id,candidate,version,self.account)), "Invalid pilot identity or clock")
        require(set(quotes)==set(SYMBOLS) and all(k==v["symbol"] for k,v in quotes.items()),
                "Exactly four distinct registered symbols required")
        require(type(expires_at) is int and all(q.get("scheduled_slot",expires_at-self.seconds_from_slot_to_expiry)+self.seconds_from_slot_to_expiry==expires_at
                for q in quotes.values()), "Inconsistent shared scheduled expiration")
        with exclusive(self.path), self.connect() as db:
            for (encoded,) in db.execute("SELECT state FROM batches"):
                prior=json.loads(encoded)
                if prior["id"]==batch_id:
                    require((prior["account"],prior["candidate"],prior["version"],prior["quotes"],prior["registered_expiry"])==
                            (self.account,candidate,version,quotes,expires_at), "Conflicting reuse of batch ID")
                    return prior
                require(prior["phase"]=="complete","Previous pilot remains unresolved")
            require(all(0 <= now-number(q["asof"]) <= FRESH for q in quotes.values()),
                    "Experimental quote proposal expired")
            require(expires_at-TTL <= now < expires_at, "Outside scheduled passive quote window")
            require(now%3600 and now//3600==(expires_at+HOLD)//3600,
                    "Planned holding interval intersects a funding hour")
            state=dict(id=batch_id,account=self.account,candidate=candidate,version=version,
                       quotes=quotes,start=now,registered_expiry=expires_at,
                       expiry=min(expires_at,now+TTL),phase="entry",commands=[],seen={})
            self.bind_study(state)
            view,now=self.snapshot(state,now)
            require(all(x["entry_state"]=="absent" and x["filled"]==x["exited"]==x["position"]==0
                        and not x["brackets"] and x["attributable"] is True for x in view["legs"].values()),
                    "Pilot requires reconciled flat inventory")
            state["terms"]=self.admission(state,view,now,SYMBOLS)
            require(len({e["product_id"] for e in state["terms"].values()})==4,"Duplicate product ID")
            self.save(db,state)
            return state

    @staticmethod
    def observe(state, view, now):
        for s,leg in view["legs"].items():
            filled, exited, first=leg["filled"],leg["exited"],leg["first_fill"]
            old=state["seen"].get(s,{})
            require(type(filled) is int and type(exited) is int and 0 <= exited <= filled <= 3 and
                    filled>=old.get("filled",0) and exited>=old.get("exited",0),
                    "Owned cumulative fills conflict with journal")
            require((not filled and first is None) or (filled and type(first) in (int,float) and
                    state["start"]<=first<=view["asof"] and old.get("first_fill") in (None,first)),
                    "First-fill clock missing or inconsistent")
            status=leg["entry_state"]
            require(status in ("absent","unknown","open","filled","cancelled","rejected")
                    and (status!="filled" or filled==3) and (status not in ("absent","rejected") or filled==0),
                    "Inconsistent entry state")
            if status!="absent" and status!="unknown":
                require(any(c["kind"]=="entry" and c["symbol"]==s for c in state["commands"]),
                        "Observed entry lacks its durable intent")
            terminal=leg.get("terminal_at")
            if terminal is not None:
                require(status in ("filled","cancelled","rejected") and
                        type(terminal) in (int,float) and state["start"]<=terminal<=view["asof"]
                        and (not filled or terminal>=first), "Invalid terminal timestamp")
            last_exit = leg.get("last_exit")
            if last_exit is not None:
                require(exited>0 and type(last_exit) in (int,float) and first<=last_exit<=view["asof"]
                        and last_exit>=(old.get("last_exit") or first), "Invalid exit fill timestamp")
            late=old.get("late",False) or (status=="open" and view["asof"]>state["expiry"]) or (
                terminal is not None and terminal>state["expiry"])
            state["seen"][s]=dict(filled=filled,exited=exited,first_fill=first,
                                  terminal_at=terminal,last_exit=last_exit,late=late)
        clocks=[r["first_fill"] for r in state["seen"].values() if r["filled"]]
        state["deadline"]=min(clocks)+HOLD if clocks else None
        if clocks:
            deadline=state["deadline"]
            late=(state.get("hold_timing")=="late" or any(
                seen["last_exit"] is not None and seen["last_exit"]>deadline or
                seen["filled"]>seen["exited"] and view["asof"]>deadline
                for seen in state["seen"].values()))
            closed=[r for r in state["seen"].values() if r["filled"]]
            if late:
                state["hold_timing"]="late"
            elif all(r["filled"]==r["exited"] and r["last_exit"] is not None for r in closed):
                state["hold_timing"]="verified_within_hold"
            else:
                still_open=any(r["filled"]>r["exited"] for r in closed)
                state["hold_timing"]="pending" if still_open and now<deadline else "unconfirmed"
        sent=[c for c in state["commands"] if c["kind"]=="entry"]
        if not sent:
            state["quote_timing"]="no_entries_sent"
        elif any(state["seen"][c["symbol"]]["late"] for c in sent):
            state["quote_timing"]="late"
        elif all(state["seen"][c["symbol"]]["terminal_at"] is not None or
                 view["commands"].get(c["id"])=="absent" for c in sent):
            state["quote_timing"]="verified_within_ttl"
        else:
            state["quote_timing"]="unconfirmed" if now>=state["expiry"] else "pending"

    @staticmethod
    def command(state, view, symbol, kind, **kwargs):
        prior=[c for c in state["commands"] if c["kind"]==kind and c["symbol"]==symbol]
        if prior:
            last=prior[-1]
            status=view["commands"].get(last["id"],"unknown")
            if status not in ("absent","terminal"):
                return None
            if kind=="entry" or len(prior)>=3:
                return None
        return dict(id=order_id(state["id"],kind,symbol,len(prior)), batch=state["id"],
                    account=state["account"],environment="india_testnet",symbol=symbol,
                    kind=kind,product_id=state["terms"][symbol]["product_id"],**kwargs)

    @staticmethod
    def protected(state, symbol, term, leg):
        quantity=leg["filled"]-leg["exited"]
        if not quantity:
            return True
        trade=dict(product_id=term["product_id"],remaining_contracts=quantity,
                   position="long" if term["side"]=="buy" else "short",
                   stop_loss=term["stop"],target=term["target"])
        parent=order_id(state["id"],"entry",symbol,0)
        return (all(bracket.get("parent_client_id")==parent for bracket in leg["brackets"]) and
                verified_protection(trade,leg["brackets"]))

    def decide(self, state, view, now):
        self.observe(state,view,now)
        legs, terms = view["legs"],state["terms"]
        sent={c["symbol"] for c in state["commands"] if c["kind"]=="entry"}
        pending=[s for s in SYMBOLS if s not in sent]
        full=all(l["filled"]==3 for l in legs.values())
        if (view["foreign_activity"] or state["quote_timing"]=="late"
                or any(l["entry_state"]=="unknown" or l["entry_state"] in ("cancelled","rejected") and l["filled"]<3
                or not l["attributable"] or l["position"]!=signed(terms[s]["side"])*(l["filled"]-l["exited"])
                or not self.protected(state,s,terms[s],l) for s,l in legs.items())
                or not full and any(l["exited"] for l in legs.values())
                or any(legs[s]["entry_state"] in ("absent","unknown") for s in sent)
                or not full and now>=state["expiry"] or state["deadline"] is not None and now>=state["deadline"]):
            state["phase"]="rollback"
        if state["phase"]=="entry":
            if pending:
                if (any(legs[s]["entry_state"] not in ("open","filled") for s in sent) or
                        any(legs[s]["entry_state"]!="absent" for s in pending)):
                    state["phase"]="rollback"
                else:
                    try:
                        fresh=self.admission(state,view,now,pending)
                        require(all(fresh[s]==terms[s] for s in pending),"Approved terms changed")
                    except ValueError as error:
                        state["phase"]="rollback"
                        state["reason"]=str(error)
                    else:
                        s=pending[0]
                        t=terms[s]
                        return self.command(state,view,s,"entry",side=t["side"],size=3,order_type="limit",
                                            limit=t["limit"],post_only=True,reduce_only=False,
                                            time_in_force="gtc",dispatch_before=state["expiry"],
                                            cancel_at=state["expiry"],bracket_stop_loss_price=t["stop"],
                                            bracket_take_profit_price=t["target"],bracket_stop_trigger_method="mark_price")
            if full:
                state["phase"]="holding"
        if state["phase"]=="rollback":
            for s,l in legs.items():
                if l["entry_state"]=="open":
                    cmd=self.command(state,view,s,"cancel_entry",target_id=order_id(state["id"],"entry",s,0))
                    if cmd:return cmd
            for s,l in legs.items():
                rem=l["filled"]-l["exited"]
                if rem and l["attributable"] is True and l["position"]==signed(terms[s]["side"])*rem:
                    cmd=self.command(state,view,s,"close",side=opposite(terms[s]["side"]),size=rem,
                                     order_type="market",reduce_only=True)
                    if cmd:return cmd
        if state["phase"] in ("rollback","holding"):
            for s,l in legs.items():
                if (l["position"] != 0 or l["filled"] != l["exited"] or not l["attributable"] or
                        l["entry_state"] not in ("filled","cancelled","rejected")):
                    continue
                for bracket in l["brackets"]:
                    if (bracket.get("parent_client_id")==order_id(state["id"],"entry",s,0)
                            and bracket.get("product_id")==terms[s]["product_id"] and bracket.get("id")
                            and bracket.get("bracket_order") is True and bracket.get("reduce_only") is True):
                        command=self.command(state,view,s,"cancel_bracket_"+str(bracket["id"]),
                                             target_order_id=bracket["id"])
                        if command:return command
        # Completion requires authoritative terminal/absent command receipts, flat attributable
        # inventory and no residual entry or attached orders. A cancel acknowledgment is insufficient.
        if state["phase"] in ("rollback","holding") and all(
                l["entry_state"] in ("absent","cancelled","filled","rejected")
                and l["attributable"] is True and l["filled"]==l["exited"] and l["position"]==0
                and not l["brackets"] for l in legs.values()) and all(
                view["commands"].get(c["id"]) in ("terminal","absent") for c in state["commands"]):
            state["phase"]="complete"
        return None

    def step(self, batch_id, now):
        """Reconcile, persist at most one command and dispatch it while holding the local lock."""
        require(type(now) in (int,float) and number(now)>=0,"Invalid clock")
        with exclusive(self.path), self.connect() as db:
            row=db.execute("SELECT state FROM batches WHERE id=?", (batch_id,)).fetchone()
            require(row is not None,"Unknown pilot")
            state=json.loads(row[0])
            if state["phase"]=="complete":
                return state
            previous=state.get("last_step",state["start"])
            # Existing callers pass whole seconds; compare equal precision at entry,
            # then enforce the exact previous receipt against the fresh local clock.
            require(now>=(int(previous) if type(now) is int else previous),"Clock moved backwards")
            view,now=self.snapshot(state,now)
            require(now>=previous,"Clock moved backwards between receipts")
            command=self.decide(state,view,now)
            state["last_step"]=now
            state["last_asof"]=view["asof"]
            if command:
                state["commands"].append(command)
            self.save(db,state)
            if command:
                if command["kind"]=="entry":
                    actual_send=float(number(self.clock()))
                    market_time=view["markets"][command["symbol"]]["timestamp"]
                    if (actual_send<now or actual_send>=command["dispatch_before"] or
                            actual_send-min(view["asof"],market_time)>FRESH):
                        state["commands"].pop()
                        state["phase"]="rollback"
                        state["reason"]="Dispatch expired or preflight went stale before send"
                        self.save(db,state)
                        return state
                # A timeout/crash after this commit leaves a discoverable client ID. Never
                # infer rejection from a missing response; query authoritative order/fill history.
                self.broker.dispatch(command)
            return state
