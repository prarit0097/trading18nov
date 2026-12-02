"""Reconcile the venue-clock session and test the complete original decision window."""

import argparse
import json
import sys
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

START = 1654041600000
END = START + 86_400_000
FEE = D("0.0004")
ZERO = D(0)
PREFIX = {
    "round115-4547/fmz-round115-4547-stateful-direction-correction.json":
        "f3f0d31baf251b50eaf31664d8ed1366fd8ba47f7c3ca359cbaf01864829b3df",
    "round116-4547/round116-4547-axs-through-285.json":
        "302daf9d529dedb101502ecda6425881e901c2fa5ed48d6dc5847567c91446c1",
    "round117-4547/round117-4547-axs-through-810.json":
        "6edcfdd1f828ba4c85d729ea6efe7e52bc65916774b86d60d9c6f9b9d8ab8a23",
    "round117-4547/round117-4547-ksm-venue-state.json":
        "d7dab3e9f2de7bb412391790e3f6566125f2e39241af50f666c2cee80aa8c7cb",
}
FUNDING = "8a3c75546cc50fd518e94d3ddbf1f6b74563f5054e2b9234023b1b7374bcba7b"
SELECTOR = "4eb556c56bd733b360a0dc8dfa476c4f0fecc0766c21665c11498ed157de4a3a"


def read(path, expected=None):
    raw = path.read_bytes()
    if expected:
        assert sha256(raw).hexdigest() == expected, path.name
    return json.loads(raw)


def same(left, right):
    assert abs(D(left) - D(right)) < D("1e-19"), (left, right)


def join_orders(prefix, suffix):
    first, last = suffix[0], prefix[-1]
    for key in ("symbol", "direction", "quantity", "fills", "arrival_ms", "cash_after"):
        if key == "cash_after":
            same(first[key], last[key])
        else:
            assert first[key] == last[key], (key, first[key], last[key])
    return prefix + suffix[1:]


def check_decisions(selector, traces, full):
    merged = {}
    for row in (record for trace in traces for record in trace):
        clock = row["decision_bar_open_ms"]
        prior = merged.setdefault(clock, row)
        for key in ("winner", "held_position", "original_stateful_side", "old_reference",
                    "new_reference", "init_price_before"):
            assert row[key] == prior[key], (clock, key, row[key], prior[key])
    assert len(selector) == 96
    scheduled = [START + n * 900_000 - 900_000 for n in range(96)]
    assert [row["bar_open_ms"] for row in selector] == scheduled
    assert sorted(merged) == scheduled[:len(merged)]
    for original in selector[:len(merged)]:
        replay = merged[original["bar_open_ms"]]
        assert replay["winner"] == original["symbol"]
        assert replay["new_reference"] == [original["close"], original["initPrice"]]
    if full:
        assert len(merged) == 96
    return list(merged.values())


def verify_held_state(trace, orders):
    index = 0
    held = []
    for decision in trace:
        clock = decision["decision_bar_open_ms"] + 900_000 + 15_000
        while index < len(orders) and orders[index]["arrival_ms"] <= clock:
            order = orders[index]
            quantity = D(order["position_after"])
            held = [(order["symbol"].replace("_",""),quantity)] if quantity else []
            index += 1
        expected = [(market,D(quantity)) for market,quantity in decision["held_position"]]
        assert held == expected,(clock,held,expected)


def signed_mark_and_rate(issuer, symbols, checked_rows):
    minute_close, envelopes, settlements = {}, {}, {}
    for symbol in symbols:
        marks = checked_rows(issuer, symbol, "mark")
        minute_close[symbol] = {int(row[6]) + 1:D(row[4]) for row in marks}
        assert list(minute_close[symbol]) == list(range(START + 60_000, END + 1, 60_000))
        envelopes[symbol] = {int(row[0]):(D(row[3]), D(row[2])) for row in marks}
        for row in checked_rows(issuer, symbol, "funding"):
            ms = int(row[0])
            if START <= ms < END:
                settlements[(ms, symbol)] = D(row[2])
    return minute_close, envelopes, settlements


def audit(orders, funding, issuer, packet, checked_rows, end):
    symbols = {row["symbol"] for row in orders}
    minute_close, envelopes, settlements = signed_mark_and_rate(issuer, symbols, checked_rows)
    proxies = {(row["funding_time_ms"], row["symbol"].replace("USDT", "_USDT")):row
               for row in packet["held_clock_mark_proxies"]}
    receipts = {(row["event_ms"], row.get("symbol", "AXS_USDT").replace("USDT","_USDT").replace("__","_")):row
                for row in funding}
    assert len(receipts) == len(funding)
    assert all(a["arrival_ms"] <= b["submitted_ms"] for a, b in zip(orders, orders[1:]))
    assert orders[0]["submitted_ms"] >= START and orders[-1]["arrival_ms"] <= end
    tape = [(row["arrival_ms"], 0, row) for row in orders]
    tape += [(clock, 1, (symbol, rate)) for (clock, symbol), rate in settlements.items() if clock <= end]
    tape += [(clock, 2, None) for clock in range(START + 60_000, end + 1, 60_000)]
    tape.sort(key=lambda row:row[:2])
    initial = wallet = D(1000)
    position = cost = ZERO
    instrument = None
    gross_total = fees_total = funding_total = ZERO
    cycle_gross = cycle_fee = cycle_funding = ZERO
    known_prices = funding_events = partial_exits = 0
    closed_cycles = []
    peaks = [initial, initial, initial]
    max_drawdowns = [ZERO, ZERO, ZERO]
    max_net_fraction = ZERO
    for clock, kind, row in tape:
        fair = cost
        if kind == 0:
            direction = row["direction"]
            qty = D(row["quantity"])
            fills = [(D(p), D(q)) for p, q in row["fills"]]
            assert sum(q for _, q in fills) == qty > 0
            assert all(p > 0 and q > 0 for p, q in fills)
            assert clock - row["submitted_ms"] == 40
            notional = sum(p*q for p,q in fills)
            price = notional / qty
            fee = FEE * notional
            same(price, row["vwap"])
            same(fee, row["fees"])
            limit = row.get("conservative_market_take_bound")
            if limit is not None:
                low, high = envelopes[row["symbol"]][clock - clock % 60_000]
                assert max(abs(p/m - 1) for p,_ in fills for m in (low,high)) < D(limit)
                known_prices += 1
            gross = ZERO
            if direction in {"buy", "sell"}:
                assert not position
                instrument = row["symbol"]
                position = qty if direction == "buy" else -qty
                cost = price
                cycle_gross, cycle_fee, cycle_funding = ZERO, fee, ZERO
            else:
                assert instrument == row["symbol"] and qty <= abs(position)
                assert direction == ("closebuy" if position>0 else "closesell")
                side = 1 if position>0 else -1
                gross = side * (price - cost) * qty
                position -= side * qty
                cycle_gross += gross
                cycle_fee += fee
                if position:
                    partial_exits += 1
                else:
                    closed_cycles.append([cycle_gross, cycle_gross-cycle_fee,
                                          cycle_gross-cycle_fee+cycle_funding])
            same(gross, row["gross"])
            same(position, row["position_after"])
            gross_total += gross
            fees_total += fee
            wallet += gross - fee
            same(wallet, row["cash_after"])
            fair = price
        elif kind == 1:
            symbol, rate = row
            if not position or symbol != instrument:
                assert (clock, symbol) not in receipts
                continue
            ledger = receipts.pop((clock, symbol))
            official = proxies[(clock, symbol)]
            assert D(official["signed_rate"]) == D(ledger["signed_rate"]) == rate
            assert D(ledger["quantity"]) == position
            fair = D(official["mark_event_at_nominal_clock"]["mark_price"])
            same(fair, ledger["exchange_time_public_mark"])
            payment = -position * rate * fair
            same(payment, ledger["modeled_cash"])
            cycle_funding += payment
            funding_total += payment
            wallet += payment
            same(wallet, ledger["cash_after"])
            funding_events += 1
        else:
            fair = minute_close[instrument][clock] if position else ZERO
        unrealized = (fair-cost)*position
        equities = (initial+gross_total+unrealized, initial+gross_total-fees_total+unrealized,
                    wallet+unrealized)
        for n,equity in enumerate(equities):
            peaks[n] = max(peaks[n], equity)
            max_drawdowns[n] = max(max_drawdowns[n],peaks[n]-equity)
        max_net_fraction = max(max_net_fraction,(peaks[2]-equities[2])/peaks[2])
    assert not receipts
    cycle_totals = [sum((cycle[index] for cycle in closed_cycles),ZERO) for index in range(3)]
    cycle_equities = [initial,initial,initial]
    cycle_peaks = cycle_equities.copy()
    cycle_drawdowns = [ZERO,ZERO,ZERO]
    cycle_net_drawdown_fraction = ZERO
    for cycle in closed_cycles:
        for index,gain in enumerate(cycle):
            cycle_equities[index] += gain
            cycle_peaks[index] = max(cycle_peaks[index],cycle_equities[index])
            cycle_drawdowns[index] = max(cycle_drawdowns[index],cycle_peaks[index]-cycle_equities[index])
        cycle_net_drawdown_fraction = max(cycle_net_drawdown_fraction,
                                           (cycle_peaks[2]-cycle_equities[2])/cycle_peaks[2])
    final_mark = minute_close[instrument][end] if end == END and position else None
    unrealized = ZERO if final_mark is None else (final_mark-cost)*position
    return {"closed_cycles":len(closed_cycles), "partial_exits":partial_exits,
            "gross_wins":sum(cycle[0]>0 for cycle in closed_cycles),
            "after_fee_wins":sum(cycle[1]>0 for cycle in closed_cycles),
            "net_wins":sum(cycle[2]>0 for cycle in closed_cycles),
            "closed_gross_usdt":cycle_totals[0],
            "closed_fees_usdt":cycle_totals[0]-cycle_totals[1],
            "closed_after_fees_usdt":cycle_totals[1],
            "closed_funding_usdt":cycle_totals[2]-cycle_totals[1],
            "closed_net_usdt":cycle_totals[2],
            "closed_drawdowns_usdt":cycle_drawdowns,
            "closed_net_drawdown_fraction":cycle_net_drawdown_fraction,
            "gross_realized_usdt":gross_total, "fees_usdt":fees_total, "funding_usdt":funding_total,
            "cash_usdt":wallet, "realized_net_usdt":wallet-initial, "final_symbol":instrument,
            "final_qty":position, "final_basis":cost if position else None, "final_mark":final_mark,
            "unrealized_usdt":unrealized, "terminal_equity_usdt":wallet+unrealized,
            "sampled_drawdowns_usdt":max_drawdowns, "sampled_net_drawdown_fraction":max_net_fraction,
            "signed_take_cap_checks":known_prices, "funding_events":funding_events,
            "orders":len(orders), "valuation_ms":end}


def main(repo, root, continuation, output):
    research = repo / "research"
    sys.path.insert(0,str(research/"round116-4547"))
    from verify_4547_economics import checked_rows, events, match_signed_ticks

    v115, v116, v117_payload, ksm_payload = [read(research/file,digest) for file,digest in PREFIX.items()]
    v117 = v117_payload["collector_replay"]
    ksm = ksm_payload["modeled_venue_branch"]
    orders = events(v115,v116)
    orders = join_orders(join_orders(orders,v117["order_ledger"]),ksm["orders"])
    party = [v115["selector_trace"],v116["stateful_selection"],v117["stateful_selections"],ksm["selector_trace"]]
    funding = v117["modeled_funding"].copy()
    full = continuation is not None
    if full:
        late = read(continuation)
        assert late["strategy_id"] == 4547 and late["previous_ksm_report_sha256"] == list(PREFIX.values())[-1]
        assert late["next_gap"] is None and late["cumulative_selector_decisions"] == 96
        assert late["terminal_valuation"]["utc_boundary_ms"] == END
        assert not late["terminal_valuation"]["forced_liquidation"]
        orders = join_orders(orders,late["orders"])
        party.append(late["selector_trace"])
        for row in late["funding"]:
            funding.append({"symbol":row["symbol"],"event_ms":row["event_ms"],
                            "quantity":row["signed_position"],"signed_rate":row["signed_rate"],
                            "exchange_time_public_mark":row["public_mark_proxy"],
                            "modeled_cash":row["cash"],"cash_after":row["wallet_after"]})
    selector = read(root/"round112/ghost4547/june1-exact-selector.json",SELECTOR)
    trace = check_decisions(selector,party,full)
    verify_held_state(trace,orders)
    issuer = root/"round116/ghost-issuer"
    packet = read(research/"round116-4547/round116-4547-funding-inputs.json",FUNDING)
    end = END if full else orders[-1]["arrival_ms"]
    summary = audit(orders,funding,issuer,packet,checked_rows,end)
    if not full:
        same(summary["cash_usdt"],ksm["terminal_cash_usdt"])
        assert summary["closed_cycles"] == 19 and len(trace) == 61
    pack = {"strategy_id":4547,"complete_day":full,"verified_decisions":len(trace),
            "basis":"Original source cycles. Sampled cash and open equity at execution, funding and signed minute marks.",
            "metrics":summary}
    if full:
        terminal=late["terminal_valuation"]
        same(summary["cash_usdt"],terminal["wallet_usdt"])
        same(summary["final_qty"],terminal["position_signed_base"])
        same(summary["unrealized_usdt"],terminal["unrealized_usdt"])
        same(summary["terminal_equity_usdt"],terminal["equity_usdt"])
        if summary["final_qty"]:
            assert summary["final_symbol"]==terminal["symbol"]
            same(summary["final_basis"],terminal["average_open_price"])
            same(summary["final_mark"],terminal["signed_23_59_minute_mark"])
        pack["continuation_sha256"] = sha256(continuation.read_bytes()).hexdigest()
        pack["signed_ticker_checks"] = match_signed_ticks(issuer,late["ticker_observations"])
    output.write_text(json.dumps(pack,default=str,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(len(trace),summary,sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo","research_root","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--continuation",type=Path)
    args = parser.parse_args()
    main(args.repo,args.research_root,args.continuation,args.output)
