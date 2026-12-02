"""Private R6 fixed-slot margin review. No order API or command-line write path.

Use account_guard() in place of the supervisor's existing exclusive block.
A trusted caller supplies a genuine scope-limited grant. The grant is private:
never publish account bindings, quotes, product IDs or the setting journal.
"""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from itertools import product
from math import isfinite
import asyncio
import sqlite3
import time

import ioc_live_study as live
from ioc_pilot import RULE, RULE_HASH, registration
from ioc_pilot_broker import batch_identity
from pilot_delta_broker import demo, pages, result, wallet_identity
from pilot_lifecycle import SYMBOLS, exclusive, number, require
import pilot_supervisor as common
from round6_enrollment import unpack

ACTIVE = ContextVar("r6_margin_lock", default=None)
RESERVE = "Cash or loss reserve insufficient"
SCOPE = "r6_ioc_margin_only"


@contextmanager
def account_guard():
    """Acquire the existing cross-process account mutex once for the whole caller."""
    require(ACTIVE.get() is None, "Account guard already held")
    with exclusive(common.ACCOUNT_MUTEX):
        lease = object()
        token = ACTIVE.set(lease)
        try:
            yield lease
        finally:
            ACTIVE.reset(token)


def available(broker):
    old = common.previous(common.JOURNAL)
    require((old is None or old["account"] == broker.account and old["phase"] == "complete")
            and common.previous(common.IOC_JOURNAL) is None
            and all(h.is_file() for h in live.HOLDS)
            and not (common.IOC_DIRECTORY/"ENTRY_HOLD").exists(), "Prior cohort or an entry hold exists")


class Captured:
    """Allows initial() to read exactly one retained snapshot with hypothetical levels."""
    def __init__(self, broker, seed, view, levels):
        self.account, self.batch_id = broker.account, broker.batch_id
        self.binding, self.digest = broker.binding, broker.digest
        self.seed = seed
        self.view = dict(view, markets={s:dict(view["markets"][s],leverage=levels[s]) for s in SYMBOLS})

    def snapshot(self, seed):
        require(seed == self.seed, "Replay identity changed")
        return self.view


def _preview(broker, clock):
    available(broker)
    b=broker.binding
    require(b==registration(broker.account,b["slot"]) and broker.batch_id==batch_identity(b,broker.digest),
            "Invalid registered candidate")
    require(broker.source is unpack, "Unverified signal loader")
    signal=broker.source(b,clock())
    require(signal["digest"]==broker.digest and signal["slot"]==b["slot"]
            and signal["sides"]==broker.signal_sides, "Signal identity changed")
    seed=dict(id=broker.batch_id,account=broker.account,candidate=RULE,version=RULE_HASH,start=int(clock()),
              binding=b,market_input_sha256=broker.digest,commands=[])
    view=broker.snapshot(seed)
    now=clock()
    require(set(view["markets"])==set(view["legs"])==set(SYMBOLS)
            and all(number(m["bid"])<number(m["ask"]) for m in view["markets"].values()),
            "Incomplete or crossed basket")
    deadline=min(b["slot"]+60,view["asof"]+3,*(m[k]+3 for m in view["markets"].values()
                                                for k in ("exchange_at","received_at","mark_at")))
    require(now<deadline,"Snapshot expired")
    old={s:view["markets"][s]["leverage"] for s in SYMBOLS}
    require(all(type(v) is int and v in (1,2,5) for v in old.values()),"Unapproved starting leverage")

    def run(levels):
        # initial() independently reconstructs the same seed. A frozen clock prevents
        # a slow combinatorial calculation from changing candidate inputs or seed.
        return live.initial(Captured(broker,seed,view,levels),signal,lambda:now)

    # seed.start in initial() is sampled AFTER the snapshot when reusing it. Use
    # that integer for the identity check; account activity was read from the earlier start.
    seed=dict(seed,start=int(now))
    try:
        run(old)
        require(clock()<deadline,"Snapshot expired")
        return {"status":"current_levels_pass","orders_submitted":0}, view
    except ValueError as exc:
        if str(exc)!=RESERVE:
            raise
    combinations=[]
    choices=[[v for v in (1,2,5) if v>=old[s]] for s in SYMBOLS]
    for values in product(*choices):
        changed={s:v for s,v in zip(SYMBOLS,values) if v!=old[s]}
        if changed:
            key=(len(changed),sum(v-old[s] for s,v in changed.items()),max(changed.values()),tuple(sorted(changed.items())))
            combinations.append((key,dict(zip(SYMBOLS,values)),changed))
    for _,levels,changed in sorted(combinations,key=lambda r:r[0]):
        try:
            quotes=run(levels)
        except ValueError as exc:
            if str(exc)==RESERVE:
                continue
            raise
        require(clock()<deadline,"Snapshot expired")
        return dict(status="margin_only_review",scope=SCOPE,account=b["account"],slot=b["slot"],
                    digest=broker.digest,old_levels=old,target_levels=changed,
                    sides={s:quotes[s]["side"] for s in SYMBOLS},deadline=deadline,orders_submitted=0),view
    return {"status":"no_eligible_margin_adjustment","orders_submitted":0}, view


def preview(broker, clock=time.time):
    """Return private review. No real product setting or order is dispatched."""
    return _preview(broker,clock)[0]


def same(grant, review):
    return all(grant.get(k)==review.get(k) for k in ("scope","account","slot","digest","sides"))


def adjust_locked(broker, journal, grant, lease, clock=time.time):
    """Requires a private per-slot approval and account_guard's current lease.

    After any verified changes the caller must obtain a genuinely fresh, full
    initial() plan before any enrollment. This method never returns order terms.
    """
    checked=[]
    sends=0
    def reply(status):
        return dict(status=status,verified_symbols=checked,setting_requests=sends,orders_submitted=0)
    require(lease is not None and ACTIVE.get() is lease,"Shared account lock not held")
    require(isinstance(grant,dict) and grant.get("approved") is True and grant.get("scope")==SCOPE
            and broker.permission==(RULE,RULE_HASH) and broker.write is True,"No fixed-slot authorization")
    review,view=_preview(broker,clock)
    require(review["status"]=="margin_only_review" and same(grant,review)
            and all(grant[k]==review[k] for k in ("old_levels","target_levels")),"Different margin review")
    require(type(grant["slot"]) is int and all(type(v) is int for levels in
            (grant["old_levels"],grant["target_levels"]) for v in levels.values()),"Malformed grant")
    require(all(type(grant[k]) in (int,float) and isfinite(grant[k])
                for k in ("issued_at","expires_at","deadline"))
            and grant["issued_at"]<grant["expires_at"]<=grant["deadline"]<=grant["slot"]+60,
            "Grant exceeds original deadline")
    ttl=min(review["deadline"],grant["expires_at"],grant["deadline"])
    require(grant["slot"]<=grant["issued_at"]<=clock()<ttl<=grant["slot"]+60,"Expired permission")
    require(journal.parent.is_dir() and journal.resolve()==(common.IOC_DIRECTORY/"margin-settings.sqlite").resolve()
            and not journal.is_symlink(),"Fixed private margin journal required")
    key=broker.batch_id
    with closing(sqlite3.connect(journal,timeout=3)) as db:
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS attempts (batch TEXT PRIMARY KEY, digest TEXT, state TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS settings (batch TEXT,symbol TEXT,product INTEGER,"
                       "starting INTEGER,target INTEGER,state TEXT,PRIMARY KEY(batch,symbol))")
            newly_claimed=db.execute("INSERT OR IGNORE INTO attempts VALUES(?,?,?)",(key,broker.digest,"claimed")).rowcount
        if not newly_claimed:
            return reply("prior_attempt_reconcile_only")
        for s,level in review["target_levels"].items():
            if checked:
                try:
                    after,view=_preview(broker,clock)
                except Exception:
                    return reply("partial_adjustment_reconcile_only")
                expected={k:v for k,v in review["target_levels"].items() if k not in checked}
                current=dict(review["old_levels"],**{k:review["target_levels"][k] for k in checked})
                if (after["status"]!="margin_only_review" or not same(grant,after)
                        or after["old_levels"]!=current or after["target_levels"]!=expected):
                    return reply("partial_adjustment_reconcile_only")
                ttl=min(ttl,after["deadline"])
            pid=view["markets"][s]["product_id"]
            available(broker)
            require(clock()<ttl,"Expired permission")
            with db:
                db.execute("UPDATE attempts SET state=? WHERE batch=?",("checking_"+s,key))
            async def send(call):
                nonlocal sends
                await demo(call,writing=True)
                before,wallets,positions,orders=await asyncio.gather(
                    result(call,"get_product_leverage",{"product_id":pid}),
                    result(call,"get_wallet_balances",{}),call("get_margined_positions",{}),
                    pages(call,"get_open_orders",{"states":["open","pending"]},"id"))
                require(before["product_id"]==pid and wallet_identity([before])==broker.account and
                        number(before["leverage"])==review["old_levels"][s],"Private account or leverage changed")
                usd,=(w for w in wallets if w["asset_symbol"]=="USD")
                require(wallet_identity(wallets)==broker.account and number(usd["available_balance"])==number(view["available"])
                        and positions.get("success",True) is True and isinstance(positions["result"],list)
                        and not (positions.get("meta") or {}).get("after")
                        and all(number(r["size"])==0 for r in positions["result"]) and not orders,
                        "Inventory or available collateral changed")
                require(clock()<ttl and broker.permission==(RULE,RULE_HASH) and broker.write is True,
                        "Expired or revoked permission")
                available(broker)
                fixed=broker.source(broker.binding,clock())
                require(fixed["digest"]==grant["digest"] and fixed["sides"]==broker.signal_sides,
                        "Original public decision changed")
                # SQLite handle belongs to supervisor thread. Persist intent before
                # dispatching this transport callback (which may run on another loop).
                require(clock()<ttl,"Expired permission")
                sends+=1
                try:
                    await call("set_product_leverage",{"product_id":pid,"leverage":str(level)})
                except Exception:
                    pass
                actual=await result(call,"get_product_leverage",{"product_id":pid})
                return (actual["product_id"]==pid and wallet_identity([actual])==broker.account and
                        number(actual["leverage"])==level)
            with db:
                db.execute("UPDATE attempts SET state=? WHERE batch=?",("dispatch_intent_"+s,key))
                db.execute("INSERT INTO settings VALUES (?,?,?,?,?,?)",
                           (key,s,pid,review["old_levels"][s],level,"dispatch_intent"))
            try:
                if not broker.run(send):
                    return reply("setting_outcome_unverified_reconcile_only")
            except Exception:
                return reply("setting_or_evidence_unverified_reconcile_only")
            checked.append(s)
            with db:
                db.execute("UPDATE attempts SET state=? WHERE batch=?",("verified_"+s,key))
                db.execute("UPDATE settings SET state='verified' WHERE batch=? AND symbol=?",(key,s))
    return reply("settings_verified_new_full_plan_required")
