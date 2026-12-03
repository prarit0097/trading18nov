"""Evaluate the fixed public Delta depth-rank observation from verified sealed chunks."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from basket_replay import CASH, DRAG, FEE, PRODUCTS, reserve
from liquidation_joint import DELTA, SYMS, index_delta, quote_asof, rows


ROOT = Path(__file__).resolve().parent
RUN = "run-1796258621387-7892"
PROTOCOL = "6cd7f4cd30dd4440e12b5b2762c0e60993eb673d14ee58e10ef90aa96b7b6ab9"


def study_clocks(start):
    minute, hour = 60000, 3600000
    first = ((start + minute + minute - 1) // minute) * minute
    if first % hour == 0 or first // hour != (first + 1201250) // hour:
        first = ((first + hour - 1) // hour) * hour + minute
    return [first, first + 601000]


def sides(scores):
    ranked = sorted(SYMS, key=scores.__getitem__, reverse=True)
    if scores[ranked[1]] == scores[ranked[2]]:
        return None
    return {sym: (1 if sym in ranked[:2] else -1) for sym in SYMS}


def snapshot(index, clock):
    quotes, issues = {}, {}
    for symbol in SYMS:
        quote = quote_asof(index, symbol, clock)
        reason = quote["reason"]
        if not reason and min(D(str(quote[k])) for k in ("bid_contracts","ask_contracts")) < 3:
            reason = "depth_below_three"
        if reason:
            issues[symbol] = reason
        else:
            quotes[symbol] = quote
    return quotes, issues


def interval(index, clock, terminal, products):
    entry, exit_time = clock + 250, clock + 600250
    row = dict(decision_ms=clock, entry_ms=entry, exit_ms=exit_time, net_usd=None)
    right = index[2][1]

    def unavailable(stage):
        return dict(row, status=("censored_" if terminal else "pending_") + stage)

    if right is None or right < clock:
        return unavailable("direction")
    history = {s: [] for s in SYMS}
    for t in (clock - 2000, clock - 1000, clock):
        quotes, issues = snapshot(index, t)
        if issues:
            return dict(row, status="direction_veto", first_failed_sample_ms=t, issues=issues)
        for s, q in quotes.items():
            bid_size, ask_size = [D(str(q[k])) for k in ("bid_contracts","ask_contracts")]
            history[s].append((bid_size - ask_size) / (bid_size + ask_size))
    scores = {s: median(v) for s,v in history.items()}
    direction = sides(scores)
    row["median_imbalance"] = {s: str(x) for s,x in scores.items()}
    if not direction:
        return dict(row, status="direction_rank_tie")
    row["directions"] = direction
    if right < entry:
        return unavailable("entry")
    quotes, issues = snapshot(index, entry)
    if issues:
        return dict(row, status="entry_quote_veto", issues=issues)
    orders = [dict(symbol=s, quantity=str(3 * D(products[s]["contract_value"])), leverage=5) for s in SYMS]
    prices = {s: D(str(quotes[s]["ask" if direction[s] == 1 else "bid"])) for s in SYMS}
    budget = reserve(orders, prices, direction, products, CASH, D(0))
    row.update(entry_prices={s:str(v) for s,v in prices.items()}, reserve=budget, initial_budget_eligible=bool(budget))
    if right < exit_time:
        return unavailable("endpoint")
    invalid = Counter()
    for t in range(entry + 1000, exit_time + 1, 1000):
        _, issues = snapshot(index,t)
        invalid.update(issues.values())
    breaks = {s:sum(entry < t <= exit_time for t,_ in index[1][s]) for s in SYMS}
    row.update(path_complete=not invalid and not any(breaks.values()), invalid_symbol_seconds=dict(invalid), stream_breaks=breaks)
    quotes, issues = snapshot(index, exit_time)
    if issues:
        return dict(row,status="endpoint_censored",issues=issues)
    legs = {}
    for s in SYMS:
        px = D(str(quotes[s]["bid" if direction[s] == 1 else "ask"]))
        qty = 3 * D(products[s]["contract_value"])
        gross = qty * direction[s] * (px - prices[s])
        turnover = qty * (px + prices[s])
        legs[s] = dict(exit_price=str(px),gross_usd=gross,fee_usd=turnover*FEE,drag_usd=turnover*DRAG)
    gross, fees, drag = (sum(z[k] for z in legs.values()) for k in ("gross_usd","fee_usd","drag_usd"))
    net = gross - fees - drag
    return dict(row, status="endpoint_observed", legs=legs, gross_usd=gross, fees_usd=fees, drag_usd=drag,
                net_usd=net, net_positive=net>0, stress_net_usd=gross-D("1.5")*(fees+drag))


def evaluate(run):
    protocol = (ROOT/"microrep_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    state = json.loads((run/"status.json").read_bytes())
    if (sha256(protocol).hexdigest()!=PROTOCOL or run.name!=RUN or state["source"]!=DELTA
            or state["start_ms"]!=1796258621387 or tuple(state["symbols"])!=SYMS):
        raise ValueError("Capture or registration mismatch")
    chunks = state["chunks"]
    idx = index_delta(rows(run, state, chunks))
    products = json.loads(PRODUCTS.read_bytes())["products"]
    clocks = study_clocks(state["start_ms"])
    results = [interval(idx,c,state["terminal"],products) for c in clocks]
    known = [r["net_positive"] for r in results if r["status"]=="endpoint_observed"]
    return dict(protocol_sha256=PROTOCOL,
                replay_sha256=sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                recorder_sha256=state["program_sha256"], run=run.name, market_source=DELTA,
                start_ms=state["start_ms"], nominal_end_ms=state["nominal_end_ms"],
                terminal=state["terminal"], receipt_range_ms=idx[2], source_asof_ms=state["asof_ms"],
                hashes={x["file"]:x["sha256"] for x in chunks}, rows_verified=sum(x["rows"] for x in chunks),
                outcomes=results, both_positive=(all(known) if len(known)==2 else None),
                actual_orders=0, actual_fills=0, realized_account_pnl=None)


if __name__=="__main__":
    result=evaluate(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2,allow_nan=False,default=str)+"\n",encoding="utf8")
    print("sealed chunks",len(result["hashes"]),"rows",result["rows_verified"],"status",
          [x["status"] for x in result["outcomes"]],"terminal",result["terminal"])
