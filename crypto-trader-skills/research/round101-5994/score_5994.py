"""Reconcile closed published-source hedge increments for workbook scoring."""

import argparse
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

PACKET = "2f0f10824d1bc8ed162ec6cd4cdb05268c6b91ef7cabd35493d167e08890222f"
DAYS = ("2026-06-01", "2026-07-01", "2026-08-01")
SIGN = {"BUY": D(1), "SELL": D(-1)}
FEE = D("0.0005")


def drawdown(moves):
    equity = peak = greatest_drop = D(0)
    for move in moves:
        equity += move
        peak = max(peak, equity)
        greatest_drop = max(greatest_drop, peak - equity)
    return greatest_drop


def reconcile(case, verified):
    positions = case["modeled_fills"]
    anchor = D(case["initialization_anchor"])
    starting_position = D(case["initial_perpetual_position_btc"])
    factor = case["inventory_factor"]
    assert case["censored"] is None and not case["terminal_open_adjustment_fill_indexes"]
    assert starting_position == -factor and D(case["initial_collateral_usdt"]) == 100_000 * factor
    assert D(case["terminal_position"]) == anchor and D(case["minimum_margin_excess_usdt"]) > 0
    assert len(positions) == verified["verified_fills"] and len(case["funding"]) == verified["verified_funding_events"]
    quantities = []
    for fill in positions:
        size, price, limit = (D(fill[x]) for x in ("quantity", "price", "limit"))
        signed_size = size * SIGN[fill["side"]]
        assert size > 0 and size % D(".001") == 0 and price % D(".1") == limit % D(".1") == 0
        assert size * limit >= 50 and D(fill["visible_capacity"]) >= size
        assert D(fill["pre_position"]) + signed_size == D(fill["post_position"])
        assert price <= limit if signed_size > 0 else price >= limit
        assert size * price * FEE == D(fill["fee_usdt"])
        assert fill["arrival_us"] - fill["decision_us"] == 100_000
        assert fill["quote_origin_us"] <= fill["quote_receipt_us"] <= fill["arrival_us"]
        assert fill["arrival_us"] - fill["quote_receipt_us"] <= 5_000_000
        quantities.append(signed_size)

    assert all(a["arrival_us"] < b["arrival_us"] for a,b in zip(positions, positions[1:]))
    assert D(positions[0]["pre_position"]) == starting_position
    assert D(positions[0]["post_position"]) == anchor
    assert all(a["post_position"] == b["pre_position"] for a,b in zip(positions,positions[1:]))
    cycles = []
    used_indexes = []
    for cycle in case["closed_adjustments"]:
        indexes = cycle["fills"]
        assert indexes and min(indexes) > 0
        used_indexes.extend(indexes)
        assert indexes == list(range(indexes[0], indexes[-1] + 1))
        selected = [positions[i] for i in indexes]
        opened, closed = cycle["opened_us"], cycle["closed_us"]
        assert opened == selected[0]["arrival_us"] and closed == selected[-1]["arrival_us"] and opened < closed
        assert D(selected[0]["pre_position"]) == anchor == D(selected[-1]["post_position"])
        assert all(D(m["post_position"]) != anchor for m in selected[:-1])
        assert sum(quantities[i] for i in indexes) == 0
        gross = -sum(quantities[i] * D(positions[i]["price"]) for i in indexes)
        fees = sum(D(fill["fee_usdt"]) for fill in selected)
        derived_funding = D(0)
        for item in case["funding"]:
            t = item["time_ms"] * 1000
            if opened <= t < closed:
                current = starting_position
                for state in positions:
                    if state["arrival_us"] > t:
                        break
                    current = D(state["post_position"])
                assert D(item["position"]) == current
                expected = -(current - anchor) * D(item["mark"]) * D(item["rate"])
                assert expected == D(item["overlay_cash_usdt"])
                derived_funding += expected
        after = gross - fees
        amounts = (gross, fees, derived_funding, after + derived_funding)
        for expected, key in zip(amounts, ("gross_usdt", "fee_usdt", "funding_usdt", "net_usdt"), strict=True):
            assert expected == D(cycle[key])
        cycles.append((gross, fees, derived_funding, after, after + derived_funding))
    assert used_indexes == list(range(1, len(positions)))
    assert len(cycles) == verified["verified_closed_adjustments"]
    return cycles


def main(args):
    raw = args.packet.read_bytes()
    assert sha256(raw).hexdigest() == PACKET
    packet = json.loads(raw)
    assert packet["results"] == []
    assert packet["source_replay"]["pinned_commit"] == "3351adad0a09f6a57a202219d3e52fe794672421"
    cases = packet["source_replay"]["cases"]
    assert [(c["date"], c["inventory_factor"]) for c in cases] == [(d,n) for d in DAYS for n in (2,3)]
    rows, digest = [], []
    for case, proof, summary in zip(cases, packet["independent_replay"], packet["case_summaries"], strict=True):
        assert (case["date"], case["inventory_factor"]) == (proof["date"], proof["inventory_factor"])
        cycles = reconcile(case, proof)
        if not cycles:
            assert len(case["modeled_fills"]) == 1 and summary["closed_adjustments"] == 0
            continue
        gross_values, costs, funding_values, after_fee, net_values = zip(*cycles, strict=True)
        gross, fees, funding, after, net = map(sum, (gross_values,costs,funding_values,after_fee,net_values))
        count = len(cycles)
        gross_dd, fee_dd, net_dd = map(drawdown, (gross_values,after_fee,net_values))
        assert count == summary["closed_adjustments"]
        assert net == D(summary["closed_overlay_net_usdt"]) and net_dd == D(summary["closed_value_series_max_drawdown_usdt"])
        wins = tuple(sum(amount > 0 for amount in series) for series in (gross_values,after_fee,net_values))
        assert wins[2] == summary["closed_adjustment_wins_net"]
        factor = case["inventory_factor"]
        rows.append({
            "id": 5994, "currency": "USDT", "group": f"Hummingbot BTC hedge / {factor}× inventory",
            "period": f"{case['date']} UTC", "market": "Binance BTCUSDT perp and spot marks",
            "exit": "Post-initialization futures adjustment returns to anchor",
            "trades": count, "unsettled": 0, "gross_wins": wins[0], "fee_wins": wins[1], "net_wins": wins[2],
            "gross": float(gross), "fees": float(fees), "after_fees": float(after), "execution": 0,
            "funding": float(funding), "net": float(net), "gross_dd": float(gross_dd), "fee_dd": float(fee_dd),
            "net_dd": float(net_dd), "net_dd_pct": None,
            "interval": "60s poll, 100 ms delivery", "archive_interval": "Archived BBO quotes and funding",
            "order_family": "Marketable limits", "repairs": "Scaled opening inventory; existing hedge stays in place",
            "realized_gross": float(gross), "realized_after_fees": float(after), "realized_net": float(net),
        })
        digest.append({"date": case["date"], "factor": factor, "closed_adjustments": count, "wins": wins,
                       "net_usdt": str(net), "closed_drawdown_usdt": str(net_dd),
                       "anchor_btc": case["initialization_anchor"]})
    assert len(rows) == 3 and sum(r["trades"] for r in rows) == 12
    assert sum(r["net_wins"] for r in rows) == 7
    final = {
        "strategy_id":5994,
        "coverage":[[5994,"Tested · BTC hedge adjustments at 2× and 3× starting inventory",
                     "The unchanged hedge source closed 12 incremental adjustments in three known-day sensitivity scenarios. Orders, timing, fees, funding and drawdown were independently reconciled. Three other scenarios only initialized. Rows are separate portfolio resets. The baseline inventory result and full portfolio performance are unmeasured by these rows."]],
        "results": rows, "scope": "Matched increments after the first order establishes the anchor. Only incremental futures P&L, modeled fees and incremental funding are measured. The initial adjustment, baseline spot and perpetual inventory, and original Bybit account are outside the scored returns. Full account equity and percentage drawdown are omitted. The same July date appears at different sizes and should not be pooled as independent market evidence.",
        "sealed_replay_sha256": PACKET,
        "all_cases": packet["case_summaries"], "scored_case_checks": digest,
        "fee_and_rule_sources": ["https://hummingbot.org/strategies/v1-strategies/hedge/",
                                 packet["dated_binance_50_usdt_notional"]],
    }
    args.output.write_text(json.dumps(final,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"Verified {len(rows)} modeled scenarios, 12 closes, 7 net wins, and all remaining adjustments flat to anchor.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet",type=Path)
    p.add_argument("output",type=Path)
    main(p.parse_args())
