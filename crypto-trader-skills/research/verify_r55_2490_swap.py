"""Verify FMZ's exact order path, causal depth/print fills, and BTC inverse accounting."""

import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from decimal import Decimal
from itertools import accumulate
from pathlib import Path

US = 1_000_000
FACE = Decimal(100)
START = Decimal(1)
TAKER = Decimal(".0005")
MAKER = Decimal(".0002")


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def sha(path):
    with path.open("rb") as io:
        return hashlib.file_digest(io, "sha256").hexdigest()


def close(value, expected, tolerance=1e-12):
    assert math.isclose(float(value), float(expected), abs_tol=tolerance, rel_tol=0), (
        value,
        expected,
    )


def source_decisions(scope):
    start = scope["start"]
    start_trade, end = scope["source_start"], scope["end"]
    data = scope["data"]
    bars = {}
    updated = start
    last_bar = None
    status = None
    expected = []
    now = start_trade
    while now < end:
        while updated <= now:
            for bar in data["trades"][updated - start]:
                assert bar[0] <= updated
                bars[bar[0]] = bar[-1]
            updated += 1
        last = list(bars.values())
        bar_time = max(bars)
        assert len(last) >= 30 and list(bars) == sorted(bars)
        if bar_time != last_bar:
            price = last[-1]
            average10 = sum(last[-10:]) / 10
            average20 = sum(last[-20:]) / 20
            quote = data["quotes"][now - start]
            if status == "buy" and price < average10:
                expected.append((now, "closebuy", quote[2]))
                status = None
            if status == "sell" and price > average10:
                expected.append((now, "closesell", quote[3]))
                status = None
            now += 1
            if now == end:
                break
            if status is None and price > average20:
                expected.append((now, "buy", quote[3]))
                status = "buy"
            if status is None and price < average20:
                expected.append((now, "sell", quote[2]))
                status = "sell"
            last_bar = bar_time
        now += 5
    return expected


def qty(lots):
    return sum(item[1] for item in lots)


def monetary(position, mark, side):
    ratio = 1 if side == "long" else -1
    return sum(
        (ratio * row[1] * FACE * (1 / row[2] - 1 / mark) for row in position),
        start=Decimal(0),
    )


def drawdown(values):
    high = worst = Decimal(0)
    for value in values:
        high = max(high, value)
        worst = max(worst, high - value)
    return worst


def reconcile(scope, book, execution):
    orders = execution["orders"]
    assert [
        (o["time"], o["direction"], o["limit"]) for o in orders
    ] == source_decisions(scope)
    assert not execution.get("issue") and execution["finished_at"] == scope["end"]
    by_order = {o["id"]: o for o in orders}
    assert list(by_order) == list(range(1, len(orders) + 1))
    settled = {i: 0 for i in by_order}
    raw_lots = {"long": deque(), "short": deque()}
    locked = defaultdict(int)
    used_depth = defaultdict(int)
    used_trade = defaultdict(int)
    merged = []
    for o in orders:
        merged.append((o["time"] * US, 1, o["id"], 0))
    for i, f in enumerate(execution["fills"]):
        merged.append((f["time"], 0 if f["kind"] == "maker" else 2, i, 0))
    for i, m in enumerate(execution["marks"]):
        merged.append((m[0] * US, 3, i, 0))
    gross_path = []
    net_path = []
    cash = START
    all_fees = Decimal(0)
    closed_by_order = defaultdict(lambda: [Decimal(0), Decimal(0)])
    closing_ids = []
    account_marks = []
    proof = []
    for _, kind, index, _ in sorted(merged):
        if kind == 3:
            timestamp, _, _, _, mark_price, _ = execution["marks"][index]
            original = scope["data"]["derivative_ticker"][timestamp - scope["start"]]
            assert max(original[:2]) <= timestamp * US and original[2] == mark_price
            # The source marks before the next call at this second, so derive
            # marked equity from the causally ordered book/print events here.
            price = Decimal(str(mark_price))
            value = cash + sum(
                monetary(raw_lots[side], price, side) for side in ("long", "short")
            )
            account_marks.append(value)
            continue
        if kind == 1:
            order = by_order[index]
            assert order["size"] == 100
            opening = order["direction"] in ("buy", "sell")
            exposed = "long" if order["direction"] in ("buy", "closebuy") else "short"
            side = 1 if order["direction"] in ("buy", "closesell") else -1
            assert (opening, side) == (order["opening"], order["side"])
            depth = book["book"][order["time"] - scope["source_start"]]
            assert order["depth"] == depth[1] and order["BBOmatch"] == depth[-1]
            if not opening:
                assert bool(order.get("rejected")) == (
                    qty(raw_lots[exposed]) - locked[exposed] < 100
                )
                if not order.get("rejected"):
                    locked[exposed] += 100
            elif order.get("rejected"):
                owned = sum(
                    lot[1] * FACE / lot[2] for lst in raw_lots.values() for lot in lst
                )
                earliest = order["time"]
                pending = sum(
                    (p["size"] - settled[p["id"]]) * FACE / Decimal(str(p["limit"]))
                    for p in orders
                    if p["time"] < earliest and p["opening"] and not p.get("rejected")
                )
                limit = Decimal(str(order["limit"]))
                assert cash - owned - pending < 100 * FACE / limit * (1 + TAKER)
            continue

        fill = execution["fills"][index]
        order = by_order[fill["id"]]
        amount, price = fill["qty"], Decimal(str(fill["price"]))
        side = fill["side"]
        limit = Decimal(str(order["limit"]))
        assert order["size"] >= settled[fill["id"]] + amount > settled[fill["id"]]
        assert not order.get("rejected")
        assert price <= limit if order["side"] > 0 else price >= limit
        assert side == (
            "long" if order["direction"] in ("buy", "closebuy") else "short"
        )
        fee = amount * FACE / price * (MAKER if kind == 0 else TAKER)
        close(fill["fee"], fee, 1e-15)
        if kind == 0:
            event_id, trade_id, ticks, volume = fill["witness"]
            signed = book["signed"][event_id]
            assert signed[0] == fill["time"] and min(signed[1:3]) > order["time"] * US
            assert signed[3:] == [
                trade_id,
                "sell" if order["side"] > 0 else "buy",
                ticks,
                volume,
            ]
            assert (
                Decimal(ticks) / 10 < limit
                if order["side"] > 0
                else Decimal(ticks) / 10 > limit
            )
            used_trade[event_id] += amount
            assert used_trade[event_id] <= volume
        else:
            observed, exchange_time, px_tick, visible, consumed = fill["witness"]
            assert fill["time"] == order["time"] * US and (
                observed,
                exchange_time,
            ) == tuple(order["depth"])
            depth = book["book"][order["time"] - scope["source_start"]]
            assert [px_tick, visible] in depth[2][1 if order["side"] > 0 else 0]
            assert price == Decimal(px_tick) / 10
            key = (observed, exchange_time, order["side"], px_tick)
            assert consumed == used_depth[key] and amount + consumed <= visible
            used_depth[key] += amount
        settled[fill["id"]] += amount
        cash -= fee
        all_fees += fee
        profit = Decimal(0)
        if order["opening"]:
            raw_lots[side].append([order["id"], amount, price, fee])
        else:
            locked[side] -= amount
            remaining = amount
            closed_cost = fee
            while remaining:
                lot = raw_lots[side][0]
                taken = min(lot[1], remaining)
                piece = (
                    (1 if side == "long" else -1)
                    * taken
                    * FACE
                    * (1 / lot[2] - 1 / price)
                )
                cost = lot[3] * taken / lot[1]
                proof.append(
                    [order["id"], lot[0], taken, piece, cost, fee * taken / amount]
                )
                lot[1] -= taken
                lot[3] -= cost
                if not lot[1]:
                    raw_lots[side].popleft()
                remaining -= taken
                profit += piece
                closed_cost += cost
            cash += profit
            gross_path.append(profit)
            net_path.append(profit - closed_cost)
            if order["id"] not in closed_by_order:
                closing_ids.append(order["id"])
            closed_by_order[order["id"]][0] += profit
            closed_by_order[order["id"]][1] += closed_cost
        close(fill["gross"], profit, 1e-15)
    for left, right in zip(proof, execution["matched"], strict=True):
        assert left[:3] == right[:3]
        for a, b in zip(left[3:], right[3:], strict=True):
            close(a, b, 1e-15)
    assert all(
        settled[i] == o["filled"] and settled[i] + o["left"] == 100
        for i, o in by_order.items()
    )
    for side in ("long", "short"):
        assert qty(raw_lots[side]) == sum(x["qty"] for x in execution["lots"][side])
    close(execution["cash"], cash, 1e-13)
    final_price = Decimal(str(execution["marks"][-1][4]))
    equity = cash + sum(
        monetary(raw_lots[side], final_price, side) for side in ("long", "short")
    )
    close(execution["marks"][-1][1] + execution["marks"][-1][-1], equity, 1e-13)
    gross = sum(gross_path, start=Decimal(0))
    net = sum(net_path, start=Decimal(0))
    costs = gross - net
    net_dd = drawdown(accumulate(net_path))
    unsettled = sum(bool(raw_lots[side]) for side in ("long", "short"))
    gross_wins = sum(v[0] > 0 for v in closed_by_order.values())
    fee_wins = sum(v[0] - v[1] > 0 for v in closed_by_order.values())
    metrics = {
        "gross": gross,
        "fees": costs,
        "after_fees": net,
        "net": net,
        "gross_dd": drawdown(accumulate(gross_path)),
        "fee_dd": net_dd,
        "net_dd": net_dd,
        "net_dd_pct": net_dd / START,
        "gross_wins": gross_wins,
        "fee_wins": fee_wins,
        "net_wins": fee_wins,
        "trades": len(closing_ids),
        "unsettled": unsettled,
        "execution": 0,
        "funding": 0,
    }
    info = {
        "orders": len(orders),
        "partial_or_full_fill_slices": len(execution["fills"]),
        "maker_trade_ids": len(used_trade),
        "accepted_taker_level_keys": len(used_depth),
        "unfilled_or_partially_open_orders": sum(
            o["left"] > 0 and not o.get("rejected") for o in orders
        ),
        "rejections": execution["rejections"],
        "total_paid_btc": all_fees,
        "held_contracts_by_side": {side: qty(lots) for side, lots in raw_lots.items()},
        "marked_net_btc": equity - START,
        "sampled_marked_drawdown_btc": drawdown(
            value - START for value in account_marks
        ),
    }
    return metrics, info


def main(root, output):
    box = root / "sandbox"
    original = box / "round23-2490-okx-swap-cold-start.json.gz"
    micro = box / "2490-microstructure.json.gz"
    first = box / "r55-2490-first.json.gz"
    repeat = box / "r55-2490-repeat.json.gz"
    assert first.read_bytes() == repeat.read_bytes()
    baseline, evidence, receipt = (read(p) for p in (original, micro, first))
    assert sha(original) == receipt["job_sha256"] == evidence["base_sha256"]
    assert sha(micro) == receipt["l2_sha256"]
    assert sha(box / "replay.cjs") == receipt["worker_sha256"]
    assert sha(box / "fmz-wasm-engine.cjs") == receipt["engine_sha256"]
    source = root / "2490.md"
    assert baseline["source"] in source.read_text(encoding="utf-8")
    assert baseline["author"]["args"] == {"Amount": 100}
    hashes = {}
    audits = {}
    rows = []
    for execution in receipt["scopes"]:
        day = execution["day"]
        scope = baseline["scopes"][day]
        archive = evidence["evidence"][day]
        for kind, expected in archive["source_sha256"].items():
            assert sha(root / f"2490-{day}-{kind}.csv.gz") == expected
        assert all(
            not (scope["source_start"] * US <= t < scope["end"] * US)
            for t in scope["proof"]["derivative_ticker"][
                "observed_funding_timestamps_us"
            ]
        )
        metrics, audit = reconcile(scope, archive, execution)
        hashes[day] = archive["source_sha256"]
        audits[day] = {
            **audit,
            "execution_quote_BBO_mismatches": sum(
                not o["BBOmatch"] for o in execution["orders"]
            ),
            "level_snapshots": len(archive["book"]),
            "observed_signed_prints": len(archive["signed"]),
        }
        rows.append(
            {
                "id": 2490,
                "group": "Exact FMZ source / recorded persistent limit scenario",
                "period": f"{day} 02:30–07:30 UTC",
                "market": "OKX BTC-USD-SWAP inverse perpetual",
                "interval": "Original 5m chart, 1s causal venue sampling, signed trade timestamps",
                "exit": "Original MA exits, FIFO matched by closing order",
                "quote_currency": "BTC",
                **metrics,
            }
        )
    isolation = json.loads((box / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in (
        "EACCES",
        "EPERM",
    )
    report = {
        "schema": "Original OKEx BTC/USD swap MA strategy complete sampled lifecycles",
        "coverage": [
            [
                2490,
                "Tested · original dated inverse swap persistent order replay",
                "Two established five-hour historical samples within the authored scope keep all resting orders. Causal L2 capacity, partial execution, strict-through signed print matches, rejected close sizes and inverse BTC fee accounting are verified.",
            ]
        ],
        "results": rows,
        "case_audits": audits,
        "scope": {
            "author": "https://www.fmz.com/strategy/318486",
            "historical_data": "https://docs.tardis.dev/historical-data-details/okex-swap",
            "perpetual_specs": "https://www.okx.com/en-us/help/i-perpetual-swaps",
            "replay": "Two preselected complete five-hour samples within the archived June–September 2021 scope. Source Amount=100 contracts, fixed 100 USD face. Starting collateral 1 BTC, modeled 1x and separate long/short position ledgers.",
            "fills": "Taker admission uses the latest causal archived L2 book, limited by available size and source limit. Partial or nonmarketable remainders persist. Subsequent opposite signed venue prints must trade strictly through the limit and can be allocated only once, using price-time priority among simulated orders. Private historical queue rank and network latency are unobserved. Only modeled 0.05% taker and 0.02% maker fees.",
            "accounting": "Each executed closing order contributes one FIFO reduction even if only partially filled. Marked equity includes any open lots and all paid fees, with one-second sample marks. Funding does not fall within either window.",
        },
        "proof": {k: v for k, v in receipt.items() if k != "scopes"}
        | {
            "raw_market_archives": hashes,
            "pinned_document_sha256": sha(source),
            "stage_sha256": sha(root / "stage-2490.py"),
            "verifier_sha256": sha(Path(__file__)),
            "repeat_receipt_sha256": sha(first),
            "isolation": isolation,
        },
    }
    output.write_bytes(
        (
            json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n"
        ).encode()
    )
    print(sha(output), audits, [(r["trades"], r["net"]) for r in rows], flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
