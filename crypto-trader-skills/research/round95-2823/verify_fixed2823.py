import argparse
import json
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from replay2823 import (
    Archives, DAY, END, FEE, INITIAL, LOT, MARKETS, MIN, ROOT, START, WARM,
    floor_step, funding_data, price_step, source_gates,
)

CANONICAL = "fixed_D_warm"
REPORT = "fmz-round95-2823-fixed-daily-and-confirmed-4d.json"
METRICS = ("trades", "unsettled", "gross", "fees", "after_fees", "execution", "funding", "net",
           "gross_wins", "fee_wins", "net_wins", "gross_dd", "fee_dd", "net_dd", "net_dd_pct",
           "realized_gross", "realized_after_fees", "realized_net", "events")


def dec(o, k):
    return D(o[k])


def prove_clock(archive, market, settings):
    daily = archive.ohlcv(market, "1d")
    cut = START + 207 * DAY
    changed = {t: (tuple(x * 100 for x in record) if t >= cut else record) for t, record in daily.items()}
    for days, phase in settings:
        strict = source_gates(daily, days, phase, WARM)
        mutated = source_gates(changed, days, phase, WARM)
        prefix = lambda rows: {t: d for t, d in rows.items() if t <= cut}
        assert prefix(strict) and prefix(strict) == prefix(mutated)
        assert all(d["rsi_inner_closed_ms"] < d["indicator_closed_ms"] <= t - DAY
                   for t, d in strict.items())
    return cut


def check_monetary(market, input_, archive, extra_):
    tick = MARKETS[market]
    funding = funding_data(archive, market, extra_)
    proof = defaultdict(list)
    candidate_positions = defaultdict(list)
    next_open_witnesses = defaultdict(list)
    scenarios = input_["markets"]
    for name, outcome in scenarios.items():
        history = outcome["ledger"]
        final_open = outcome["open_at_end"]
        activity = [*history, *([final_open] if final_open else [])]
        gates = input_["gates"][name]
        previous_end = None
        summed = defaultdict(lambda: D(0))
        closed = []
        before_net, previous_entry = D(0), D(0)
        timing_bound = D(0)
        gap_improvement = D(0)
        for ordinal, p in enumerate(activity):
            begin, size, side = p["entry_ms"], dec(p, "quantity"), p["side"]
            assert (previous_end is None or previous_end <= begin) and START <= begin < END
            signal = gates[str(begin)]
            assert signal["enter"] == side and signal["indicator_closed_ms"] <= begin - DAY
            raw_entry, entry = dec(p, "entry_market_ref"), dec(p, "entry_fill")
            next_open_witnesses[begin].append(raw_entry)
            assert entry == raw_entry + side * tick
            assert dec(p, "entry_fee") == entry * size * FEE
            if begin in funding:
                rate, mark, _, _ = funding[begin]
                timing_bound += abs(size * rate * mark)
            all_exits = p["exits"]
            is_settled = ordinal < len(history)
            stop = all_exits[-1]["ms"] if is_settled else END
            if previous_end == begin:
                equity_at_signal = previous_entry
            else:
                equity_at_signal = before_net
            assert size == floor_step((INITIAL + equity_at_signal) * D("0.30") / D(signal["close"]), LOT)
            is_partial = lambda x: x["reason"] == "5pct_limit_at_1pct"
            partials = [x for x in all_exits if is_partial(x)]
            rearm = "rearm" in name
            assert rearm or len(partials) <= 1
            assert all_exits[:len(partials)] == partials
            block, p_left = begin + DAY, size
            for order in partials:
                amount = floor_step(p_left * D("0.05"), LOT)
                assert dec(order, "size") == amount and block <= order["ms"] < stop
                witness = {"market": market, "case": name, "side": side, "target": dec(p, "target"),
                           "from": block, "until": stop, "known": order["ms"],
                           "known_price": dec(order, "ref"), "first": None}
                candidate_positions[block].append(witness)
                p_left -= amount
                block = (order["ms"] // DAY + 1) * DAY
            assert dec(p, "target") == price_step(entry * (1 + side * D("0.01")), tick)
            if ("no_TP" not in name and (not partials or rearm)
                and (p_left * D("0.05")) >= LOT and block < stop):
                witness = {"market": market, "case": name, "side": side, "target": dec(p, "target"), "from": begin + DAY,
                           "until": stop, "known": None, "first": None}
                witness["from"] = block
                candidate_positions[block].append(witness)
            amount, gross, costs, fees = D(0), D(0), D(0), D(0)
            for leg in all_exits:
                q, fill, ref = (dec(leg, n) for n in ("size", "fill", "ref"))
                assert 0 < q <= size - amount and begin <= leg["ms"] <= stop
                if is_partial(leg):
                    assert ref == fill and side * (fill - dec(p, "target")) >= 0
                    gap_improvement += q * abs(ref - dec(p, "target"))
                else:
                    d = gates[str(leg["ms"])]
                    assert d["exit"] == side or d["enter"] == -side
                    next_open_witnesses[leg["ms"]].append(ref)
                    assert ref - side * tick == fill
                g = side * q * (ref - raw_entry)
                e = q * (abs(fill - ref) + abs(entry - raw_entry))
                f = q * (entry + fill) * FEE
                assert (g, e, f) == (dec(leg, "gross"), dec(leg, "execution"), dec(leg, "fees"))
                assert g - e - f == dec(leg, "after_execution_fees")
                if leg["ms"] in funding:
                    rate, mark, _, _ = funding[leg["ms"]]
                    timing_bound += abs(q * rate * mark)
                amount += q
                gross, costs, fees = gross + g, costs + e, fees + f
            assert amount + dec(p, "remaining") == size
            assert (dec(p, "remaining") == 0) == is_settled
            want = [i for i in funding if begin < i <= stop and i < END]
            rows = p["marked_funding"]
            assert len(want) == len(rows)
            fund = D(0)
            for t, f in zip(want, rows, strict=True):
                remaining = size - sum(D(o["size"]) for o in all_exits if o["ms"] < t)
                rate, mark, stamp, kind = funding[t]
                assert (D(f["qty"]), D(f["rate"]), D(f["mark"]), f["event_ms"], f["resolution"]) == (remaining, rate, mark, stamp, kind)
                delta = -side * remaining * rate * mark
                assert dec(f, "cash") == delta
                fund += delta
            previous_entry = before_net
            if is_settled:
                previous_entry += sum(dec(x, "after_execution_fees") for x in all_exits if x["ms"] < stop)
            before_net += gross - costs - fees
            for label, v in (("g",gross), ("f",fees), ("e",costs), ("u",fund)):
                summed[label] += v
            if is_settled:
                closed.append((gross, fees, costs, fund))
            previous_end = stop

        assert sum(x[0] for x in closed) == dec(outcome, "gross")
        assert sum(x[1] for x in closed) == dec(outcome, "fees")
        assert sum(x[2] for x in closed) == dec(outcome, "execution")
        assert sum((x[3] for x in closed), D(0)) == dec(outcome, "funding")
        assert summed["g"] == dec(outcome, "realized_gross")
        assert summed["g"] - summed["f"] == dec(outcome, "realized_after_fees")
        assert summed["g"] - summed["f"] - summed["e"] + summed["u"] == dec(outcome, "realized_net")
        assert outcome["trades"] == len(history) and outcome["unsettled"] == int(final_open is not None)

        value, peak, diff, pct, counted = [D(0)]*3, [INITIAL]*3, [D(0)]*3, [D(0)]*3, [0]*3
        for g, f, e, c in closed:
            for i, single in enumerate((g, g-f, g-f-e+c)):
                value[i] += single
                counted[i] += single > 0
                current = INITIAL + value[i]
                peak[i] = max(peak[i], current)
                diff[i] = max(diff[i], peak[i] - current)
                pct[i] = max(pct[i], (peak[i] - current) / peak[i])
        assert value == [dec(outcome, x) for x in ("gross", "after_fees", "net")]
        assert diff == [dec(outcome, x) for x in ("gross_dd", "fee_dd", "net_dd")]
        assert counted == [outcome[x] for x in ("gross_wins", "fee_wins", "net_wins")]
        assert pct[2] == dec(outcome, "net_dd_pct")
        proof[name] = {"closed_cohorts": len(closed),
                       "funding_priority_upper_bound_usdt": timing_bound,
                       "favorable_target_gap_improvement_gross_usdt": gap_improvement,
                       "funding_missing_1h_filled_from_1m": sum(
                           x["resolution"] == "1m" for p in activity for x in p["marked_funding"])}

    active = []
    checked, quote_rows = [], 0
    for minute in archive.rows(market, "1m", minimum="2023-01"):
        t = int(minute[0])
        if t >= END:
            break
        if t in next_open_witnesses:
            assert all(D(minute[1]) == a for a in next_open_witnesses.pop(t))
        active = [r for r in active if r["until"] > t and r["first"] is None]
        active.extend(candidate_positions.get(t, []))
        if not active:
            continue
        h, l = D(minute[2]), D(minute[3])
        quote_rows += 1
        for r in active:
            directional_pass = h >= r["target"] if r["side"] == 1 else l <= r["target"]
            if directional_pass:
                opening = D(minute[1])
                price = max(opening, r["target"]) if r["side"] == 1 else min(opening, r["target"])
                assert "known_price" not in r or r["known_price"] == price
                r["minute_model_price"] = price
                r["first"] = t
                checked.append(r)
    for r in (r for values in candidate_positions.values() for r in values):
        assert r["known"] == r["first"], r
    assert not next_open_witnesses
    return {"case_checks": proof, "causal_partial_target_witnesses": checked, "eligible_minute_count": quote_rows}


def audited(replay, archive, extra_):
    scores, report = [], {}
    for market, data in replay.items():
        cut = prove_clock(archive, market, [(1,0), *((4,i) for i in range(4))])
        proof = check_monetary(market, data, archive, extra_)
        scenarios = data["markets"]
        for n, o in scenarios.items():
            assert D(o["net"]) < 0, (market,n,o["net"])
        s = scenarios[CANONICAL]
        assert s["trades"] > 0 and s["events"]["partial exit fill"] > 0
        values = {k: float(D(s[k])) if isinstance(s[k], str) else s[k] for k in METRICS}
        scores.append(dict(values, id=2823, group="Pine v5 / RSI and SuperTrend Fixed D",
            market=f"Binance {market} USD-M", currency="USDT", period="2023-01-01–2023-11-01 UTC",
            exit="5% at +1% or daily SuperTrend exit", interval="1d", archive_interval="1d + 1h + 1m",
            pine_source_version=5, order_family="Market + partial limit",
            repairs="Source Fixed D, nested lag, 2.5 bp per leg, one market tick"))
        report[market] = {"cases": scenarios, "causal_prefix_verified_through_ms": cut, **proof}
    return {
        "coverage": [[2823, "Tested · modeled historical Fixed D, original Auto 4D unverified",
                       "Used both source Fixed D inputs, one 5% target per entry, modeled next-open SuperTrend exit, fees, slippage and funding. BTC and ETH complete closed cohorts. All four declared UTC phases of causal 4D also lose in this window. The original hosted Auto 4D timing and fills remain unverified."]],
        "results": scores,
        "details": report,
        "parameters": {
            "starting_equity_usdt": 50000, "capital_percent": 30, "fees_bps_each_leg": 2.5,
            "market_slippage_ticks_each_leg": 1, "target_percent": 1, "target_size_percent": 5, "lot_size": 0.001,
            "order_model": "UTC end-of-day commands queue at next available minute open. Market orders use one quote tick. Target is activated on first completed daily calculation with a known average entry price, and fills once against high or low at the limit or the opening quote on a favorable gap. The main case interprets same-ID limits by matching from_entry to the held side. An otherwise identical no-TP case and a daily same-ID rearm case measure sensitivity.",
            "sizing": "30 percent of initial equity plus realized trading results excluding funding, divided by signal close and rounded down. Reversals use the signal-time equity before the following execution. Funding is booked before trade events at coincident 8-hour boundary.",
            "causal": "Each candle prefix excludes groups that have not closed at the daily bar open. The two security wrappers give RSI one additional completed context-bar lag. The source Fixed TF D options are selected for both indicators. Confirmed 4D diagnostics cover every UTC day phase with no lookahead. Pine state indicators prewarm from June 2022, and the signal position latch starts flat on the active boundary.",
            "native_account": "Exact original FMZ Auto 4D clock, fees, broker orders and source-reported equity are pending. These are independently measured alternative settings with the same input rules and an explicit modeled order ledger.",
            "drawdown": "Closed campaigns only. Terminal open positions remain unsettled. Their realized partials and funding are available separately. Projected mark-to-market drawdown and actual matching queue are outside this replay."
        },
        "market_archives": {**next(iter(replay.values()))["market_hashes"], **extra_},
        "sources": {
            "FMZ": "https://www.fmz.com/strategy/430974",
            "Pine_order_reference": "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
            "Pine_merge_reference": "https://www.tradingview.com/pine-script-docs/v5/faq/other-data-and-timeframes/",
            "Binance_archive": "https://github.com/binance/binance-public-data"
        }
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    args = p.parse_args()
    receipt = json.loads((ROOT / "replay2823.json").read_bytes())
    extras = json.loads((ROOT / "extra2823.json").read_bytes())
    result = audited(receipt, Archives(args.archive), extras)
    data = (json.dumps(result, ensure_ascii=False, default=str, indent=2)+"\n").encode("utf8")
    (ROOT / REPORT).write_bytes(data)
    print("Verified all 16 complete replay ledgers, causal prefixes, target first touches and funding.", sha256(data).hexdigest())
    for row in result["results"]:
        print(row["market"], row["trades"], row["net_wins"], row["net"])
