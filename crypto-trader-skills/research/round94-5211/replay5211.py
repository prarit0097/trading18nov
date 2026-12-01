import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP
from pathlib import Path

from indicators5211 import (
    D, DAY, END, FEE, HOUR, INITIAL, LOT, MINUTE, ROOT, START, TICKS, WARM,
    chart_inputs, funding_rates, signals, table, validate_inputs,
)


def round_to(value, step, how=ROUND_HALF_UP):
    return (value / step).to_integral_value(rounding=how) * step


def pnl_stats(values):
    total, peak, absolute, ratio = D(0), INITIAL, D(0), D(0)
    for pnl in values:
        total += pnl
        equity = INITIAL + total
        peak = max(peak, equity)
        drop = peak - equity
        absolute, ratio = max(absolute, drop), max(ratio, drop / peak)
    return total, sum(x > 0 for x in values), absolute, ratio


class Broker:
    def __init__(self, market, decisions, funding, reservation, high_first, fee):
        self.step, self.decisions, self.funding = TICKS[market], decisions, funding
        self.reservation, self.high_first, self.fee = reservation, high_first, fee
        self.cash, self.lot, self.trades = INITIAL, None, []
        self.exposed_days = set()
        self.funding_flow, self.exit_calls = D(0), Counter()

    def price(self, value):
        return round_to(value, self.step)

    def enter(self, t, open_, anchor):
        qty = round_to(self.cash / (open_ * (1 + self.fee)), LOT, ROUND_DOWN)
        assert qty > 0
        paid = qty * open_ * self.fee
        self.cash -= paid
        self.lot = {"timestamp_ms": t, "price": open_, "quantity": qty, "remaining": qty, "continuous_peak": None,
                    "tp_qty": D(0), "tp_active": False, "tp_filled": False, "trail_filled": False,
                    "trail_reserved": qty, "distance": self.price(anchor * D("0.013")),
                    "stop": None, "exits": [], "funding": [], "fees": paid}
        self.exit_calls["initial_trail"] += 1

    def close(self, t, px, quantity, kind):
        p = self.lot
        assert t >= p["timestamp_ms"] and 0 < quantity <= p["remaining"] and px > 0
        receipt = {"timestamp_ms": t, "price": px, "quantity": quantity, "kind": kind,
                   "fees": quantity * px * self.fee, "gross": quantity * (px - p["price"])}
        p["remaining"] -= quantity
        p["exits"].append(receipt)
        p["fees"] += receipt["fees"]
        self.cash += receipt["gross"] - receipt["fees"]
        if not p["remaining"]:
            p["gross"] = sum(x["gross"] for x in p["exits"])
            p["funding_pnl"] = sum((x["pnl"] for x in p["funding"]), D(0))
            p["net"] = p["gross"] - p["fees"] + p["funding_pnl"]
            assert p["quantity"] == sum(x["quantity"] for x in p["exits"])
            self.trades.append(p)
            self.lot = None

    def amend(self, anchor):
        p = self.lot
        target = round_to(p["quantity"] * D("0.20"), LOT, ROUND_DOWN)
        if not p["tp_active"] and not p["tp_filled"] and target > 0:
            if self.reservation == "tp_first_at_close" and not p["trail_filled"] and p["remaining"] > target:
                p["tp_active"] = True
                p["tp_qty"] = target
                p["trail_reserved"] = p["remaining"] - target
                self.exit_calls["late_tp_reservation"] += 1
            if self.reservation == "retain_first_resting" and p["remaining"] - p["trail_reserved"] >= target:
                p["tp_active"] = True
                p["tp_qty"] = target
                self.exit_calls["late_tp_reservation"] += 1
        distance = self.price(anchor * D("0.013"))
        if distance != p["distance"]:
            self.exit_calls["trail_offset_amend"] += 1
        p["distance"] = distance
        if p["continuous_peak"] is not None and not p["trail_filled"]:
            p["stop"] = self.price(p["continuous_peak"] - distance)

    def advance(self, t, raw):
        if self.lot and t in self.funding:
            rate, mark, stamp = self.funding[t]
            assert mark is not None, ("Open at unavailable mark", t)
            pnl = -self.lot["remaining"] * rate * mark
            self.cash += pnl
            self.funding_flow += pnl
            self.lot["funding"].append({"timestamp_ms": stamp, "mark_proxy": mark, "rate": rate,
                                        "quantity": self.lot["remaining"], "pnl": pnl})

        decision = self.decisions.get(t)
        if self.lot is None and not (decision and decision["enter"]):
            return
        o, h, l, c = tuple(D(x) for x in raw[1:5])
        self.exposed_days.add(t // DAY * DAY)
        if decision:
            if self.lot and decision["exit"]:
                self.close(t, o, self.lot["remaining"], "ATR_market_open")
            elif self.lot is None and decision["enter"]:
                self.enter(t, o, decision["anchor"])
            elif self.lot:
                self.amend(decision["anchor"])

        # Run each possible minute path. Stops at the gap get the opening
        # price, and crossed sell limits improve to the opening price.
        before = None
        for price in (o, h, l, c) if self.high_first else (o, l, h, c):
            if self.lot is None:
                break
            p = self.lot
            if p["tp_active"]:
                target = self.price(p["price"] * D("1.01"))
                if price >= target:
                    p["tp_active"], p["tp_filled"] = False, True
                    self.close(t, price if before is None else target, p["tp_qty"], "TP1_limit")
                    if self.lot is None:
                        break
            if not p["trail_filled"]:
                if p["stop"] is not None and price <= p["stop"]:
                    p["trail_filled"] = True
                    quantity = min(p["trail_reserved"], p["remaining"])
                    self.close(t, price if before is None else p["stop"], quantity, "trail_stop")
                elif p["continuous_peak"] is None and price >= p["price"] + p["distance"]:
                    p["continuous_peak"] = price
                    p["stop"] = self.price(price - p["distance"])
                elif p["continuous_peak"] is not None and price > p["continuous_peak"]:
                    p["continuous_peak"] = price
                    p["stop"] = self.price(price - p["distance"])
            before = price

    def outcome(self):
        flows = {kind: [] for kind in ("gross", "after_fees", "net")}
        for p in self.trades:
            flows["gross"].append(p["gross"])
            flows["after_fees"].append(p["gross"] - p["fees"])
            flows["net"].append(p["net"])
        a, b, c = [pnl_stats(series) for series in flows.values()]
        closed_funding = sum((p["funding_pnl"] for p in self.trades), D(0))
        paid = sum((p["fees"] for p in self.trades), D(0))
        realized_gross = sum((x["gross"] for x in self.lot["exits"]), D(0)) if self.lot else D(0)
        realized_fees = self.lot["fees"] if self.lot else D(0)
        unsettled_funding = self.funding_flow - closed_funding
        assert b[0] == a[0] - paid and c[0] == b[0] + closed_funding
        assert abs(self.cash - INITIAL - c[0] - realized_gross + realized_fees - unsettled_funding) < D("1e-20")
        return {"trades": len(self.trades), "unsettled": int(self.lot is not None),
                "gross_wins": a[1], "fee_wins": b[1], "net_wins": c[1],
                "gross": a[0], "fees": paid, "after_fees": b[0], "execution": 0,
                "funding": closed_funding, "net": c[0], "gross_dd": a[2], "fee_dd": b[2],
                "net_dd": c[2], "net_dd_pct": c[3], "realized_gross": a[0] + realized_gross,
                "realized_after_fees": b[0] + realized_gross - realized_fees,
                "realized_net": c[0] + realized_gross - realized_fees + unsettled_funding,
                "ledger": self.trades, "terminal": self.lot, "exit_calls": self.exit_calls,
                "events": {"partial exit fill": sum(x["kind"] == "TP1_limit" for p in self.trades for x in p["exits"])},
                "exposed_days": sorted(self.exposed_days)}


def consolidated_paths(market, daily, minute, funding):
    cold, warm = [signals(daily, minute, seed, END) for seed in (START, WARM)]
    outer = signals(daily, minute, WARM - 15 * DAY, END)
    assert [(t, x["enter"], x["raw"]) for t, x in warm.items()] == [(t, x["enter"], x["raw"]) for t, x in outer.items()]
    scopes = {"cold": cold, "warm": warm}
    scenarios = {}
    for seed, orders in scopes.items():
        for reservation in ("tp_first_at_close", "retain_first_resting"):
            for first in (True, False):
                scenarios[(seed, reservation, first, FEE)] = Broker(market, orders, funding, reservation, first, FEE)
                if seed == "cold" and reservation == "tp_first_at_close":
                    scenarios[(seed, reservation, first, D("0.0001"))] = Broker(
                        market, orders, funding, reservation, first, D("0.0001"))
    laststamp, printed = START - MINUTE, 0
    disputed = {}
    group = []
    for row in table(market, "1m"):
        t = int(row[0])
        if t < START or t >= END:
            continue
        assert t == laststamp + MINUTE
        laststamp = t
        group.append(tuple(D(x) for x in row[1:5]))
        if t % (5 * MINUTE) == 4 * MINUTE:
            assert len(group) == 5
            key = t - 4 * MINUTE
            published = minute[key][:4]
            derived = (group[0][0], max(r[1] for r in group), min(r[2] for r in group), group[-1][3])
            if derived != published:
                disputed[key] = {"month_zip_five": published, "derived_minute": derived}
            group = []
        for runner in scenarios.values():
            runner.advance(t, row)
        printed += 1
    assert printed == (END - START) // MINUTE and laststamp == END - MINUTE

    done = {"|".join(map(str, tag)): runner.outcome() for tag, runner in scenarios.items()}
    for tag, result in done.items():
        dt = lambda t: datetime.fromtimestamp(t / 1000, timezone.utc).isoformat()
        print(market, tag, result["gross"], result["net"], [(dt(t["timestamp_ms"]),[(dt(x["timestamp_ms"]), x["kind"]) for x in t["exits"]]) for t in result["ledger"]])
    compact_gates = {seed: {str(t): f for t,f in r.items() if f["raw"]} for seed, r in scopes.items()}
    exposed = set.union(*(r.exposed_days for r in scenarios.values()))
    for stamp, item in disputed.items():
        item["exposed_day"] = stamp // DAY * DAY in exposed
        item["signal_sample"] = stamp % DAY == DAY - 5 * MINUTE
    print(market, "archive disagreements:", disputed)
    return compact_gates, done, disputed


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    args = p.parse_args()
    files = {n: json.loads((ROOT / n).read_bytes()) for n in ("archives5211.json", "minute5211.json")}
    validate_inputs(args.source, files.values())
    dic = {}
    for market in TICKS:
        daily, _, five, mismatches = chart_inputs(market)
        rates = funding_rates(market)
        compact_gates, outcomes, minute_disputes = consolidated_paths(market, daily, five, rates)
        missing = [t for t, f in rates.items() if f[1] is None]
        dic[market] = {"gates": compact_gates, "scenarios": outcomes,
                       "missing_mark_unheld_boundaries": missing, "hourly_mismatches": mismatches, "minute_disputes": minute_disputes}
    (ROOT / "replay5211.json").write_text(json.dumps(dic, indent=2, default=str) + "\n", encoding="utf-8", newline="\n")
