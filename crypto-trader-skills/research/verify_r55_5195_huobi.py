"""Verify archived FMZ grid cycles against Huobi depth, signed trades and quote costs."""

import gzip
import json
import sys
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import verify_r45_5094_spot as spot

BTC, DENOM = spot.BTC, spot.DENOM
START_CASH = D(50_000)
START_BASE = 3 * BTC
ORDER_SIZE = BTC // 10
FEE = D(".001")


def sha(data):
    return sha256(data).hexdigest()


def raw_witness(path, lookup, data):
    raw = path.read_bytes()
    assert sha(raw) == data["sha256"] and len(raw) == data["bytes"]
    found = set()
    with gzip.open(path, "rb") as csv:
        assert csv.readline().strip().split(b",") == [
            b"exchange",
            b"symbol",
            b"timestamp",
            b"local_timestamp",
            b"id",
            b"side",
            b"price",
            b"amount",
        ]
        for row in csv:
            exchange, symbol, venue, local, raw_id, side, px, qty = row.rstrip().split(
                b","
            )
            key = raw_id.decode()
            if key not in lookup:
                continue
            trade = lookup[key]
            assert (exchange, symbol) == (b"huobi", b"BTCUSDT") and key not in found
            venue, local = int(venue), int(local)
            price = int(D(px.decode()) * 100)
            size = int(D(qty.decode()) * BTC)
            assert trade == [
                max(venue, local),
                venue,
                local,
                key,
                int(side == b"buy"),
                price,
                size,
            ]
            found.add(key)
    assert found == lookup.keys()
    return {
        **data,
        "distinct_witness_ids": len(found),
        "fields": [
            "symbol",
            "side",
            "raw id",
            "price",
            "quantity",
            "exchange and local times",
        ],
    }


def verify_mark_path(path, fills, books, initial_qty, initial_cash):
    cash, quantity = initial_cash, initial_qty
    positions = [q[1] for q in books]
    index = 0
    checked = []

    def settle(fill):
        nonlocal cash, quantity
        _, buy, qty, value, fee = fill
        cash += (value if not buy else -value) - fee
        quantity += qty if buy else -qty

    for when, rows in groupby(path, key=lambda q: q[0]):
        while index < len(fills) and fills[index][0] < when:
            settle(fills[index])
            index += 1
        bid = books[bisect_right(positions, when) - 1][4][2]
        states = [cash + D(quantity * bid) / DENOM]
        while index < len(fills) and fills[index][0] == when:
            settle(fills[index])
            index += 1
            states.append(cash + D(quantity * bid) / DENOM)
        state = 0
        for _, quoted, amount in rows:
            assert quoted == bid
            for k in range(state, len(states)):
                if abs(states[k] - D(str(amount))) <= D(".000001"):
                    state = k
                    checked.append(states[k])
                    break
            else:
                raise AssertionError((when, amount, states))
    assert index == len(fills)
    return checked


def audit_reads(run, books, tape):
    book_time = [q[1] for q in books]
    trade_time = [q[0] for q in tape]
    fills = defaultdict(list)
    orders = {}
    for q in run["trace"]:
        if q[0] == "order":
            assert q[5] == ORDER_SIZE
            orders[q[2]] = q
        if q[0] == "fill":
            fills[q[2]].append(q)
    for q in run["reads"]:
        if q[0] == "ticker":
            _, when, seen, ask, bid, last = q
            book = books[bisect_right(book_time, when) - 1]
            trade = tape[bisect_right(trade_time, when) - 1]
            assert (
                seen == book[1]
                and (ask, bid) == (book[4][0], book[4][2])
                and last == trade[5]
            )
        if q[0] == "order-check":
            _, when, oid, status, amount = q
            assert orders[oid][1] < when
            matched = sum(t[4] for t in fills[oid] if t[1] <= when)
            assert amount == matched and status == int(matched == ORDER_SIZE)
    return orders, fills


def cycle_ledger(run, orders, fills):
    buy_first = run["style"]["direction"] == 0
    ticker = next(q for q in run["reads"] if q[0] == "ticker")
    start_cents = ticker[4] - 100 if buy_first else ticker[3] + 100
    levels = {start_cents + i * (-100 if buy_first else 100) for i in range(10)}
    assert run["group"] == [[run["start"] + 200_000, 1]]
    source_metadata = run["metadata"]
    assert len(source_metadata) == len(orders) and all(
        q[0] in {"order", "fill"} for q in run["trace"]
    )
    latest_open = {}
    latest_cover = {}
    completed = []
    for when, oid, buy, px, amount, args in source_metadata:
        original = orders[oid]
        assert original[1:5] == [when, oid, buy, round(px * 100)] and amount == 0.1
        if args:
            event, ref, qty_label, qty = args
            assert (
                event == ("完成买单:" if buy_first else "完成卖单:")
                and qty_label == "量:"
                and qty == 0.1
            )
            grid = round(ref * 100)
            assert grid in levels and bool(buy) != buy_first
            assert original[4] == grid + (200 if buy_first else -200)
            assert grid not in latest_cover and grid in latest_open
            entry = latest_open[grid]
            assert (
                sum(v[4] for v in fills[entry]) == ORDER_SIZE
                and max(v[1] for v in fills[entry]) < when
            )
            latest_cover[grid] = oid
            remaining = sum(v[4] for v in fills[oid])
            if remaining == ORDER_SIZE:
                value_in = sum(D(v[4] * v[5]) / DENOM for v in fills[entry])
                value_out = sum(D(v[4] * v[5]) / DENOM for v in fills[oid])
                gross = (value_out - value_in) if buy_first else (value_in - value_out)
                fees = (value_in + value_out) * FEE
                completed.append(
                    (max(v[1] for v in fills[oid]), gross, fees, entry, oid)
                )
        else:
            grid = original[4]
            assert bool(buy) == buy_first and grid in levels
            if grid in latest_open:
                prior = latest_cover.pop(grid)
                assert (
                    sum(v[4] for v in fills[prior]) == ORDER_SIZE
                    and max(v[1] for v in fills[prior]) < when
                )
            latest_open[grid] = oid
    fill_order = {q[2]: i for i, q in enumerate(run["trace"]) if q[0] == "fill"}
    completed.sort(key=lambda row: fill_order[row[4]])
    assert set(latest_open) == levels
    assert all(0 <= sum(q[4] for q in fills[oid]) <= ORDER_SIZE for oid in orders)
    assert set(run["pending"]) == {
        i for i in orders if sum(v[4] for v in fills[i]) < ORDER_SIZE
    }
    unmatched = [
        (o, latest_cover.get(grid))
        for grid, o in latest_open.items()
        if sum(v[4] for v in fills[o]) > 0
        and sum(v[4] for v in fills[latest_cover.get(grid)]) < ORDER_SIZE
    ]
    return completed, unmatched


def main(root, out):
    raw = (root / "r54-5195-huobi-input.json.gz").read_bytes()
    first = (root / "r54-5195-first.json.gz").read_bytes()
    repeat = (root / "r54-5195-repeat.json.gz").read_bytes()
    assert first == repeat
    doc, receipt = json.loads(gzip.decompress(raw)), json.loads(gzip.decompress(first))
    assert receipt["input_sha256"] == sha(raw)
    assert (
        doc["source_sha256"] == sha(doc["source"].encode()) == receipt["source_sha256"]
    )
    assert receipt["worker_sha256"] == sha(
        (root / "replay_5195_huobi.cjs").read_bytes()
    )
    assert receipt["engine_sha256"] == sha((root / "fmz-wasm-engine.cjs").read_bytes())
    assert doc["annotated_publisher_sha256"] == sha(
        (root / "annotated-5195.capture").read_bytes()
    )
    book_path = root / "r54-5195-huobi-book_snapshot_25.csv.gz"
    assert sha(book_path.read_bytes()) == doc["data"]["depth"]["sha256"]
    assert (
        len(doc["book"]) == doc["data"]["depth"]["rows"]
        and len(doc["tape"]) == doc["data"]["trades"]["rows"]
    )
    ids = {
        v[0]
        for run in receipt["results"]
        for r in run["trace"]
        if r[0] == "fill" and r[6] == "maker"
        for v in r[7]
    }
    tape = {t[3]: t for t in doc["tape"] if t[3] in ids}
    assert tape.keys() == ids
    official = raw_witness(
        root / "r54-5195-huobi-trades.csv.gz", tape, doc["data"]["trades"]
    )
    spot.INITIAL_BTC = START_BASE
    spot.INITIAL_CASH = START_CASH
    spot.get_mark_time = verify_mark_path
    rows = []
    audits = []
    for run in receipt["results"]:
        books = doc["book"]
        ix = bisect_right([q[1] for q in books], run["start"]) - 1
        clipped = books[ix:]
        expected = {**run, "first_book_us": clipped[0][1]}
        portfolio, audit = spot.audit(
            expected, {"book": clipped, "source_url": doc["original_url"]}, tape
        )
        orders, fills = audit_reads(run, books, doc["tape"])
        pairs, open_grid = cycle_ledger(run, orders, fills)
        gross = [row[1] for row in pairs]
        fees = [row[2] for row in pairs]
        net = [a - b for a, b in zip(gross, fees, strict=True)]
        gross_dd, gross_pct = spot.curve(
            portfolio["starting_equity"],
            spot.relative_pnl(portfolio["starting_equity"], gross),
        )
        net_dd, net_pct = spot.curve(
            portfolio["starting_equity"],
            spot.relative_pnl(portfolio["starting_equity"], net),
        )
        assert sum(fees) <= portfolio["filled_all_fees"]
        metric = {
            **portfolio,
            "id": 5195,
            "name": "One-sided grid trading",
            "market": "Huobi spot BTCUSDT",
            "period": "2021-09-01 00:05–24:00 UTC",
            "group": "Exact archived FMZ source / " + run["style"]["name"],
            "interval": "2s source scan, 200ms request latency, selected recorded book and signed trades",
            "exit": "Paired original entry + labeled cover fills. Principal seed BTC only affects marked portfolio equity.",
            "gross": sum(gross),
            "fees": sum(fees),
            "net": sum(net),
            "after_fees": sum(net),
            "gross_dd": gross_dd,
            "gross_dd_pct": gross_pct,
            "net_dd": net_dd,
            "net_dd_pct": net_pct,
            "fee_dd": net_dd,
            "fee_dd_pct": net_pct,
            "gross_wins": sum(x > 0 for x in gross),
            "fee_wins": sum(x > 0 for x in net),
            "net_wins": sum(x > 0 for x in net),
            "trades": len(pairs),
            "unsettled": len(open_grid),
        }
        rows.append(metric)
        audits.append(
            {
                **audit,
                "depth_and_order_status_reads": run["counts"]["GetTicker"]
                + run["counts"]["GetOrder"],
                "completed_grid_ids": [[int(t), o, c] for t, _, _, o, c in pairs],
                "open_grid_ids": open_grid,
            }
        )
    isolated = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolated["privateRead"] == "ERR_ACCESS_DENIED" and isolated["network"] in (
        "EACCES",
        "EPERM",
    )
    report = {
        "schema": "Legacy FMZ spot grid replay on recorded Huobi historical market",
        "coverage": [
            [
                5195,
                "Tested · recorded Huobi BTCUSDT grid",
                "Archived 2020 JavaScript exercised complete paired grid cycles in buy-first and documented sell-first settings. Typed legacy defaults were corroborated with the annotated publisher edition. Same Huobi instrument, alternate freely archived September 2021 day.",
            ]
        ],
        "results": rows,
        "clock_and_budget": {
            "opening_wallet": "50,000 USDT and 3 BTC for both. Buy-first requires approximately 47,042.44 USDT before costs at the first historical quote.",
            "depth": "Latest causal Huobi 25-level snapshot per second. Two invalid sampled rows removed. Quantity represented to eight decimal places by rounding down.",
            "fills": "Observed immediate depth for marketable volume; broker-modeled maker fills need strictly through-limit signed prints with sufficient volume. Modeled 0.10% fee per side. Historical queue order and market impact unobserved.",
            "stratification": "Pinned default buy-first and explicitly documented FMZ annotation sell-first. No operator commands were provided. Exact annotation date Aug 27 requires credentials; Sept 1 was the next free date in scope.",
            "impact": "Marked portfolio accounts for seed BTC and any residual exposure. The paired trade metrics only include fully completed grid cycles.",
        },
        "source_document": {
            "pinned": doc["original_url"],
            "document_sha256": doc["document_sha256"],
            "typed_legacy_settings": doc["args"],
            "annotation": doc["annotated_publisher"],
            "annotation_html_sha256": doc["annotated_publisher_sha256"],
            "original_version_url": "https://www.fmz.com/strategy/629",
            "prior_tutorial": "https://www.fmz.com/bbs-topic/1069",
        },
        "data": {"book": doc["data"]["depth"], "signed_prints": official},
        "audit": audits,
        "proof": {
            **{k: v for k, v in receipt.items() if k != "results"},
            "first_repeat_sha256": sha(first),
            "stage_sha256": sha((root / "stage_r54_5195_huobi.py").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "sandbox": isolated,
        },
    }
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        sha(out.read_bytes()),
        [
            (r["trades"], r["gross"], r["fees"], r["net"], r["net_dd"], r["unsettled"])
            for r in rows
        ],
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[2]), Path(sys.argv[3]))
