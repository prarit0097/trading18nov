"""Audit every FMZ Penny Jump decision, recorded fill and fee ledger independently."""

import gzip
import json
import sys
from bisect import bisect_right
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from verify_r45_5094_spot import (
    BTC,
    DENOM,
    check_official,
    close,
    curve,
    get_mark_time,
    relative_pnl,
)

SEED = D(10000)
FEE = D(".001")
LOT = BTC // 100
READ = 200_000


def sha(data):
    return sha256(data).hexdigest()


def levels_at(books, quote_time, when):
    return books[bisect_right(quote_time, when) - 1]


def verify_ledger(run, books, tape):
    quote_time = [q[1] for q in books]
    trade_time = [t[0] for t in tape]
    trade_by_id = {r[3]: r for r in tape}
    fills, realized, trade_witness = [], [], {}
    orders, resting = {}, {}
    cash, held, basis, entry_fee = SEED, 0, None, None
    orders_at, counts = {}, Counter()
    logs = [*run["trace"], *(row for row in run["reads"] if row[0] != "depth")]
    logs.sort(key=lambda row: row[1])
    for kind, when, *data in logs:
        assert run["start"] <= when < run["end"]
        if kind == "wallet":
            spendable = cash - sum(
                D(orders[i][2] * LOT) / DENOM * (1 + FEE)
                for i in resting
                if orders[i][1]
            )
            close(data[0], spendable)
            assert data[1] == held - sum(LOT for i in resting if not orders[i][1])
        elif kind == "orders":
            assert data == [list(resting)]
        elif kind == "profit":
            assert held == 0
            close(data[0], cash - SEED)
        elif kind == "order":
            oid, buy, limit, qty, requested_price, requested_qty = data
            assert oid == len(orders) + 1 and qty == LOT and requested_qty == 0.01
            assert limit == round(requested_price * 100)
            assert cash >= D(limit * qty) / DENOM * (1 + FEE) if buy else held >= qty
            q = levels_at(books, quote_time, when)
            ix = 0 if buy else 2
            best, at_best = q[4][ix : ix + 2]
            marketable = best <= limit if buy else best >= limit
            assert not resting and best > 0
            orders[oid] = (when, buy, limit, qty, marketable)
            orders_at[oid] = {
                "placed_at_us": when,
                "limit_cents": limit,
                "side": "buy" if buy else "sell",
            }
            resting[oid] = True
            if marketable:
                assert at_best >= qty
        elif kind == "cancel":
            (oid,) = data
            start, buy, limit, qty, marketable = orders[oid]
            assert oid in resting and not marketable and start < when
            possible = [
                t
                for t in tape[
                    bisect_right(trade_time, start) : bisect_right(trade_time, when)
                ]
                if t[4] == 1 - buy and (t[5] < limit if buy else t[5] > limit)
            ]
            assert sum(t[6] for t in possible) < qty
            del resting[oid]
            orders_at[oid]["canceled_at_us"] = when
        else:
            assert kind == "fill", (kind, data)
            oid, buy, qty, price, execution, evidence, raw_fee = data
            submitted, side, limit, quantity, marketable = orders[oid]
            assert oid in resting and side == buy and qty == quantity
            del resting[oid]
            assert price <= limit if buy else price >= limit
            if marketable:
                assert execution == "taker" and submitted == when
                q = levels_at(books, quote_time, when)
                assert evidence == q[1:4] + [0] and when - q[1] <= 10_000_000
                ix = 0 if buy else 2
                assert q[4][ix] == price and q[4][ix + 1] >= qty
                orders_at[oid]["book_receive_us"] = q[1]
            else:
                assert execution == "maker" and submitted < when and price == limit
                through = tape[
                    bisect_right(trade_time, submitted) : bisect_right(trade_time, when)
                ]
                witnessed, needed = [], qty
                for t in through:
                    if t[4] != 1 - buy or (t[5] >= limit if buy else t[5] <= limit):
                        continue
                    share = min(t[6], needed)
                    witnessed.append([t[3], share])
                    trade_witness[t[3]] = trade_by_id[t[3]]
                    needed -= share
                    if not needed:
                        break
                assert (
                    witnessed == evidence
                    and not needed
                    and trade_witness[witnessed[-1][0]][0] == when
                )
                orders_at[oid]["signed_ids"] = [i for i, _ in witnessed]
            value, fee = D(qty * price) / DENOM, D(qty * price) / DENOM * FEE
            close(raw_fee, fee)
            if buy:
                assert held == 0 and basis is None
                held, basis, entry_fee = qty, value, fee
                cash -= value + fee
            else:
                assert held == qty and basis is not None
                realized.append((value - basis, fee + entry_fee))
                held, basis, entry_fee = 0, None, None
                cash += value - fee
            assert cash >= 0
            fills.append((when, buy, qty, value, fee))
            counts[execution] += 1
            orders_at[oid].update(
                filled_at_us=when,
                fill_price_cents=price,
                type=execution,
                modeled_fee_USDT=str(fee),
            )
    assert (
        orders.keys() == orders_at.keys()
        and not resting
        and not run["pending"]
        and held == 0 == run["inventory"]
    )
    assert run["lockedBTC"] == 0 and run["lockedCash"] == 0
    close(run["cash"], cash)
    close(run["marked"], cash)
    assert 8 == run["counts"]["Buy"] and 14 == run["counts"]["Sell"]
    assert len(orders) == 22 and len(realized) == 7
    gross = [g for g, _ in realized]
    net = [g - f for g, f in realized]
    fees = sum(f for _, f in realized)
    assert cash == SEED + sum(net)
    assert fees == sum(fill[-1] for fill in fills)
    mark_path = get_mark_time(run["markChanges"], fills, books, 0, SEED)
    marked_dd, marked_pct = curve(SEED, mark_path)
    close(marked_pct, run["markedDrawdownRatio"])
    gross_dd, gross_pct = curve(SEED, relative_pnl(SEED, gross))
    net_dd, net_pct = curve(SEED, relative_pnl(SEED, net))
    row = {
        "id": 5758,
        "name": "Penny Jump",
        "market": "Binance spot BTCUSDT",
        "period": "2019-09-01 01:00–22:00 UTC",
        "group": "Exact FMZ source / historical alternate BTCUSDT",
        "interval": "Recorded book; authored 2s search and 300ms wait; modeled 200ms per API request",
        "exit": "Seven flat-to-flat 0.01 BTC closures through the original target and stop reprice routes.",
        "currency": "USDT",
        "quote_currency": "USDT",
        "currency_decimal_places": 8,
        "starting_equity": SEED,
        "gross": sum(gross),
        "after_fees": sum(net),
        "net": sum(net),
        "fees": fees,
        "funding": 0,
        "execution": 0,
        "gross_dd": gross_dd,
        "gross_dd_pct": gross_pct,
        "fee_dd": net_dd,
        "fee_dd_pct": net_pct,
        "net_dd": net_dd,
        "net_dd_pct": net_pct,
        "marked_dd": marked_dd,
        "marked_dd_pct": marked_pct,
        "gross_wins": sum(v > 0 for v in gross),
        "fee_wins": sum(v > 0 for v in net),
        "net_wins": sum(v > 0 for v in net),
        "trades": len(realized),
        "unsettled": 0,
        "mark_to_market_net": sum(net),
        "remaining_unrealized": 0,
    }
    return row, orders_at, counts, trade_witness, realized


def verify_decisions(run, books):
    quotes = [q[1] for q in books]
    moments = [*run["reads"], *[x for x in run["trace"] if x[0] != "fill"]]
    moments.sort(key=lambda x: x[1])
    pos, now = 0, run["start"]
    successes = failures = 0
    checks = Counter()

    class Cutoff(Exception):
        pass

    def step(name, wait=READ):
        nonlocal pos, now
        now += wait
        if now >= run["end"]:
            assert pos == len(moments)
            raise Cutoff
        kind, t, *data = moments[pos]
        assert (kind, t) == (name, now), (pos, kind, t, name, now)
        pos += 1
        checks[kind] += 1
        return data

    def depth(wait=READ):
        seen, ask, bid = step("depth", wait)
        q = levels_at(books, quotes, now)
        assert q[1] == seen and q[4][0] == ask and q[4][2] == bid
        return q[4]

    def cancel_all():
        while ids := step("orders")[0]:
            for i in ids:
                assert step("cancel") == [i]
            nonlocal_sleep(2_000_000)

    def nonlocal_sleep(interval):
        nonlocal now
        now += interval
        if now >= run["end"]:
            assert pos == len(moments)
            raise Cutoff

    def submit(buy, cents):
        oid, side, px, qty, _, _ = step("order")
        assert side == buy and px == cents and qty == LOT
        return oid

    try:
        cancel_all()
        assert step("wallet") == [10000, 0]
        while True:
            book = depth(2_000_000 + READ)
            ask = next((p for p, q in zip(book[0::4], book[1::4]) if q >= LOT), None)
            elephant = None
            if ask:
                for index, (p, q) in enumerate(zip(book[2::4], book[3::4])):
                    if not index or not p or not q:
                        continue
                    if ask / 100 - p / 100 > 0.2:
                        break
                    if q >= 10 * BTC:
                        elephant = p
                        break
            if elephant is None:
                continue
            entry = submit(1, elephant + 10)
            placed = now
            while ids := step("orders", 300_000 + READ)[0]:
                assert ids == [entry]
                if now - placed > 5_000_000:
                    assert step("cancel") == [entry]
            _, held = step("wallet")
            if held < BTC // 1000:
                assert held == 0
                failures += 1
                continue
            assert held == LOT
            submit(0, elephant + 50)
            success = True
            while True:
                book = depth()
                if book[2] / 100 <= elephant / 100 - 0.1:
                    success = False
                    cancel_all()
                    _, held = step("wallet")
                    if held < BTC // 1000:
                        assert held == 0
                        break
                    assert held == LOT
                    submit(0, book[2])
                if not step("orders")[0]:
                    break
                nonlocal_sleep(300_000)
            successes += success
            failures += not success
            assert step("wallet")[1] == 0
            step("profit", 0)
    except Cutoff:
        pass
    assert run["counter"] == {"i": successes + failures, "w": successes, "f": failures}
    assert set(checks) == {"wallet", "profit", "orders", "order", "cancel", "depth"}
    assert run["counts"]["GetDepth"] - checks["depth"] in (0, 1)
    return {
        "source_result_counters": run["counter"],
        "verified_decisions": dict(checks),
        "total_market_checks": checks["depth"],
    }


def main(root, output):
    archived = root / "round45-5094-input.json.gz"
    src = root / "r53-penny-input.json"
    first = (root / "r53-penny-first.json.gz").read_bytes()
    repeat = (root / "r53-penny-repeat.json.gz").read_bytes()
    assert first == repeat
    history = json.loads(gzip.decompress(archived.read_bytes()))
    payload, receipt = json.loads(src.read_bytes()), json.loads(gzip.decompress(first))
    doc, run = payload["5758"], receipt["result"]
    assert (
        receipt["recorded_sha256"]
        == payload["tape_sha256"]
        == sha(archived.read_bytes())
    )
    assert (
        receipt["source_sha256"] == sha(doc["source"].encode()) == doc["source_sha256"]
    )
    assert receipt["input_sha256"] == sha(src.read_bytes())
    assert receipt["worker_sha256"] == sha(
        (root / "replay_penny_5758.cjs").read_bytes()
    )
    assert receipt["engine_sha256"] == sha((root / "fmz-wasm-engine.cjs").read_bytes())
    assert run["start"] == 1567299600000000 and run["end"] == 1567375200000000
    audit = verify_decisions(run, history["book"])
    row, orders, fill_counts, tape, realized = verify_ledger(
        run, history["book"], history["tape"]
    )
    row["source"] = doc["publisher_url"]
    isolation = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in (
        "EACCES",
        "EPERM",
    )
    result = {
        "schema": "FMZ native recorded-depth alternate BTC spot replay",
        "coverage": [
            [
                5758,
                "Tested · recorded alternate Binance spot",
                "Exact authored Penny Jump JavaScript and publisher defaults ran on independent Binance spot BTCUSDT depth and signed trades. Seven roundtrips, zero after-fee wins. Original 2014 venue and quote replay remain outside this scope.",
            ]
        ],
        "results": [row],
        "source": {k: v for k, v in doc.items() if k != "source"},
        "scope": {
            "instrument": "Alternative Binance BTCUSDT historical replay. Source is venue-neutral and presets only numeric quote-unit distances; the author names yuan on the distance label and uses dollar examples in the explanatory narrative. No specific original 2014 venue, dates or currency setting was provided.",
            "fill_model": "Latest observed recorded book for marketable orders. Resting orders fill only upon full order size witnessed by strictly through-limit aggressor volume. 0.10% quote fees each side. No historical queue position, tape impact, or implication for 2014 performance.",
            "rationale": "Shared fixed historical depth day used for #929, #1527 and #1850. Public defaults unchanged. Starting wallet 10,000 USDT and zero BTC. 10 BTC depth wall keeps this BTC-only.",
        },
        "input_market_downloads": history["data"],
        "audit": {
            **audit,
            "maker_fills": fill_counts["maker"],
            "taker_fills": fill_counts["taker"],
            "orders_by_id": orders,
            "realized_gross_fee_pairs": [[str(x), str(y)] for x, y in realized],
            "binance_signed_prints": check_official(tape),
        },
        "proof": {
            **{k: v for k, v in receipt.items() if k != "result"},
            "identical_first_repeat_sha256": sha(first),
            "sandbox": isolation,
            "stage_sha256": sha((root / "stage_5758_penny.py").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
        },
    }
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        sha(output.read_bytes()),
        row["trades"],
        row["gross"],
        row["fees"],
        row["net"],
        row["gross_wins"],
        row["net_wins"],
        row["net_dd"],
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[2:]))
