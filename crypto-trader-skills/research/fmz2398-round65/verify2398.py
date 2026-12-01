"""Check #2398 causal book selections and recalculate its inverse-future ledgers."""

import argparse
import gzip
import json
from bisect import bisect_right
from collections import Counter, deque
from decimal import Decimal as D
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "book2398"
OPEN_GATES = (D(15), D(16), D("23.5"), D("25.5"), D("25.5"))
CLOSE_GATES = (D(5), D(6), D("9.7"), D("9.8"), D("10.2"))
QTY_GATES = (10, 10, 10, 10, 20)


def sha(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def eq(a, b):
    assert abs(D(str(a)) - D(str(b))) < D("0.00000000001"), (a, b)


def book_entry(ticks, when):
    timestamps, rows = ticks
    idx = bisect_right(timestamps, when) - 1
    assert idx >= 0
    return rows[idx]


def depth_levels(book, side):
    start = 3 if side == 1 else 5
    return [
        (book[i], book[i + 1])
        for i in range(start, len(book), 4)
        if book[i] and book[i + 1]
    ]


def dd(results, key):
    peak = total = worst = D(0)
    for row in results:
        total += row[key]
        peak = max(total, peak)
        worst = max(worst, peak - total)
    return worst


def verify(data, run, fee, face, seed):
    clock_us = run["latencyMs"] * 1000
    books = [([row[0] for row in v["depth"]], v["depth"]) for v in data["venues"]]
    spends = Counter()
    decisions = {t["poll"]: t for t in run["decisions"]}
    assert len(decisions) == len(run["decisions"])
    positions = [{-1: deque(), 1: deque()} for _ in range(2)]
    balance = [seed, seed]
    fees = [D(0), D(0)]
    gross_by = [D(0), D(0)]
    assert run["complete"] and run["stopped"] is None and run["pendingPair"] == []
    assert run["endpoint"] == data["end"] - 1
    assert len(run["orderLog"]) % 2 == 0
    assert all(x > 0 for x in run["minAvailable"])
    for trace in decisions.values():
        d0, d1 = [
            book_entry(books[v], trace["at"] - (3 * clock_us if v == 0 else 0))
            for v in (0, 1)
        ]
        assert trace["witness"] == [d0[:3], d1[:3]]
        gap0 = (d0[5] / 1000 + d0[9] / 1000) / 2 - (d1[3] / 1000 + d1[7] / 1000) / 2
        gap1 = (d1[5] / 1000 + d1[9] / 1000) / 2 - (d0[3] / 1000 + d0[7] / 1000) / 2
        right = (1, gap0) if gap0 > 0 else (2, gap1) if gap1 > 0 else (0, 0)
        assert trace["dir"] == right[0], (trace, right)
        eq(trace["spread"], right[1])

    completed = []
    all_orders = run["orderLog"]
    for first, other in zip(all_orders[::2], all_orders[1::2], strict=True):
        p = first["poll"]
        assert (first["venue"], other["venue"]) == (0, 1)
        assert first["poll"] == other["poll"] and first["amount"] == other["amount"]
        assert first["side"] == -other["side"] and first["closing"] == other["closing"]
        assert first["posSide"] == -other["posSide"]
        trace = decisions[p]
        existing = trace["quantities"]
        assert [existing[0][0], existing[0][1]] == [existing[1][1], existing[1][0]]
        idx = trace["index"] if any(existing[0]) else 0
        used = trace["used"] if any(existing[0]) else 0
        spread = D(str(trace["spread"]))
        if not first["closing"]:
            assert trace["dir"] in (1, 2) and spread > OPEN_GATES[idx]
            assert first["side"] == (-1 if trace["dir"] == 1 else 1)
            assert first["amount"] <= QTY_GATES[idx] - used
        else:
            close_idx = max(idx - 1, 0) if used == 0 else idx
            shrink = trace["dir"] == trace["last"] and spread <= CLOSE_GATES[close_idx]
            reversal = (
                trace["dir"] in (1, 2)
                and spread > 0
                and existing[0][0 if trace["dir"] == 1 else 1] != 0
            )
            assert shrink or reversal
        pair_gross = pair_fees = D(0)
        for order in (first, other):
            v, at = order["venue"], order["at"]
            side, pside, qty = order["side"], order["posSide"], order["amount"]
            assert at >= trace["at"] and order["issued"] + clock_us == at
            assert pside == (side if not order["closing"] else -side)
            row = book_entry(books[v], at)
            assert row[:3] == order["witness"] and at - row[2] <= 2_000_000
            allowed = depth_levels(row, side)[: 1 if v == 1 else 5]
            assert sum(x[1] for x in order["fills"]) == qty
            lots = positions[v][pside]
            single_gross = single_entry = single_exit = D(0)
            matched = []
            for pp, n, reported_size, used_before, reported_fee in order["fills"]:
                available = dict(allowed)[pp]
                price = D(pp) / 1000
                assert reported_size == available
                key = (v, tuple(row[:3]), side, pp)
                assert spends[key] == used_before and 0 < n <= available - used_before
                spends[key] += n
                payment = D(n) * face / price * fee
                eq(payment, reported_fee)
                fees[v] += payment
                balance[v] -= payment
                if not order["closing"]:
                    lots.append([n, price, order["id"]])
                    continue
                single_exit += payment
                remaining = n
                while remaining:
                    original, entry, id_open = lots[0]
                    fill_qty = min(original, remaining)
                    realized = D(pside) * D(fill_qty) * face * (1 / entry - 1 / price)
                    old_fee = D(fill_qty) * face / entry * fee
                    balance[v] += realized
                    gross_by[v] += realized
                    single_gross += realized
                    single_entry += old_fee
                    matched.append((id_open, fill_qty, entry, price, realized, old_fee))
                    if original == fill_qty:
                        lots.popleft()
                    else:
                        lots[0][0] -= fill_qty
                    remaining -= fill_qty
            assert len(matched) == len(order["matched"])
            for t, u in zip(matched, order["matched"], strict=True):
                for left, right in zip(t, u.values(), strict=True):
                    eq(left, right)
            eq(single_gross, order["gross"])
            eq(single_entry, order["entryFee"])
            eq(single_exit, order["exitFee"])
            pair_gross += single_gross
            pair_fees += single_entry + single_exit
        if first["closing"]:
            completed.append(
                {
                    "at": other["at"],
                    "quantity": first["amount"],
                    "orders": [first["id"], other["id"]],
                    "gross": pair_gross,
                    "fees": pair_fees,
                    "net": pair_gross - pair_fees,
                }
            )
    assert len(completed) == len(run["closed"])
    for a, b in zip(completed, run["closed"], strict=True):
        assert [a["at"], a["quantity"], a["orders"]] == [
            b["at"],
            b["quantity"],
            b["orders"],
        ]
        eq(a["gross"], b["gross"])
        eq(a["fees"], b["fee"])
        eq(a["net"], b["net"])
    marked = D(0)
    for venue, m in enumerate(positions):
        d = book_entry(books[venue], run["endpoint"])
        mid = D(d[3] + d[5]) / 2000
        u = sum(
            D(side) * n * face * (1 / p - 1 / mid)
            for side, lots in m.items()
            for n, p, _ in lots
        )
        marked += balance[venue] - seed + u
        eq(balance[venue], run["balances"][venue])
        eq(fees[venue], run["allFees"][venue])
        for side in (-1, 1):
            native_pos = next(
                (p for p in run["open"][venue] if p["Type"] == int(side == -1)), None
            )
            n = sum(q for q, _, _ in m[side])
            assert n == (native_pos["Amount"] if native_pos else 0)
            if n:
                eq(D(n) / sum(D(i) / p for i, p, _ in m[side]), native_pos["Price"])
    eq(marked, run["markedNet"])
    return completed


def metrics(day, data, run, ledger):
    gross = sum(x["gross"] for x in ledger)
    fees = sum(x["fees"] for x in ledger)
    net = gross - fees
    post_dd = dd(ledger, "net")
    open_pairs = sum(bool(x) for x in run["open"][0])
    return {
        "id": 2398,
        "period": day + " 00:10–07:45 UTC",
        "group": "FMZ native inverse futures / "
        + ("primary" if run["latencyMs"] == 50 else "sensitivity"),
        "market": f"OKEx {data['venues'][0]['market']} + Huobi BTC_CQ",
        "currency": "BTC",
        "exit": "Paired market close from original spread rules",
        "trades": len(ledger),
        "unsettled": open_pairs,
        "gross_wins": sum(x["gross"] > 0 for x in ledger),
        "fee_wins": sum(x["net"] > 0 for x in ledger),
        "net_wins": sum(x["net"] > 0 for x in ledger),
        "gross": float(gross),
        "fees": float(fees),
        "after_fees": float(net),
        "net": float(net),
        "execution": 0,
        "gross_dd": float(dd(ledger, "gross")),
        "fee_dd": float(post_dd),
        "net_dd": float(post_dd),
        "net_dd_pct": float(post_dd),
        "interval": f"{run['latencyMs']} ms per host call",
        "archive_interval": "L2 and trades",
        "order_family": "Inverse calendar hedge",
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("days", nargs="+")
    a = p.parse_args()
    cover = {}
    rows = []
    for day in a.days:
        tape = ARCHIVE / f"tape-{day}.json.gz"
        receipt = ARCHIVE / f"first-{day}.json"
        repeat = ARCHIVE / f"repeat-{day}.json"
        assert sha(receipt) == sha(repeat), f"{day}: native replay differs on repeat"
        data = json.loads(gzip.decompress(tape.read_bytes()))
        result = json.loads(receipt.read_bytes())
        assert sha(tape) == result["input_sha256"]
        assert data["source_evidence"] == result["source_evidence"]
        assert data["defaults"] == result["authoredDefaults"]
        assert result["leverage"] == 10 and result["face"] == 100
        assert result["feePerLeg"] == 0.0005 and result["initialWalletEach"] == 0.5
        cases = []
        for run in result["results"]:
            if not run["complete"]:
                cases.append(
                    {
                        "delay_ms": run["latencyMs"],
                        "coverage": "unverified order tail",
                        "stop_reason": run["stopped"],
                    }
                )
                continue
            costs, face, capital = D("0.0005"), D(100), D("0.5")
            ledger = verify(data, run, costs, face, capital)
            row = metrics(day, data, run, ledger)
            rows.append(row)
            cases.append(
                {
                    "delay_ms": run["latencyMs"],
                    "native_poll_count": len(run["decisions"]),
                    "orders": run["orderLog"],
                    "verified_closed_cycles": ledger,
                    "marked_net_btc": run["markedNet"],
                    "marked_drawdown_btc": run["markedDrawdown"],
                    "minimum_margin_btc": min(run["minAvailable"]),
                    "open_at_cutoff": run["open"],
                    "maximum_observed_entry_spread": max(
                        x["spread"] for x in run["decisions"]
                    ),
                }
            )
        print(
            day,
            [(v["delay_ms"], len(v.get("verified_closed_cycles", []))) for v in cases],
            flush=True,
        )
        cover[day] = {
            "tape_sha256": sha(tape),
            "native_receipt_sha256": sha(receipt),
            "repeat_receipt_sha256": sha(repeat),
            "sources": [
                {k: m[k] for k in ("venue", "market", "book_origin", "trade_origin")}
                for m in data["venues"]
            ],
            "cases": cases,
        }
    assert len(rows) > 0 and any(r["trades"] > 0 for r in rows)
    document = {
        "coverage": [
            [
                2398,
                "Tested · BTC quarterly hedge on two recorded venue books",
                (
                    "Unchanged publisher defaults used the BTC USD current quarter on two supported exchange objects. Native "
                    "historical simulations verified complete paired futures closes, matched with recorded executable depth. "
                    "Closed P&L and marked terminal exposure are recorded separately. ETH is configured but disabled by the authored default count."
                ),
            ]
        ],
        "results": rows,
        "days": cover,
        "source_evidence": data["source_evidence"],
        "defaults": data["defaults"],
        "scope": {
            "venue_binding": "Compatible modeled account mapping of FMZ Futures_OKCoin and Futures_HuobiDM chosen from source allowlist. No original private accounts or commands.",
            "validation": "Every source decision is checked against the latest visible books at each call response. Close pairs use FIFO inverse basis and full visible taker volume. BTC-collateralized face 100 USD, 10x, 0.5 BTC collateral per venue, and 5 bp modeled fee per leg.",
            "futures_time": "Scopes begin at 00:10 UTC and end 07:45 UTC before daily 08:00 UTC venue settlement. No perpetual funding on these maturities. The date book screens were exploratory and all quote-clock variants reuse their respective day.",
            "market_order_rule": "FMZ Huobi market behavior maps to an opposite-price order in the documented connector. Only fully visible opposite best level qualifies. OKEx uses up to five recorded levels. The replay excludes an ambiguous unfilled or stale order tail.",
            "account_boundary": "Historical private fees, slippage beyond displayed executable quantities, exact client latency, deployment and insolvency events are outside the evidence.",
        },
        "references": {
            "publisher": "https://www.fmz.com/strategy/134174",
            "htx_adapter": "https://www.fmz.com/syntax-guide/exchanges/cex/htx",
            "htx_contract": "https://huobiapi.github.io/docs/dm/v1/en/",
            "okx_inverse": "https://www.okx.com/en-gb/help/expiry-futures-pnl-calculation-rules",
            "okx_historical_settlement": "https://www.okx.com/en-us/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time",
        },
    }
    (ROOT / "fmz-native-round65-2398-quarter.json").write_text(
        json.dumps(document, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
