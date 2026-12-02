"""One registered peer-dip testnet batch. Default read-only. Private journal lives off-repo."""
import argparse
import asyncio
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import time

from account_preflight import HOLDS, authenticated
from passive_preflight import PINNED, RULE, newest, original, passive_preflight
from pilot_delta_broker import DeltaPilotBroker, PinnedMCP, demo, result, wallet_identity
from pilot_lifecycle import Pilot, SYMBOLS, exclusive, require

VERSION = PINNED["passive_quotes"]
PRIVATE = Path("F:/Trade-research-scratch/triad-forward")
LEDGER = PRIVATE / "round3/passive-forward-v2.sqlite"
DIRECTORY = PRIVATE / "execution-study-v1"
ACCOUNT_MUTEX = PRIVATE / "execution-account"
IOC_DIRECTORY = PRIVATE / "round6-execution-study-v1"
IOC_JOURNAL = IOC_DIRECTORY / "lifecycle.sqlite"
JOURNAL = DIRECTORY / "lifecycle.sqlite"
RECEIPTS = DIRECTORY / "receipts.sqlite"


class Connected:
    """Route the synchronous coordinator's reads and writes through one connected MCP session."""
    def __init__(self, call, loop):
        self.call, self.loop = call, loop
        self.use_new_session = False

    async def run(self, action):
        if self.use_new_session:
            return await PinnedMCP().run(action)
        future = asyncio.run_coroutine_threadsafe(action(self.call), self.loop)
        try:
            return await asyncio.wrap_future(future)
        except (Exception, asyncio.CancelledError):
            # Never replay the operation with the lost reply. Only a subsequent
            # coordinator operation, beginning with reconciliation, can reconnect.
            self.use_new_session = True
            raise

    def request(self, action, timeout=22):
        async def bounded():
            return await asyncio.wait_for(self.run(action), timeout)
        return asyncio.run(bounded())


def registered_quotes(review, slot, digest, now):
    require(review["status"] == "ready_for_review" and review["family"] == RULE
            and review["slot"] == slot and review["decision_and_placement_digest"] == digest
            and review["expiry_utc_epoch"] == slot+120, "Original placement unverified")
    verified_at = datetime.fromisoformat(review["checked_at_utc"]).timestamp()
    require(slot+60 <= verified_at <= now < min(review["review_expires_at"], slot+120),
            "Private review expired before arming")
    require(set(review["legs"]) == set(SYMBOLS) and all(
        q["post_only"] is True and q["side"] == "buy" and q["contracts"] == 3
        for q in review["legs"].values()), "Four registered passive bids required")
    return {s:dict(q, symbol=s, scheduled_slot=slot, asof=int(verified_at)) for s,q in review["legs"].items()}


def previous(journal):
    if not journal.is_file():
        return None
    with closing(sqlite3.connect(journal.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='batches'").fetchone():
            return None
        rows = db.execute("SELECT state FROM batches LIMIT 2").fetchall()
    require(len(rows)<=1, "Private pilot directory has more than one historical batch")
    return json.loads(rows[0][0]) if rows else None


def journal_review(report):
    """Record a private time-stamped preflight, including declined trials."""
    payload={k:report[k] for k in ("slot","family","status","reasons","checks","checked_at_utc",
                                   "decision_and_placement_digest","proposal_digest","proof_digest",
                                   "review_expires_at","expiry_utc_epoch") if k in report}
    with closing(sqlite3.connect(DIRECTORY/"reviews.sqlite")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS reviews (id INTEGER PRIMARY KEY, observed REAL, payload TEXT NOT NULL)")
        db.execute("INSERT INTO reviews(observed,payload) VALUES(?,?)",
                   (time.time(),json.dumps(payload,sort_keys=True,allow_nan=False)))


def notify(**fields):
    print(json.dumps(fields,sort_keys=True,allow_nan=False),flush=True)


def supervise(pilot, state, *, allow_entries, clock=time.time, sleep=time.sleep):
    last = None
    failures = 0
    while state["phase"] != "complete":
        if not allow_entries or (DIRECTORY/"ENTRY_HOLD").exists() or not all(p.is_file() for p in HOLDS):
            pilot.permission = None
        try:
            state = pilot.step(state["id"],int(clock()))
            failures = 0
        except (Exception, KeyboardInterrupt) as error:
            # Disallow more entries on uncertain replies. The next read must reconcile owned activity.
            pilot.permission = None
            failures += 1
            if failures in (1,4) or failures%15==0:
                notify(status="reconciling_private_journal",error_type=type(error).__name__,attempt=failures)
            sleep(min(5, failures))
            continue
        progress = (state["phase"],len(state["commands"]),sum(x["filled"] for x in state["seen"].values()))
        if progress != last:
            notify(phase=progress[0],journaled_commands=progress[1],filled_contracts=progress[2])
            last = progress
        if state["phase"] != "complete":
            sleep(1.05)
    return state


async def identity(call):
    await demo(call)
    return wallet_identity(await result(call,"get_wallet_balances",{}))


def run(transport, mode, slot, allow_adjustment=False):
    owner = transport.request(identity)
    if mode == "preview":
        report = transport.request(lambda call:passive_preflight(call, LEDGER))
        notify(status=report["status"],slot=report.get("slot"),reasons=report["reasons"])
        return
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    with exclusive(ACCOUNT_MUTEX), exclusive(DIRECTORY/"supervisor"):
        prior = previous(JOURNAL)
        if prior:
            require(prior["account"]==owner and prior["candidate"]==RULE and prior["version"]==VERSION,
                    "Archived trial belongs to another account or registration")
            if prior["phase"]=="complete":
                notify(status="first_registered_trial_already_terminal")
                return
            batch = prior["id"]
        else:
            if mode == "recover":
                notify(status="no_private_trial_to_recover")
                return
            other=previous(IOC_JOURNAL)
            require(other is None or other["phase"]=="complete","Other registered study needs recovery")
            require(not (DIRECTORY/"ENTRY_HOLD").exists() and all(p.is_file() for p in HOLDS),
                    "Pilot held or older campaign holds missing")
            d,p,digest = newest(LEDGER)
            require(d["slot"] == slot, "Requested slot is not the newest confirmed placement")
            original(d,p,time.time())
            report = transport.request(lambda call:passive_preflight(call,LEDGER))
            journal_review(report)
            if allow_adjustment and report.get("margin_review")=="current_margin_veto_adjustment_would_fit":
                from pilot_margin import request
                now=time.time()
                require(allow_adjustment and report["slot"]==slot
                        and report["decision_and_placement_digest"]==digest and now<report["review_expires_at"],
                        "Fresh margin-change permission required")
                grant=dict(approved=True,scope="pilot_margin_only",environment="india_testnet",family=RULE,
                           slot=slot,decision_and_placement_digest=digest,account_binding=owner,
                           proposed_levels_only=report["proposed_levels_only"],issued_at=now,expires_at=slot+120)
                change=transport.request(lambda call:request(call,LEDGER,DIRECTORY/"margin.sqlite",grant,apply=True))
                notify(status=change["reason"],verified_leverage_changes=change["verified_changes"])
                if change["reason"]!="settings_verified_new_preflight_required":
                    return
                report=transport.request(lambda call:passive_preflight(call,LEDGER))
                journal_review(report)
            if report["status"] != "ready_for_review":
                notify(status=report["status"],slot=slot,reasons=report["reasons"],
                       proposed_levels=report.get("proposed_levels_only",{}))
                return
            quotes = registered_quotes(report, slot, digest, time.time())
            batch = "peer-dip-v1-"+str(slot)+"-"+digest[:16]
        permission = (RULE,VERSION) if prior is None else None
        broker = DeltaPilotBroker(RECEIPTS,account=owner,write=True,permission=permission,
                                  batch_id=batch,transport=transport)
        pilot = Pilot(JOURNAL,broker,account=owner,permission=permission)
        state = prior or pilot.start(batch,RULE,VERSION,quotes,int(time.time()),expires_at=slot+120)
        supervise(pilot,state,allow_entries=prior is None)


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--arm-slot",type=int,help="One exact current UTC epoch; submit only if all checks pass")
    modes.add_argument("--recover",action="store_true",help="Manage existing owned exposure with new entries disabled")
    parser.add_argument("--allow-margin-adjustment",action="store_true",help="Apply the smallest approved 1/2/5x change on a fresh margin-only veto")
    args=parser.parse_args()
    mode = "recover" if args.recover else "arm" if args.arm_slot is not None else "preview"
    async def session(call):
        linked = Connected(call,asyncio.get_running_loop())
        return await asyncio.to_thread(run,linked,mode,args.arm_slot,args.allow_margin_adjustment)
    await authenticated(session)
    if mode!="preview" and JOURNAL.exists():
        from pilot_settlement import run as reconcile
        # Settlement postings may lag terminal orders. Preserve missing values
        # until the independent order/fill/wallet proof is complete.
        for attempt in range(3):
            try:
                outcome=await reconcile()
            except Exception as err:
                outcome=dict(status="reconciliation_pending",reason=type(err).__name__,net_usd=None)
            notify(settlement=outcome)
            saved=DIRECTORY/"settlement.json"
            with exclusive(DIRECTORY/"settlement-writer"):
                temporary=saved.with_suffix(".tmp")
                temporary.write_text(json.dumps(outcome,sort_keys=True,allow_nan=False),encoding="utf8")
                temporary.replace(saved)
            if outcome["status"]!="reconciliation_pending" or attempt==2:
                break
            await asyncio.sleep(10)


if __name__=="__main__":
    asyncio.run(main())
