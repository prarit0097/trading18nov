"""Verify exact FMZ rebalancer lifecycle, allocator state, and independent FIFO ledger."""
from bisect import bisect_left, bisect_right
from collections import defaultdict, deque
from decimal import Decimal as D
from math import ceil
from pathlib import Path
import gzip
import json
import sys

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from fmz_native_round20_880_capture import sha
from verify_r45_5094_spot import BTC, DENOM, ZERO, check_official, close, curve, get_mark_time, relative_pnl

CASH = D(10000)
FEE = D(".001")
STEP = 200_000


def liquidity(active):
    return sum((D(o[1] * o[2]) / DENOM * (1 + FEE) for o in active.values() if o[0]), ZERO)


def checked_orders(case, tape, books, seed_qty, selected):
    pending, archive, executed, seen = {}, {}, [], set()
    cash, held = CASH, seed_qty
    fills, allocated = [], defaultdict(int)
    executions = iter(case["trace"])
    item = next(executions, None)
    book_clock = [r[1] for r in books]
    for observed, now, *values in case["reads"] + [["end", case["end"]]]:
        while item and item[1] <= now:
            kind, at, order_id, *rest = item
            assert case["start"] < at < case["end"]
            if kind == "order":
                buy, price, size, raw_limit, raw_quantity = rest
                assert order_id == len(archive) + 1
                assert price == round(raw_limit * 100) and size == round(raw_quantity * BTC / 1000) * 1000
                assert D(price * size) / DENOM >= 5 and size > 0
                archive[order_id] = (buy, price, size, at, raw_limit, raw_quantity)
                pending[order_id] = (buy, price, size)
                executed.append((kind, at, order_id))
            elif kind == "cancel":
                assert archive[order_id][3] < at
                del pending[order_id]
                executed.append((kind, at, order_id))
            else:
                assert kind == "fill"
                side, size, price, fill_type, proof, charged = rest
                assert fill_type == "maker"
                assert pending.pop(order_id) == (side, price, size)
                placed = archive[order_id][3]
                assert sum(amount for _, amount in proof) == size
                assert max(tape[k][0] for k, _ in proof) == at
                for k, amount in proof:
                    raw = tape[k]
                    assert placed < raw[0] <= at and raw[0] == max(raw[1], raw[2])
                    assert raw[4] == 1 - side and (raw[5] < price if side else raw[5] > price)
                    allocated[k] += amount
                    assert 0 < amount <= allocated[k] <= raw[6]
                    seen.add(k)
                value = D(size * price) / DENOM
                fee = value * FEE
                close(charged, fee)
                fills.append((at, side, size, value, fee))
                cash += (value if not side else -value) - fee
                held += size if side else -size
                assert cash >= 0 and held >= 0
            item = next(executions, None)
        if observed == "wallet":
            close(values[0], cash - liquidity(pending))
            assert values[1] == held - sum(v[2] for v in pending.values() if not v[0])
        elif observed == "depth":
            row = books[bisect_right(book_clock, now) - 1]
            assert values == [row[1], row[4][0], row[4][2]]
        elif observed == "orders":
            assert values == [list(pending)]
    assert item is None and set(pending) == set(case["pending"])
    assert held == case["inventory"] + case["lockedBTC"]
    close(cash, D(str(case["cash"])) + D(str(case["lockedCash"])))
    assert seen <= selected
    return archive, executed, fills, pending, cash, held, len(seen)


def decide(case, settings, archive, actions):
    data = case["reads"]
    starts = [i for i, row in enumerate(data) if row[0] == "tick"]
    assert [r[0] for r in data[:starts[0]]] == ["wallet", "wallet", "depth", "wallet", "depth", "orders"]
    action_times = [a[1] for a in actions]
    counted, rotations, live_blocks = 0, 0, 0
    distance = settings["SPREAD"] / 100
    for i, stop in zip(starts, starts[1:] + [len(data)], strict=True):
        tick_time = data[i][1]
        next_tick = data[stop][1] if stop < len(data) else case["end"]
        active = actions[bisect_right(action_times, tick_time):bisect_left(action_times, next_tick)]
        reads = data[i + 1:stop]
        if len(reads) < 3:
            assert stop == len(data) and not active
            continue
        wallet, quote, orders = reads[:3]
        assert [r[0] for r in (wallet, quote, orders)] == ["wallet", "depth", "orders"]
        open_ids = orders[-1]
        assert len(open_ids) <= 2
        ask, bid = quote[-2] / 100, quote[-1] / 100
        if len(open_ids) == 2:
            assert not active and len(reads) == 3
            live_blocks += 1
            continue
        if open_ids:
            order = open_ids[0]
            buy, price, _, _, _, _ = archive[order]
            if (price / 100 / (1 - distance) > bid if buy else price / 100 / (1 + distance) < ask):
                assert not active and len(reads) == 3
                live_blocks += 1
                continue
            assert active[0][0] == "cancel" and active[0][2] == order
            active = active[1:]
            assert [r[0] for r in reads[3:]] == ["wallet", "depth", "orders"]
            wallet = reads[3]
            rotations += 1
        else:
            assert len(reads) == 3
        assert all(x[0] == "order" for x in active)
        balance = wallet[2]
        coins = wallet[3] / BTC
        buy_weight = ask * (1 + distance)
        sell_weight = bid * (1 - distance)
        expected = []
        for side, weighted in ((0, buy_weight), (1, sell_weight)):
            difference = balance - coins * weighted if side else coins * weighted - balance
            quantity = difference / 2 / weighted
            if quantity > settings["AMOUNT_MINIMUM"]:
                step = settings["AMOUNT_INCREMENT"]
                expected.append((side, weighted, round(ceil(quantity / step) * step, 8)))
        assert len(active) == len(expected)
        for (_, posted, key), (direction, requested, size) in zip(active, expected, strict=True):
            sent_side, _, _, when, intent, amount = archive[key]
            assert sent_side == direction and posted == when
            close(requested, intent)
            close(size, amount)
            counted += 1
        extra = 0 if stop == len(data) else next_tick - tick_time
        assert not extra or extra >= settings["DELAY"] * 1_000_000 + 3 * STEP
    assert counted == len(archive)
    assert case["counts"].get("CancelOrder", 0) == rotations
    return {"source_ticks": len(starts), "resting_order_blocks": live_blocks,
            "cancel_and_requote_cycles": rotations}


def funds(case, book, fills, unsettled, cash, held, seed_qty):
    bid = book[bisect_right([b[1] for b in book], case["start"]) - 1][4][2]
    assert bid == case["startMark"]
    start_basis = D(seed_qty * bid) / DENOM
    starting = CASH + start_basis
    close(case["initial"], starting)
    lots, closes = deque([(seed_qty, start_basis, ZERO)]), []
    for _, buy, qty, value, fee in fills:
        if buy:
            lots.append((qty, value, fee))
        else:
            remaining = qty
            gross, costs = value, fee
            while remaining:
                lot, basis, entry_fee = lots.popleft()
                part = min(lot, remaining)
                portion = D(part) / lot
                gross -= basis * portion
                costs += entry_fee * portion
                if part < lot:
                    lots.appendleft((lot - part, basis * (1 - portion), entry_fee * (1 - portion)))
                remaining -= part
            closes.append((gross, costs))
    assert held == sum(x[0] for x in lots)
    terminal = cash + D(held * case["bidCents"]) / DENOM
    close(case["marked"], terminal)
    assert case["bidCents"] == book[-1][4][2]
    net_path = [gross - fee for gross, fee in closes]
    gross_path = [gross for gross, _ in closes]
    gross, fees, net = sum(gross_path), sum(fee for _, fee in closes), sum(net_path)
    all_fees = sum(fill[-1] for fill in fills)
    unsold_basis = sum(lot[1] for lot in lots)
    unsold_fees = sum(lot[2] for lot in lots)
    unrealized = D(held * case["bidCents"]) / DENOM - unsold_basis
    close(all_fees, fees + unsold_fees)
    close(net + unrealized - unsold_fees, terminal - starting)
    marks = get_mark_time(case["markChanges"], fills, book, seed_qty, CASH)
    marked_dd, marked_pct = curve(starting, marks)
    close(marked_pct, case["markedDrawdownRatio"])
    gd, gp = curve(starting, relative_pnl(starting, gross_path))
    nd, np = curve(starting, relative_pnl(starting, net_path))
    assert not unsettled or all(o[2] > 0 for o in unsettled.values())
    return {"id": 1527, "name": "Rebalance With MarketMake", "market": "Binance spot BTCUSDT",
            "period": "2019-09-01 01:00–22:00 UTC", "group": "Recorded depth / " + case["style"]["name"],
            "interval": "5s decision loop plus 200ms API latency with recorded quotes and signed prints",
            "exit": "FIFO reductions of BTC including valued starting inventory. Terminal BTC marked at recorded bid.",
            "currency": "USDT", "quote_currency": "USDT", "currency_decimal_places": 8, "starting_equity": starting,
            "gross": gross, "fees": fees, "after_fees": net, "net": net, "funding": 0, "execution": 0,
            "gross_dd": gd, "gross_dd_pct": gp, "fee_dd": nd, "fee_dd_pct": np, "net_dd": nd, "net_dd_pct": np,
            "gross_wins": sum(x > 0 for x in gross_path), "fee_wins": sum(x > 0 for x in net_path),
            "net_wins": sum(x > 0 for x in net_path), "trades": len(closes), "unsettled": int(held > 0),
            "remaining_unrealized": unrealized, "mark_to_market_net": terminal - starting, "marked_dd": marked_dd,
            "marked_dd_pct": marked_pct, "all_fees": all_fees}


def main(root, output):
    first, repeat, payload, recorded = [
        (root / n).read_bytes() for n in ("r52-rebalance-first.json.gz", "r52-rebalance-repeat.json.gz",
                                         "r52-rebalance-input.json", "round45-5094-input.json.gz")]
    assert first == repeat
    case_data, spec, data = json.loads(gzip.decompress(first)), json.loads(payload), json.loads(gzip.decompress(recorded))
    assert case_data["recorded_sha256"] == spec["tape_sha256"] == sha(recorded)
    assert case_data["input_sha256"] == sha(payload)
    assert case_data["worker_sha256"] == sha((root / "replay_marketmake.cjs").read_bytes())
    assert case_data["identical_full_replay_for_ids"] == [1527, 1526]
    a, b = spec["1527"], spec["1526"]
    assert a["body_sha256"] == b["body_sha256"]
    assert a["parameters"] == b["parameters"]
    assert all(sha(d["source"].encode()) == d["source_sha256"] for d in (a, b))
    ids = {k for run in case_data["results"] for r in run["trace"] if r[0] == "fill" for k, _ in r[-2]}
    tape = {r[3]: r for r in data["tape"] if r[3] in ids}
    assert set(tape) == ids
    witnesses = check_official(tape)
    rows, lifecycles = [], []
    for run in case_data["results"]:
        seed_qty = round(run["style"]["base"] * BTC)
        archive, actions, fills, unsettled, cash, held, validated = checked_orders(run, tape, data["book"], seed_qty, ids)
        reasons = decide(run, a["parameters"], archive, actions)
        metrics = funds(run, data["book"], fills, unsettled, cash, held, seed_qty)
        metrics["source"] = a["url"]
        rows.append(metrics)
        lifecycles.append({"starting_BTC": run["style"]["base"], "orders": len(archive), "fills": len(fills),
                           "verified_signed_trade_ids": validated, "cancellations": run["counts"].get("CancelOrder", 0),
                           "final_USDT_cash": str(cash), "ending_BTC": str(D(held) / BTC), **reasons})
    assert [r["trades"] for r in rows] == [7, 7, 0]
    isolation = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in ("EACCES", "EPERM")
    result = {"schema": "Exact FMZ spot rebalance source and duplicate equivalence",
              "coverage": [[1527, "Tested · recorded BTC spot rebalance", "Both archived sources executed unchanged. Recorded depth, signed trade quantities and fee ledgers independently verify three published-default starting wallet scopes."],
                           [1526, "Excluded · exact executable duplicate of #1527", "Later FMZ publication shares identical executable body and authorized defaults. All three native-hosted replay traces and results match the earlier original. See #1527 performance rows."]],
              "results": rows, "decision_and_account_audit": lifecycles,
              "source_equivalence": {id: {k: v for k, v in spec[id].items() if k != "source"} for id in ("1527", "1526")},
              "scope": {"calendar": "Source has no venue, wallet or calendar defaults. Three independent BTCUSDT historical scenarios each start with 10,000 USDT and an explicit BTC seed. Same signed tape and depth as #929.",
                        "fees_and_fills": "0.10% quote-equivalent fee per side. Recorded depth determines source price and state. Resting orders match strictly through-limit signed trades using sufficient available observed print volume. Actual queue position and counterfactual fills remain unknown.",
                        "accounting": "FIFO initial inventory valued at the opening recorded bid. Each sell reduces the FIFO ledger once. Marked P&L includes remaining starting and acquired inventory and its costs. Balanced case has no win-rate denominator."},
              "official_trade_witness": witnesses,
              "proof": {**{k: v for k, v in case_data.items() if k != "results"},
                        "first_and_repeat_receipt_sha256": sha(first),
                        "stage_sha256": sha((root / "stage_marketmake.py").read_bytes()),
                        "verifier_sha256": sha(Path(__file__).read_bytes()), "sandbox": isolation}}
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8", newline="\n")
    print("Report SHA", sha(output.read_bytes()), [(x["trades"], x["gross"], x["fees"], x["net"], x["marked_dd_pct"]) for x in rows])


if __name__ == "__main__":
    main(*map(Path, sys.argv[2:]))
