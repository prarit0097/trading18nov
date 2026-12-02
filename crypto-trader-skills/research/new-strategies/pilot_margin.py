"""Supervisor-only adjustment for exactly one fresh round-3 margin-only veto.

Default CLI is read-only. --apply requires an explicitly authorized private
permission JSON and a private SQLite journal. Required permission keys are
scope ("pilot_margin_only"), environment ("india_testnet"), family
("peer_dip_bid"), slot, decision_and_placement_digest, proposed_levels_only,
account_binding (the pilot broker's private wallet binding), issued_at and
expires_at (epoch seconds), and approved (true). Permission is supplied by
the trusted supervisor after actual owner authorization. A file containing
these fields by itself cannot establish who authorized a change.

Only increases explicitly granted for this slot can be sent. A partial or
unverified adjustment blocks another attempt; settings need reconciliation.
Exchange processing can finish after expiry. This helper never places orders.
"""
import argparse
import asyncio
from contextlib import closing
import json
from math import isfinite
from pathlib import Path
import sqlite3
import time

import account_preflight as account
import passive_preflight as passive
from pilot_delta_broker import wallet_identity


def require(value, reason):
    if not value:
        raise account.GateError(reason)


def validate_grant(grant, receipt, now):
    require(isinstance(grant,dict) and grant.get("approved") is True, "missing_exact_permission")
    require(grant["environment"]=="india_testnet" and grant["scope"]=="pilot_margin_only"
            and grant["family"]==receipt["family"]==passive.RULE, "wrong_scope")
    require(type(grant["slot"]) is int and grant["slot"]==receipt["slot"]
            and grant["decision_and_placement_digest"]==receipt["decision_and_placement_digest"], "wrong_candidate")
    targets=grant["proposed_levels_only"]
    require(isinstance(targets,dict) and targets and set(targets)<=set(account.SYMBOLS)
            and all(type(x) is int and x in (2,5) for x in targets.values())
            and targets==receipt["proposed_levels_only"], "wrong_leverage_targets")
    require(isinstance(grant["account_binding"],str) and grant["account_binding"].startswith("delta-demo-"),
            "missing_private_account_binding")
    start, end = grant["issued_at"], grant["expires_at"]
    require(isfinite(start) and isfinite(end) and grant["slot"]<=start<=now<end<=grant["slot"]+120,
            "permission_outside_quote")
    return min(end, receipt["review_expires_at"], receipt["expiry_utc_epoch"])


def claim(db, key, levels):
    """Claim a candidate once, durably, before a possible setting request."""
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS margin_attempts("
                   "candidate TEXT PRIMARY KEY,targets TEXT NOT NULL,state TEXT NOT NULL)")
        return db.execute("INSERT OR IGNORE INTO margin_attempts VALUES(?,?,?)",
                          (key,json.dumps(levels,sort_keys=True),"claimed")).rowcount==1


async def _request(call, ledger, journal, permission, apply, clock, check):
    result=dict(state="do_not_submit",orders_submitted=0,verified_changes=[],setter_requests=0)
    binding, products, observed = None, {}, {}

    async def watching_read(name,args):
        nonlocal binding
        require(name in account.ALLOWED or name=="get_ticker","preflight_requested_non_read")
        response=await call(name,args)
        require(isinstance(response,dict) and response.get("success") is not False,
                "account_read_unavailable")
        if name=="get_wallet_balances":
            binding=wallet_identity(response["result"])
        elif name=="get_product":
            product=response["result"]
            products[product["symbol"]]=product["id"]
        elif name=="get_product_leverage":
            row=response["result"]
            observed[row["product_id"]]=(account.number(row["leverage"]),str(row["user_id"]))
        return response

    try:
        receipt=await check(watching_read,ledger,clock=clock)
        result.update(preflight_status=receipt["status"],proof_digest=receipt["proof_digest"])
        if (receipt.get("margin_review")!="current_margin_veto_adjustment_would_fit" or
                receipt["status"]!="do_not_submit" or receipt.get("candidate_risk_passed") is not True):
            result.update(reason="fresh_margin_only_proof_unavailable",preflight_reasons=receipt.get("reasons",[]))
            return result
        checks=receipt["checks"]
        expected={"registered_four_anchored_bids","public_anchored_limits_reproduced","india_testnet",
                  "legacy_entry_holds_present","usd_available_positive","no_positions","no_open_pending_orders",
                  "product_units_and_ticks","ist_day_costs_verified_below_limit","authenticated_leverage_within_cap",
                  "account_reads_recent","current_four_post_only_bids_and_mark_brackets"}
        require(expected<=checks.keys() and checks.get("authenticated_budget_pass") is False and all(
                v is True for k,v in checks.items() if k!="authenticated_budget_pass"),"other_gate_failed")
        result.update(slot=receipt["slot"], decision_and_placement_digest=receipt["decision_and_placement_digest"],
                      proposed_levels_only=receipt["proposed_levels_only"],
                      review_expires_at=receipt["review_expires_at"])
        if not apply:
            result["reason"]="read_only_margin_review"
            return result
        deadline=validate_grant(permission,receipt,clock())
        require(binding==permission["account_binding"],"private_account_mismatch")
        require(clock()<deadline,"quote_or_permission_expired")
        target=receipt["proposed_levels_only"]
        for s,lv in target.items():
            require(products[s] in observed and 1<=observed[products[s]][0]<lv<=5,
                    "leverage_changed_since_margin_review")
        require(journal is not None,"private_journal_required")
        journal.parent.mkdir(parents=True,exist_ok=True)
        key=account.digest([binding,passive.RULE,receipt["slot"],receipt["decision_and_placement_digest"]])
        with closing(sqlite3.connect(journal,timeout=5)) as db:
            require(claim(db,key,target),"candidate_setting_attempt_already_claimed")
            for s in account.SYMBOLS:
                if s not in target:
                    continue
                pid=products[s]
                status, lev, pos, pending = await asyncio.gather(
                    watching_read("get_connection_status",{}),
                    call("get_product_leverage",{"product_id":pid}),
                    watching_read("get_margined_positions",{}),
                    account.pages(watching_read,"get_open_orders",{"states":["open","pending"],"page_size":100}))
                current=lev["result"]
                require(status["environment"]=="india_testnet" and status["credentials_configured"] is True,
                        "environment_changed")
                require(isinstance(pos["result"],list) and not (pos.get("meta") or {}).get("after")
                        and all(account.number(r["size"])==0 for r in pos["result"]) and not pending,
                        "inventory_changed")
                require(current["product_id"]==pid and (account.number(current["leverage"]),str(current["user_id"]))
                        ==observed[pid],"leverage_or_account_changed")
                require(all(h.is_file() for h in account.HOLDS),"campaign_hold_changed")
                require(clock()<deadline,"quote_or_permission_expired")
                args={"product_id":pid,"leverage":str(target[s])}
                with db:
                    db.execute("UPDATE margin_attempts SET state=? WHERE candidate=?",("requesting_"+s,key))
                require(clock()<deadline,"quote_or_permission_expired")
                result["setter_requests"]+=1
                # Exactly one setter per authorized product. A lost response
                # allows a read-back, never an automatic second setting write.
                try:
                    await call("set_product_leverage",args)
                except Exception:
                    pass
                actual=(await call("get_product_leverage",{"product_id":pid}))["result"]
                require(actual["product_id"]==pid and str(actual["user_id"])==observed[pid][1] and
                        account.number(actual["leverage"])==target[s],"setting_outcome_unverified")
                result["verified_changes"].append(s)
                with db:
                    db.execute("UPDATE margin_attempts SET state=? WHERE candidate=?",("verified_"+s,key))
            with db:
                db.execute("UPDATE margin_attempts SET state='verified' WHERE candidate=?",(key,))
        result["reason"]="settings_verified_new_preflight_required"
    except account.GateError as err:
        result["reason"]=str(err)
    except Exception:
        result["reason"]="setting_or_account_evidence_unverified"
    return result


async def request(call, ledger, journal=None, permission=None, *, apply=False, clock=time.time):
    """No write without both switch and exact externally authorized grant."""
    return await _request(call,ledger,journal,permission,apply,clock,passive.passive_preflight)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger",type=Path,required=True)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--permission",type=Path)
    parser.add_argument("--journal",type=Path)
    args=parser.parse_args()
    if args.apply and (not args.permission or not args.journal):
        parser.error("Apply requires exact private permission and a local journal.")
    grant=json.loads(args.permission.read_bytes()) if args.permission else None
    res=asyncio.run(account.authenticated(lambda call:request(call,args.ledger,args.journal,grant,apply=args.apply)))
    print(json.dumps(res,sort_keys=True,allow_nan=False))
