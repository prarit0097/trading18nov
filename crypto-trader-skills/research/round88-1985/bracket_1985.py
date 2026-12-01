from decimal import Decimal as D
from pathlib import Path
import json

from probe_1985 import MINUTE, FIVE, START, END, bars

ROOT = Path(__file__).resolve().parent
QTY = D(1)
FEE = D("0.0001")
CAPITAL = D("50000")


def replay(market, rows, lane, both_policy):
    minute = bars(market, "1m")
    point = D("0.1" if market == "BTCUSDT" else "0.01")
    pending = {v["time"] + FIVE: v[lane]["entry"] for v in rows if v[lane]["entry"] and v["time"] + FIVE < END}
    open_lot, trades, orders, ambiguous, traces = None, [], [], [], []

    def close_lot(stamp, price, reason):
        nonlocal open_lot
        assert open_lot is not None
        trades.append({**open_lot, "exit_time": stamp, "exit_price": price, "exit_basis": reason,
            "gross": QTY * open_lot["side"] * (price - open_lot["entry_price"]),
            "fees": QTY * FEE * (price + open_lot["entry_price"])})
        orders.append((stamp, QTY, price, reason))
        open_lot = None

    def queue_open(stamp, price, sign):
        nonlocal open_lot
        assert open_lot is None
        open_lot = {"side": sign, "entry_time": stamp, "entry_price": price,
            "stop": price - sign * point * 400, "target": price + sign * point * 500}
        orders.append((stamp, QTY, price, "entry"))

    for stamp in range(START, END, MINUTE):
        o, h, l, c, _ = minute[stamp]
        signal = pending.get(stamp, 0)
        if open_lot:
            sd, stop, target = (open_lot[x] for x in ("side", "stop", "target"))
            if sd * (o - stop) <= 0:
                close_lot(stamp, o, "stop_gap_open")
            elif sd * (o - target) >= 0:
                close_lot(stamp, target, "target_no_gap_improvement")
        if signal and (not open_lot or open_lot["side"] != signal):
            if open_lot:
                close_lot(stamp, o, "reversal_market_open")
            queue_open(stamp, o, signal)
        if open_lot:
            sd, stop, target = (open_lot[x] for x in ("side", "stop", "target"))
            stop_crossed = l <= stop if sd == 1 else h >= stop
            target_crossed = h >= target if sd == 1 else l <= target
            if stop_crossed and target_crossed:
                ambiguous.append({"time": stamp, "open": o, "high": h, "low": l,
                    "position_side": sd, "stop": stop, "target": target})
            if stop_crossed and (not target_crossed or both_policy == "stop_first"):
                close_lot(stamp, stop, "stop_intraminute")
            elif target_crossed:
                close_lot(stamp, target, "target_intraminute")
        closing = CAPITAL + sum((x["gross"] - x["fees"] for x in trades), D(0))
        if open_lot:
            basis = open_lot["entry_price"]
            closing += open_lot["side"] * (c - basis) * QTY - basis * QTY * FEE
        traces.append((stamp, closing))

    gross = sum((l["gross"] for l in trades), D(0))
    entry_amount = sum((v[1] * v[2] for v in orders if v[3] == "entry"), D(0))
    close_amount = sum((v[1] * v[2] for v in orders if v[3] != "entry"), D(0))
    closed_fee = sum((l["fees"] for l in trades), D(0))
    gross_accounting = sum((l["side"] * (l["exit_price"] - l["entry_price"]) for l in trades), D(0))
    assert gross_accounting == gross
    assert closed_fee + (QTY * FEE * open_lot["entry_price"] if open_lot else 0) == FEE * (entry_amount + close_amount)
    peak, dd = CAPITAL, D(0)
    for _, eq in traces:
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak)
    return {"closed_lots": len(trades), "modeled_orders": len(orders), "gross_usdt": gross,
        "fee_usdt_closed_lots": closed_fee, "after_fee_usdt_without_funding": gross - closed_fee,
        "closed_gross_wins": sum(x["gross"] > 0 for x in trades), "ending_open": open_lot,
        "double_touch": ambiguous, "one_minute_marked_drawdown_ratio": dd,
        "trade_open_close_witnesses": trades, "close_rules": {k: sum(r["exit_basis"] == k for r in trades)
            for k in sorted(set(r["exit_basis"] for r in trades))}}


def combine(paths):
    return {
        market: {lane: {policy: replay(market, rows, lane, policy) for policy in ("stop_first", "target_first")}
            for lane in ("developing", "confirmed", "projected")}
        for market, rows in paths.items()
    }


if __name__ == "__main__":
    paths = json.loads((ROOT / "paths1985.json").read_bytes())
    result = combine(paths)
    data = (json.dumps(result, separators=(",", ":"), default=str) + "\n").encode()
    (ROOT / "bracket1985.json").write_bytes(data)
    for m,a in result.items():
        for lane, policies in a.items():
            for variant, r in policies.items():
                print(m, lane, variant, {k: r[k] for k in ("closed_lots", "modeled_orders", "gross_usdt", "after_fee_usdt_without_funding", "ending_open")}, len(r["double_touch"]))
