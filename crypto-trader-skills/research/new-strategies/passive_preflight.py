"""Read-only review of the latest registered round-3 peer_dip_bid placement.

The other passive families and arbitrary caller-provided prices are outside
this interface. Read the newest observation and its own placement atomically.
Replay its bars against independently fetched Delta public history. The
original limit remains fixed until expiry at slot+120. No order-write API.
"""
import argparse
import asyncio
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sqlite3
import time

import account_preflight as account
import passive_forward as forward
from basket_replay import levels, reserve

RULE = "peer_dip_bid"
SYMS = account.SYMBOLS
PINNED = {"passive_quotes":"e52eb1e06213429f1b276b5c9c6c767c0499bdbef4029e24004f6d0dba2b3fdb",
          "passive_replay":"4f5ee25676a14e67463ba8412d56ff32229cd9f76f8a3faca716692cf472dcb7"}


def require(value, tag):
    if not value:
        raise account.GateError(tag)


def newest(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        identity = json.loads(db.execute("SELECT identity FROM metadata WHERE id=1").fetchone()[0])
        require(identity == dict(venue=forward.BASE,version="round3-passive-forward-v2",hashes=PINNED,
                                 book_freshness="round3_v2_bounded_update_age"), "unverified_collector_identity")
        for m in (forward.passive_quotes, forward.replay):
            require(sha256(Path(m.__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PINNED[m.__name__],
                    "rules_or_replay_changed")
        row = db.execute("SELECT d.slot,d.payload,p.payload FROM observations d "
                         "LEFT JOIN placements p ON p.slot=d.slot ORDER BY d.slot DESC LIMIT 1").fetchone()
        require(row is not None, "no_decision")
        require(row[2] is not None, "awaiting_registered_placement")
        d, p = json.loads(row[1]), json.loads(row[2])
        require(d["slot"] == row[0], "decision_slot_mismatch")
        # These two content IDs are linked to the same primary-key slot, even
        # though the original placement payload does not carry a timestamp key.
        return d,p,account.digest(["R3-v2",RULE,row[0],account.digest(d),account.digest(p),PINNED])


def original(d, p, now):
    slot, place = d["slot"], d["slot"]+60
    require(slot % 300 == 0 and place <= now < slot+120, "outside_original_one_minute_quote_life")
    require(d["fresh"] and slot <= d["seen_at"] < place and p["status"] == "observed"
            and place <= p["seen_at"] <= min(now,place+forward.MAX_QUOTE_AGE), "phase_clocks_unverified")
    require(slot % 3600 and slot//3600 == (slot+660)//3600 and d["funding_clear"], "funding_boundary")
    require(RULE in d["four_price_and_book_candidates"] and RULE in p["four_resting_quotes"]
            and set(p["eligible"][RULE]) == set(SYMS), "no_registered_four_coin_opportunity")
    prices = {}
    for s in SYMS:
        r=d["proposals"][RULE][s]
        require(r["side"] == 1 and r["price_and_risk_eligible"] and r["passive_on_decision_book"]
                and r["decision_book_fresh"] and forward.terms_match(s,d["product_terms"][s]),
                "original_terms_or_limit_invalid")
        for obs, boundary in ((d,slot),(p,place)):
            book = obs["books"][s]
            require(forward.freshness(book,boundary,obs["seen_at"])["fresh"] and
                    forward.resting(1,r["limit"],book), "original_book_or_clock_invalid")
        prices[s] = account.number(r["limit"])
    return prices


async def public_histories(slot, fetch):
    start = slot - 24*300
    raw = await asyncio.gather(*(asyncio.to_thread(forward.tape,s,start,slot,fetch) for s in SYMS))
    windows = {}
    for s, minute in zip(SYMS,raw):
        require(set(minute)==set(range(start,slot,60)), "public_minute_coverage_incomplete")
        bars = forward.replay.five_minute(minute)
        windows[s] = [bars[t] for t in range(start,slot,300)]
    return windows


def minimum_leverage_changes(orders, prices, products, cash, loss):
    """Only a changed leverage vector can distinguish a pure margin veto.

    Quantity, current cash, realized loss, quote, fees and stop stay fixed.
    Minimize changed instruments, then the sum of leverage increases. On a
    tie choose the lowest peak leverage, then lexicographic levels in SYMS order.
    Return proposed levels only. Missing/insufficient cash or excess planned
    risk cannot be fixed by silently resizing, topping up, or reducing risk.
    """
    original = tuple(order["leverage"] for order in orders)
    if (tuple(order["symbol"] for order in orders) != SYMS
            or any(x < 1 or x > 5 for x in original)):
        return None
    choices = [(old, *(k for k in (1, 2, 5) if k > old)) for old in original]
    def key(levels):
        return (sum(x != y for x,y in zip(levels,original)),
                sum(x-y for x,y in zip(levels,original)), max(levels), levels)
    for levels in sorted(product(*choices), key=key):
        candidate = [dict(order, leverage=x) for order,x in zip(orders,levels)]
        if reserve(candidate, prices, dict.fromkeys(SYMS,1), products, cash, loss) is not None:
            return {s:int(x) for s,x,y in zip(SYMS,levels,original) if x!=y}
    return None


async def passive_preflight(call, path, *, clock=time.time, fetch=forward.public_result, holds=account.HOLDS):
    started=clock()
    result=dict(status="do_not_submit", family=RULE, order_type="post_only_limit",
                quantities="3 contracts per leg, four legs", orders_submitted=0, checks={}, reasons=[])
    checks = result["checks"]
    try:
        d,p,receipt = newest(path)
        slot = d["slot"]
        result.update(decision_and_placement_digest=receipt, slot=slot, expiry_utc_epoch=slot+120)
        prices = original(d,p,clock())
        checks["registered_four_anchored_bids"] = True
        histories = await public_histories(slot, fetch)
        for sym,peer in forward.replay.PAIRS.items():
            require(histories[sym]==d["five_minute_bars"][sym], "public_history_differs")
            proposal = forward.passive_quotes.quotes(histories[sym],histories[peer])[RULE]
            require(proposal is not None and proposal[0]==1, "four_bid_rule_not_reproduced")
            limit = forward.replay.rounded(proposal[1],forward.replay.TICKS[sym],False)
            require(account.number(limit)==prices[sym] and limit<histories[sym][-1]["close"],
                    "fixed_limit_not_reproduced")
        checks["public_anchored_limits_reproduced"] = True
        checked,cash,loss,products,leverage,_ = await account._read_facts(call,checks,clock,holds,read_books=False)
        require(all(checks.values()),"authenticated_account_veto")
        # R3 uses its original simultaneous HTTP Date/round-trip/update-age gate.
        fresh_books, tickers = await asyncio.gather(
            asyncio.gather(*(asyncio.to_thread(forward.snapshot_book,s,fetch,clock) for s in SYMS)),
            asyncio.gather(*(call("get_ticker",{"symbol":s}) for s in SYMS)))
        now=clock()
        original(d,p,now)
        require(0 <= now-started<=15 and 0<=now-checked<=3, "account_or_quote_check_expired")
        ceiling=slot+120
        legs={}
        for s,book,response in zip(SYMS,fresh_books,tickers):
            require(forward.freshness(book,slot+60,now)["fresh"], "current_dual_clock_book_unavailable")
            price=prices[s]
            q=response["result"]
            require(response.get("success") is not False and q["symbol"]==s and q["product_id"]==products[s]["id"]
                    and 0<=now-int(q["timestamp"])/1e6<=3, "mark_snapshot_stale_or_mismatched")
            tick=account.number(products[s]["tick_size"])
            require(tick==account.number(d["product_terms"][s]["tick_size"]) and
                    account.number(products[s]["contract_value"])==account.number(d["product_terms"][s]["contract_value"])
                    and price%tick==0 and price>0, "live_contract_terms_changed")
            bid,ask=account.number(book["bid"]),account.number(book["ask"])
            require(0 < bid < ask and price < ask and (ask-bid)/bid<=account.D(".003")
                    and min(book["bid_contracts"],book["ask_contracts"])>=3, "original_bid_crossed_or_depth_veto")
            stop,target=levels(price,tick,1)
            require(stop < account.number(q["mark_price"]) < target, "mark_outside_registered_bracket")
            ceiling=min(ceiling,book["exchange_at"]+forward.MAX_QUOTE_AGE,int(q["timestamp"])/1e6+3)
            legs[s]=dict(side="buy",contracts=3,post_only=True,limit=str(price),stop=str(stop),target=str(target))
        checks["current_four_post_only_bids_and_mark_brackets"] = True
        orders=[dict(symbol=s,quantity=str(forward.replay.UNITS[s]),leverage=leverage[s]) for s in SYMS]
        checks["authenticated_budget_pass"] = reserve(orders,prices,dict.fromkeys(SYMS,1),products,cash,loss) is not None
        alternative = None
        if not checks["authenticated_budget_pass"]:
            alternative = minimum_leverage_changes(orders,prices,products,cash,loss)
            require(alternative, "live_combined_margin_or_risk_veto")
        decision_time=clock()
        require(decision_time<ceiling,"review_quote_expired")
        result.update(review_expires_at=ceiling,
                      quote_lifetime_remaining_seconds=round(slot+120-decision_time,3),
                      review_lifetime_remaining_seconds=round(ceiling-decision_time,3))
        if alternative:
            result.update(margin_review="current_margin_veto_adjustment_would_fit",
                          proposed_levels_only=alternative, candidate_risk_passed=True,
                          required_verification="Re-read actual leverage, current account limits and fresh original quote.")
            result["reasons"].append("configured_margin_veto_settings_unchanged")
        else:
            result.update(status="ready_for_review",legs=legs)
    except account.GateError as err:
        result["reasons"].append(str(err))
    except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError, sqlite3.Error):
        result["reasons"].append("input_or_account_evidence_unverified")
    result["reasons"].extend(k for k,v in checks.items() if not v)
    result["checked_at_utc"]=datetime.fromtimestamp(clock(),timezone.utc).isoformat()
    result["proof_digest"]=account.digest(result)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger",type=Path,required=True)
    args=parser.parse_args()
    output=asyncio.run(account.authenticated(lambda call:passive_preflight(call,args.ledger)))
    print(json.dumps(output,sort_keys=True,allow_nan=False))
