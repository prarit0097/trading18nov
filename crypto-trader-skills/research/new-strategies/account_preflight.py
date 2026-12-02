"""Read-only Delta India testnet preflight for a single frozen basket proposal.

Output is a review receipt. No order, leverage change or account mutation is
available here. Input ledger and authenticated responses stay on the machine.
"""
import argparse
import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from functools import partial
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

import basket_rules
from basket_replay import PROJECT, SYMBOLS, reserve
from crypto_skills.delta_ledger import _call_delta, _delta_testnet_parameters

IST = timezone(timedelta(hours=5, minutes=30))
ALLOWED = {"get_connection_status", "get_wallet_balances", "get_wallet_transactions",
           "get_margined_positions", "get_open_orders", "get_product", "get_orderbook",
           "get_product_leverage"}
HOLDS = tuple(PROJECT / "runs" / name / "ENTRY_HOLD" for name in ("trade1", "delta-demo-loop"))


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def rule_hash():
    return sha256(Path(basket_rules.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def number(value):
    n = D(str(value))
    if not n.is_finite():
        raise ValueError("nonfinite")
    return n


async def pages(read, tool, args):
    items, seen = [], set()
    for _ in range(2000):
        response = await read(tool, args)
        data, meta = response["result"], response["meta"]
        if not isinstance(data, list) or not isinstance(meta, dict) or "after" not in meta:
            raise ValueError("unproven pagination")
        items.extend(data)
        cursor = meta["after"]
        if cursor in (None, ""):
            return items
        if not isinstance(cursor, str) or cursor in seen:
            raise ValueError("invalid pagination")
        seen.add(cursor)
        args = dict(args, after=cursor)
    raise ValueError("incomplete pagination")


def daily_loss(rows, account, usd_asset, left_us, right_us):
    net, seen = D(0), {}
    for row in rows:
        raw = row["created_at"]
        ts = datetime.fromisoformat(raw)
        if ts.tzinfo is None:
            raise ValueError("posting time ambiguous")
        at = round(ts.timestamp() * 1e6)
        if not left_us <= at <= right_us:
            raise ValueError("posting outside requested interval")
        ident = str(row.get("uuid") or row.get("id") or "")
        if not ident or str(row["user_id"]) != str(account):
            raise ValueError("posting identity mismatch")
        if ident in seen:
            if seen[ident] != row:
                raise ValueError("conflicting posting identity")
            continue
        seen[ident] = row
        amount, kind = number(row["amount"]), row["transaction_type"]
        if kind in {"deposit", "withdrawal"}:
            continue
        if str(row["asset_id"]) != str(usd_asset):
            raise ValueError("non-USD trading posting")
        if kind == "cashflow":
            meta = row.get("meta_data") or {}
            if not row.get("product_id") or number(meta["exit_price"]) <= 0 or number(meta["position_size"]) == 0:
                raise ValueError("unrecognized cashflow")
        elif kind not in {"commission", "funding", "settlement", "liquidation_fee"}:
            raise ValueError("unrecognized posting")
        net += amount
    return max(D(0), -net)


def frozen(snapshot, seal, now):
    if not snapshot or not seal or digest(snapshot) != seal["observation"] or seal["rule"] != rule_hash():
        return {}
    slot = snapshot["slot"]
    observed = snapshot["observed_at"]
    if (snapshot["authority"] != "public_testnet_observation" or snapshot["status"] != "observed"
            or slot % 300 or not slot <= observed <= now <= slot + 60
            or slot % 3600 == 0 or slot // 3600 != int(now+600) // 3600):
        return {}
    bars = snapshot["bars"]
    expected = list(range(slot-24*300, slot, 300))
    if any([r["time"] for r in bars[prefix+s]] != expected
           for s in SYMBOLS for prefix in ("", "MARK:")):
        return {}
    computed = basket_rules.propose({s:bars[s] for s in SYMBOLS},
                                    {s:bars["MARK:"+s] for s in SYMBOLS})
    return computed if computed == snapshot["candidates"] else {}


async def _read_facts(call, c, clock, holds, *, read_books=True):
    """Shared authenticated inventory and market reads. Return private values only in memory."""
    started = clock()
    active_step = "environment"

    async def read(name, args):
        if name not in ALLOWED:
            raise ValueError("unsupported read")
        response = await call(name, args)
        if not isinstance(response, dict) or response.get("success") is False:
            raise ValueError("read failed")
        return response

    try:
        env = await read("get_connection_status", {})
        if env.get("environment") != "india_testnet" or env.get("credentials_configured") is not True:
            raise ValueError("wrong environment")
        c["india_testnet"] = True
        c["legacy_entry_holds_present"] = all(p.is_file() for p in holds) and len(holds) == 2
        active_step = "authenticated_inventory_and_products"
        funds, pos, orders, *metadata = await asyncio.gather(
            read("get_wallet_balances", {}), read("get_margined_positions", {}),
            pages(read, "get_open_orders", {"states":["open","pending"], "page_size":100}),
            *(read("get_product", {"symbol":s}) for s in SYMBOLS))
        ws = [r for r in funds["result"] if r.get("asset_symbol") == "USD"]
        if len(ws) != 1 or not ws[0].get("user_id") or not ws[0].get("asset_id"):
            raise ValueError("wallet ambiguity")
        wallet = ws[0]
        cash = number(wallet["available_balance"])
        c["usd_available_positive"] = cash > 0
        if not isinstance(pos["result"], list) or (pos.get("meta") or {}).get("after"):
            raise ValueError("position history incomplete")
        c["no_positions"] = all(number(r["size"]) == 0 for r in pos["result"])
        c["no_open_pending_orders"] = not orders
        products = {s:a["result"] for s,a in zip(SYMBOLS, metadata)}
        c["product_units_and_ticks"] = all(
            p["symbol"] == s and p["trading_status"] == "operational" and p["state"] == "live"
            and p["contract_type"] == "perpetual_futures" and p["notional_type"] == "vanilla"
            and p["is_quanto"] is False and p["underlying_asset"]["symbol"] == p["contract_unit_currency"] == s[:-3]
            and p["quoting_asset"]["symbol"] == p["settling_asset"]["symbol"] == "USD"
            and number(p["tick_size"]) > 0 and D(3)*number(p["contract_value"]) == number(basket_rules.UNITS[s])
            and 0 <= number(p["taker_commission_rate"]) < D(".01") for s,p in products.items())
        active_step = "wallet_postings_and_leverage"
        cutoff = clock()
        midnight = datetime.fromtimestamp(cutoff, IST).replace(hour=0,minute=0,second=0,microsecond=0)
        lower, upper = round(midnight.timestamp()*1e6), int(cutoff*1e6)
        postings, *levs = await asyncio.gather(
            pages(read, "get_wallet_transactions", {"start_time_us":lower,"end_time_us":upper,"page_size":100}),
            *(read("get_product_leverage", {"product_id":products[s]["id"]}) for s in SYMBOLS))
        loss = daily_loss(postings, wallet["user_id"], wallet["asset_id"], lower, upper)
        c["ist_day_costs_verified_below_limit"] = loss < 30
        leverage = {s:number(a["result"]["leverage"]) for s,a in zip(SYMBOLS,levs)}
        c["authenticated_leverage_within_cap"] = all(
            1 <= leverage[s] <= 5 and str(a["result"]["user_id"]) == str(wallet["user_id"])
            and a["result"]["product_id"] == products[s]["id"] for s,a in zip(SYMBOLS,levs))
        active_step = "public_quotes"
        responses = (await asyncio.gather(*(read("get_orderbook", {"symbol":s,"depth":1}) for s in SYMBOLS))
                     if read_books else ())
        now = clock()
        c["account_reads_recent"] = (0 <= now-started <= 15 and 0 <= now-cutoff <= 10
                                     and datetime.fromtimestamp(now,IST).date() == midnight.date())
        quotes = {}
        for s,response in zip(SYMBOLS,responses):
            q = response["result"]
            bid, ask = q["buy"][0], q["sell"][0]
            bp, ap = number(bid["price"]), number(ask["price"])
            age = now-int(q["last_updated_at"])/1e6
            if (q["symbol"] == s and 0 <= age <= 3 and 0 < bp < ap and (ap-bp)/bp <= D(".003")
                    and min(number(bid["size"]),number(ask["size"])) >= 3 and
                    all(px % number(products[s]["tick_size"]) == 0 for px in (bp,ap))):
                quotes[s] = (bp, ap, q["last_updated_at"])
        if read_books:
            c["fresh_four_books_and_depth"] = len(quotes) == 4
        return now, cash, loss, products, leverage, quotes
    except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as exc:
        raise GateError(active_step+"_unverified") from exc


class GateError(ValueError):
    """A public-safe failure classification."""


async def preflight(call, snapshot=None, seal=None, rule=None, *, clock=time.time, holds=HOLDS):
    """Use read-only MCP tools through an injectable async call(name,args)."""
    result = dict(status="do_not_submit", environment_verified=False, checks={}, rule=rule,
                  orders_submitted=0, limits=dict(contracts_per_leg=3, legs=4, per_trade_usd=10,
                  daily_usd=30, max_leverage=5, cash_fraction=0.8), reasons=[])
    c = result["checks"]
    active_step = "environment"

    try:
        now, cash, loss, products, leverage, quotes = await _read_facts(call, c, clock, holds)
        result["environment_verified"] = c["india_testnet"]
        active_step = "frozen_basket"
        calculated = frozen(snapshot,seal,now)
        sides = calculated.get(rule)
        c["immutable_fresh_four_leg_signal"] = bool(sides and set(sides)==set(SYMBOLS)
                                                    and all(v in (-1,1) for v in sides.values()))
        if c["immutable_fresh_four_leg_signal"] and c["fresh_four_books_and_depth"]:
            initial = snapshot["books"]
            prices = {s:quotes[s][1 if sides[s]>0 else 0] for s in SYMBOLS}
            c["quote_identity_and_price_preserved"] = all(
                initial[s]["fresh"] and snapshot["slot"] <= initial[s]["received_at"] <= snapshot["observed_at"]
                and 0 <= snapshot["observed_at"]-initial[s]["exchange_at"] <= 3
                and number(initial[s]["ask_contracts" if sides[s]>0 else "bid_contracts"]) >= 3
                and sides[s]*(prices[s]-number(initial[s]["ask" if sides[s]>0 else "bid"])) <= 0
                and snapshot["products"][s]["id"] == products[s]["id"]
                and number(snapshot["products"][s]["tick_size"]) == number(products[s]["tick_size"])
                and number(snapshot["products"][s]["contract_value"]) == number(products[s]["contract_value"])
                for s in SYMBOLS)
            if c["authenticated_leverage_within_cap"]:
                orders = [dict(symbol=s, quantity=str(basket_rules.UNITS[s]), leverage=leverage[s]) for s in SYMBOLS]
                # Derive directional stops and fee/execution buffers under the current configured leverage.
                c["combined_margin_and_risk"] = reserve(orders,prices,sides,products,cash,loss) is not None
            result["expires_at"] = min(snapshot["slot"]+60, *(float(q[2])/1e6+3 for q in quotes.values()))
        if c.get("combined_margin_and_risk") and all(c.values()) and clock() <= result["expires_at"]:
            result["status"] = "ready_for_review"
    except GateError as err:
        result["reasons"].append(str(err))
        result["environment_verified"] = c.get("india_testnet", False)
    except (ArithmeticError, ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError):
        result["reasons"].append(active_step+"_unverified")
    result["reasons"].extend(k for k,v in c.items() if not v)
    result["checked_at_utc"] = datetime.fromtimestamp(clock(), timezone.utc).isoformat()
    # Commit only to the signed-off PUBLIC predicates, not raw low-entropy private facts.
    result["proof_digest"] = digest(dict(receipt=result, signal_seal=seal,
                                         scope="read-only review, no authenticated order receipt"))
    return result


def latest(path):
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
        identity = json.loads(db.execute("SELECT identity FROM metadata WHERE id=1").fetchone()[0])
        if identity["endpoint"] != "https://cdn-ind.testnet.deltaex.org/v2":
            raise ValueError("unexpected source")
        row = db.execute("SELECT payload FROM observations ORDER BY slot DESC LIMIT 1").fetchone()
        if not row:
            return None, None
        snap = json.loads(row[0])
        return snap, {"observation":digest(snap),"rule":identity["rule"]}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger",type=Path)
    parser.add_argument("--rule",choices=basket_rules.NAMES)
    args = parser.parse_args()
    snapshot, seal = latest(args.ledger) if args.ledger else (None,None)
    result = await authenticated(lambda call:preflight(call,snapshot,seal,args.rule))
    print(json.dumps(result,sort_keys=True,allow_nan=False))


async def authenticated(check):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    local = Path(sys.executable).parent / "delta-exchange-mcp.exe"
    params = _delta_testnet_parameters()
    if local.is_file() and version("delta-exchange-mcp") == "0.7.2":
        params = StdioServerParameters(command=str(local),env=dict(os.environ,DELTA_MCP_ENV="india_testnet"))
    with open(os.devnull,"w") as log:
        async with stdio_client(params,errlog=log) as pipes:
            async with ClientSession(*pipes) as session:
                await session.initialize()
                return await check(partial(_call_delta,session))


if __name__=="__main__":
    asyncio.run(main())
