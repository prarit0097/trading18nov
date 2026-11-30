"""Independently verify #5631 seeded source actions and recorded perpetual fills."""

import csv
import gzip
import io
import json
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from itertools import groupby
from math import trunc
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

PRICE = 100
BTC = 1000
FACTOR = PRICE * BTC
START = D(10000)
FEE = {"maker": D(".0002"), "taker": D(".0005")}
MASK = (1 << 32) - 1
PUB = "https://data.binance.vision/data/futures/um"
DAY = "2022-01-01"


def sha(data):
    return sha256(data).hexdigest()


def close(a, b):
    assert abs(D(str(a)) - D(str(b))) <= D(".000001"), (a, b)


def official(root, needed):
    name = f"BTCUSDT-trades-{DAY}.zip"
    url = f"{PUB}/daily/trades/BTCUSDT/{name}"
    want = root / name
    receipt = root / (name + ".CHECKSUM")
    for file, suffix, limit in ((want, "", 60_000_000), (receipt, ".CHECKSUM", 300)):
        if not file.exists():
            with urlopen(
                Request(url + suffix, headers={"User-Agent": "Mozilla/5.0"}), timeout=30
            ) as response:
                raw = response.read(limit + 1)
                assert 0 < len(raw) <= limit and response.status == 200
            file.write_bytes(raw)
    digest, filename = receipt.read_text().split()
    assert filename == name and digest == sha(want.read_bytes())
    seen = set()
    with ZipFile(want) as z:
        (member,) = z.namelist()
        with io.TextIOWrapper(z.open(member), encoding="utf-8") as stream:
            for row in csv.reader(stream):
                key = row[0]
                if key not in needed:
                    continue
                ident, price, qty, _notional, when, is_buyer_maker = row
                q = needed[key]
                assert (
                    ident == q[3]
                    and key not in seen
                    and abs(q[1] - int(when) * 1000) < 1000
                )
                assert D(price) * PRICE == q[5] and D(qty) * BTC == q[6]
                assert int(is_buyer_maker.lower() == "false") == q[4]
                seen.add(key)
    assert seen == needed.keys()
    return {
        "url": url,
        "sha256": digest,
        "maker_witness_prints": len(seen),
        "fields": ["raw ID", "exchange time", "price", "size", "aggressor"],
    }


def curves(initial, values):
    high = initial
    dd = pct = D(0)
    for v in values:
        high = max(high, v)
        dd = max(dd, high - v)
        pct = max(pct, (high - v) / high)
    return dd, pct


def path(initial, values):
    for value in values:
        initial += value
        yield initial


def observed(books, bt, when):
    q = books[bisect_right(bt, when) - 1]
    assert q[0] == max(q[1:3]) and q[0] <= when
    return q


def audit(case, book, tape):
    bt = [q[0] for q in book]
    tt = [p[0] for p in tape]
    orders = {}
    pending = None
    active = {}
    funds = START
    counts = Counter()
    consumed = defaultdict(int)
    market_cert = {}
    position_hist = []
    cycles = []
    random = case["seed"]
    direction = depth = last_pos = None
    open_ref = trigger = None
    source_ratio = 1
    wallet_count = 0
    total_fees = gross_cash = D(0)
    rejects = Counter()
    resolved = 0

    def state():
        return [
            (i, p["qty"], p["price"]) for i, p in sorted(active.items(), reverse=True)
        ]

    def same_positions(actual):
        expected = state()
        assert len(actual) == len(expected)
        for (os, oq, op), (s, q, p) in zip(actual, expected, strict=True):
            assert (os, oq) == (s, q)
            close(op, p)

    def equity(q):
        return funds + sum(
            (q[3][2] - p if s == 1 else p - q[3][0]) * v / FACTOR for s, v, p in state()
        )

    def eligible(o, when):
        return (
            t
            for t in tape[bisect_right(tt, o["at"]) : bisect_right(tt, when)]
            if t[4] == int(o["side"] == -1)
            and (t[5] < o["limit"] if o["side"] == 1 else t[5] > o["limit"])
        )

    for kind, when, *data in case["journal"]:
        counts[kind] += 1
        if kind == "rng":
            random ^= (random << 13) & MASK
            random ^= random >> 17
            random ^= (random << 5) & MASK
            assert data == [counts["rng"], random / (1 << 32)]
        elif kind == "direction":
            (direction,) = data
        elif kind == "depth":
            depth = observed(book, bt, when)
            q, ask, bid, ask2, bid2 = data
            assert depth[0] == q and depth[3][0:8:2] == [ask, bid, ask2, bid2]
        elif kind == "account":
            close(data[0], equity(observed(book, bt, when)))
            if wallet_count:
                assert case["chart"][wallet_count - 1][0] == when
                close(case["chart"][wallet_count - 1][1], data[0] - 10000)
            wallet_count += 1
        elif kind == "position":
            same_positions(data[0])
            last_pos = data[0]
        elif kind == "pending":
            assert data == [pending], (when, data, pending)
        elif kind in ("order", "reject"):
            assert pending is None
            if kind == "order":
                oid, side, closing, limit, qty, raw_px, raw_qty = data
            else:
                side, closing, limit, qty, raw_px, raw_qty, reason = data
                oid = None
            assert depth is not None and 0 <= when - depth[0] < 2_000_000
            assert side == (1 if direction in ("buy", "closesell") else -1)
            assert closing == int(direction.startswith("close"))
            if closing:
                assert open_ref and last_pos
                held_price = open_ref[0]
                ask, bid = depth[3][0], depth[3][2]
                if direction == "closebuy":
                    assert open_ref[1] == 1
                    pos_ref = bid
                    assert pos_ref < held_price - 3000 or pos_ref > held_price + 1500
                    trigger = -1 if pos_ref < held_price - 3000 else 1
                    raw = pos_ref / 100 - 2
                else:
                    assert open_ref[1] == -1
                    pos_ref = ask
                    assert pos_ref > held_price + 3000 or pos_ref < held_price - 1500
                    trigger = -1 if pos_ref > held_price + 3000 else 1
                    raw = pos_ref / 100 + 2
                close(raw_qty, last_pos[0][1] / BTC)
            else:
                assert side == (1 if int(random / (1 << 32) * 100 + 1) > 50 else -1)
                level = depth[3][6 if side == 1 else 4]
                open_ref = level, side
                raw = level / 100 + 2 * side
                close(raw_qty, 0.01 * source_ratio)
                trigger = None
            close(raw_px, raw)
            assert limit == 10 * trunc(raw_px * 10 + 1e-8) and qty == 10 * trunc(
                raw_qty * 100 + 1e-8
            )
            opposite = active.get(-side)
            cap = sum(p["price"] * p["qty"] / FACTOR for p in active.values())
            prohibited = (
                "precision_zero"
                if qty == 0
                else "reduce_side_size"
                if closing and (not opposite or qty > opposite["qty"])
                else "insufficient_margin"
                if not closing
                and cap + D(limit * qty) / FACTOR * (1 + FEE["taker"]) > funds
                else None
            )
            if kind == "reject":
                assert prohibited == reason
                rejects[reason] += 1
            else:
                assert prohibited is None and oid == len(orders) + 1
                orders[oid] = {
                    "at": when,
                    "side": side,
                    "close": closing,
                    "limit": limit,
                    "qty": qty,
                    "left": qty,
                    "trigger": trigger,
                }
                pending = oid
            resolved += 1
        elif kind == "cancel":
            oid = data[0]
            assert (
                oid == pending
                and sum(t[6] for t in eligible(orders[oid], when)) < orders[oid]["left"]
            )
            pending = None
        else:
            assert kind == "fill"
            oid, side, closed, price, qty, liquidity, proof, fee, gross = data
            order = orders[oid]
            assert pending == oid and order["side"] == side and order["close"] == closed
            assert 0 < qty <= order["left"] and (
                price <= order["limit"] if side == 1 else price >= order["limit"]
            )
            order["left"] -= qty
            if liquidity == "taker":
                assert when == order["at"]
                q = observed(book, bt, when)
                level = 0 if side == 1 else 2
                capacities = dict(
                    zip(q[3][level::4], q[3][level + 1 :: 4], strict=True)
                )
                key = (q[0], side, price)
                assert (
                    proof == q[:3] + [consumed[key]]
                    and qty + consumed[key] <= capacities[price]
                )
                assert when - q[0] <= 1_000_000
                consumed[key] += qty
            else:
                assert (
                    liquidity == "maker"
                    and when > order["at"]
                    and price == order["limit"]
                )
                allocated = []
                remaining = qty
                for t in eligible(order, when):
                    used = min(remaining, t[6])
                    if not used:
                        continue
                    remaining -= used
                    allocated.append([t[3], used])
                    market_cert[t[3]] = t
                    if not remaining:
                        break
                assert (
                    proof == allocated
                    and not remaining
                    and market_cert[proof[-1][0]][0] == when
                )
            value = D(price * qty) / FACTOR
            actual_fee = value * FEE[liquidity]
            close(fee, actual_fee)
            pside = -side if closed else side
            p = active.setdefault(
                pside,
                {"qty": 0, "price": D(0), "start": when, "gross": D(0), "fees": D(0)},
            )
            if closed:
                assert p["qty"] >= qty
                actual_gross = (D(price) - p["price"]) * pside * qty / FACTOR
                p["qty"] -= qty
                p["gross"] += actual_gross
            else:
                actual_gross = D(0)
                p["price"] = (p["price"] * p["qty"] + price * qty) / (p["qty"] + qty)
                p["qty"] += qty
            p["fees"] += actual_fee
            funds += actual_gross - actual_fee
            total_fees += actual_fee
            gross_cash += actual_gross
            close(gross, actual_gross)
            if not p["qty"]:
                cycles.append((when, pside, p["gross"], p["fees"], p["start"]))
                del active[pside]
                if not active:
                    assert order["trigger"] in (-1, 1)
                    source_ratio = source_ratio + 1 if order["trigger"] < 0 else 1
            if not order["left"]:
                pending = None
            position_hist.append((when, state(), funds))
    assert case["draws"] == counts["rng"] and source_ratio == case["finalSourceRatio"]
    terminal = case["terminal"]
    assert pending == terminal["pending"]
    same_positions(terminal["positions"])
    close(terminal["funds"], funds)
    close(terminal["nav"], equity(observed(book, bt, terminal["time"])))
    close(funds, START + gross_cash - total_fees)

    index = 0
    holdings = []
    cash = START
    marked = []
    for when, group in groupby(case["marks"], key=lambda x: x[0]):
        while index < len(position_hist) and position_hist[index][0] < when:
            _, holdings, cash = position_hist[index]
            index += 1
        history = [(holdings, cash)]
        while index < len(position_hist) and position_hist[index][0] == when:
            _, holdings, cash = position_hist[index]
            index += 1
            history.append((holdings, cash))
        q = observed(book, bt, when)
        used = 0
        for _, quote, positions, value in group:
            assert quote == q[0]
            match = None
            for i in range(used, len(history)):
                h, c = history[i]
                if [(s, n) for s, n, _ in h] != [(s, n) for s, n, _ in positions]:
                    continue
                actual = c + sum(
                    (q[3][2] - p if s == 1 else p - q[3][0]) * v / FACTOR
                    for s, v, p in h
                )
                if abs(D(str(value)) - actual) <= D(".000001"):
                    match = actual
                    used = i
                    break
            assert match is not None
            marked.append(match)
    assert index == len(position_hist)
    close(
        sum(x[2] for x in cycles) + sum(p["gross"] for p in active.values()), gross_cash
    )
    close(
        sum(x[3] for x in cycles) + sum(p["fees"] for p in active.values()), total_fees
    )
    gross_path = [g for _, _, g, _, _ in cycles]
    net_path = [g - f for _, _, g, f, _ in cycles]
    gross_dd, gross_pct = curves(START, path(START, gross_path))
    net_dd, net_pct = curves(START, path(START, net_path))
    mark_dd, mark_pct = curves(START, marked)
    metric = {
        "id": 5631,
        "name": "Random-number long/short perpetual",
        "market": "Binance USD-M BTCUSDT perpetual",
        "period": "2022-01-01 01:00–03:00 UTC",
        "group": f"Original FMZ strategy / seed {case['seed']}",
        "interval": "Recorded five-level depth and signed trades, 100ms samples, 200ms simulated request latency",
        "exit": "Fully flattened native hedge side cycles. Open residual exposure marked separately.",
        "starting_equity": START,
        "currency": "USDT",
        "quote_currency": "USDT",
        "currency_decimal_places": 8,
        "gross": sum(gross_path),
        "fees": sum(v[3] for v in cycles),
        "net": sum(net_path),
        "after_fees": sum(net_path),
        "funding": 0,
        "execution": 0,
        "gross_dd": gross_dd,
        "gross_dd_pct": gross_pct,
        "fee_dd": net_dd,
        "fee_dd_pct": net_pct,
        "net_dd": net_dd,
        "net_dd_pct": net_pct,
        "marked_dd": mark_dd,
        "marked_dd_pct": mark_pct,
        "gross_wins": sum(v > 0 for v in gross_path),
        "fee_wins": sum(v > 0 for v in net_path),
        "net_wins": sum(v > 0 for v in net_path),
        "trades": len(cycles),
        "unsettled": len(active),
        "mark_to_market_net": D(str(terminal["nav"])) - START,
    }
    digest = {
        "source_draws": counts["rng"],
        "source_account_reads": wallet_count,
        "order_calls_authenticated": resolved,
        "modeled_rejections": dict(rejects),
        "closed_sides_cycles": [list(x) for x in cycles],
        "full_journal_counts": dict(counts),
        "terminal_hedge_sides": terminal["positions"],
        "all_fees_USDT": total_fees,
        "all_reduced_gross_USDT": gross_cash,
        "source_final_martingale_multiplier": source_ratio,
        "marked_states_verified": len(marked),
    }
    return metric, digest, market_cert


def main(root, out):
    raw = (root / "r55-5631-btcperp-input.json.gz").read_bytes()
    first = (root / "r55-5631-first.json.gz").read_bytes()
    repeat = (root / "r55-5631-repeat.json.gz").read_bytes()
    assert first == repeat
    doc, receipt = json.loads(gzip.decompress(raw)), json.loads(gzip.decompress(first))
    assert (
        receipt["input_sha256"] == sha(raw)
        and doc["source_sha256"]
        == sha(doc["source"].encode())
        == receipt["source_sha256"]
    )
    assert receipt["worker_sha256"] == sha(
        (root / "replay_r55_5631_btcperp.cjs").read_bytes()
    )
    funding = doc["market_archives"]["funding"]
    assert (
        funding["funding_records_in_scope"] == 0
        and funding["prior_funding_ms"]
        < doc["begin"] // 1000
        < doc["end"] // 1000
        < funding["next_funding_ms"]
    )
    assert (
        sha((root / "BTCUSDT-fundingRate-2022-01.zip").read_bytes())
        == funding["sha256"]
    )
    rows = []
    audits = []
    prints = {}
    for item in receipt["results"]:
        row, audit_note, needed = audit(item, doc["book"], doc["tape"])
        row["source"] = doc["publisher_url"]
        rows.append(row)
        audits.append(audit_note)
        prints.update(needed)
    iso = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert iso["privateRead"] == "ERR_ACCESS_DENIED" and iso["network"] in (
        "EACCES",
        "EPERM",
    )
    witness = official(root, prints)
    report = {
        "schema": "FMZ recorded BTC perpetual scope with partial fill and hedge-side lifecycle checks",
        "coverage": [
            [
                5631,
                "Tested · BTC perpetual partial-fill replay",
                "Exact authored random entries and thresholds ran within the saved calendar. Both deterministic paths closed native positions and exposed inability to close the remaining partial futures positions. Results are one recorded two-hour scope.",
            ]
        ],
        "results": rows,
        "market_inputs": doc["market_archives"],
        "source": {k: v for k, v in doc.items() if k not in ("tape", "book", "source")},
        "scope": {
            "market": "First free first-of-month 2022-01-01 date within publisher interval 2021-12-09 to 2022-12-15. The code does not select a venue or currency.",
            "wallet": "Each seeded path uses isolated 10,000 USDT virtual collateral and modeled 1x gross notional cap. Explicit hedge mode returns long before short in GetPosition. Binance historically allowed hedge mode. Fee rates modeled at maker 0.02% and taker 0.05%; checksummed exact funding archive has no event in the scope.",
            "orders": "FMZ applies authored one-decimal price and two-decimal amount truncation to new orders. January 2022 venue depth retained the then-valid two price decimals. Recorded depth supports marketable slices; maker fill requires strictly through-limit observed volume for remaining order size.",
            "meaning": "No profitability qualification. Precision and position-side errors are repeatable under the selected venue and host assumptions. Ledger reports completed side cycles and separately reports partial reductions, open exposure and marked drawdown.",
            "precision_documentation": "https://www.fmz.com/user-guide/strategy-framework-and-api-functions/trading-functions",
            "historical_tick_documentation": "https://www.binance.com/en/support/announcement/detail/81e6795b0bae49828cbd52479094a987",
        },
        "audit": audits,
        "authoritative_signed_prints": witness,
        "proof": {
            **{k: v for k, v in receipt.items() if k != "results"},
            "identical_first_repeat_sha256": sha(first),
            "stage_sha256": sha((root / "stage_r55_5631_btcperp.py").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "sandbox": iso,
        },
    }
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        sha(out.read_bytes()),
        [(r["trades"], r["gross"], r["fees"], r["net"], r["unsettled"]) for r in rows],
        flush=True,
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
