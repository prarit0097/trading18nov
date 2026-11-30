"""Independently verify #1126 strategy decisions, shared fill liquidity and inverse marks."""

import gzip
import hashlib
import json
import sys
import tarfile
from bisect import bisect_right
from decimal import Decimal as D
from pathlib import Path

base, previous, archive_dir, output = map(Path, sys.argv[1:5])
box = base / "sandbox"
book_file = next(previous.glob("*.tar.gz"))
trades_file = next(archive_dir.glob("*trades*.zip"))
names = ["BTC-USD-260925", "BTC-USD-260904"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(gzip.decompress((box / p).read_bytes()), parse_float=D)


def eq(left, right, tolerance=D("1e-12")):
    assert abs(D(left) - D(right)) < tolerance, (left, right)


job = read("study.json.gz")
baseline = read("baseline1.json.gz")
control = read("control.json.gz")
assert baseline == read("baseline2.json.gz")
assert sha(box / "baseline1.json.gz") == sha(box / "baseline2.json.gz")
assert job["hashes"] == {
    "document": sha(base / "1126.md"),
    "publisher": sha(base / "publisher1126.body"),
    "depth": sha(book_file),
    "trades": sha(trades_file),
}
start, end = job["start"], job["end"]
assert end - start == 3600000 and start == 1788393601000
assert job["params"] == {
    "_Begin": 1,
    "_Add": 1,
    "_Profit": 1,
    "_Count": 10,
    "_ContractNum": 1,
    "_Instrument_id_A": names[0],
    "_Instrument_id_B": names[1],
}

depth_times = [[row[0] for row in job["books"][m]] for m in names]
print_times = [[row[0] for row in job["prints"][m]] for m in names]
equality_signal = D(10)


def best_book(side, t):
    at = bisect_right(depth_times[side], t) - 1
    assert at >= 0
    return job["books"][names[side]][at]


def best_print(side, t):
    at = bisect_right(print_times[side], t) - 1
    assert at >= 0
    return job["prints"][names[side]][at]


def raw_books(when):
    found = {}
    with tarfile.open(book_file, "r:gz") as z:
        for m in names:
            f = z.extractfile(m + "-L2orderbook-400lv-2026-09-03.data")
            state = {"bids": {}, "asks": {}}
            last = -1
            for line in f:
                row = json.loads(line)
                t = int(row["ts"])
                if t > when:
                    break
                assert t >= last and row["instId"] == m
                if row["action"] == "snapshot":
                    state = {"bids": {}, "asks": {}}
                for side in state:
                    for p, q, _ in row[side]:
                        price, qty = D(p), D(q)
                        if qty:
                            state[side][price] = qty
                        else:
                            state[side].pop(price, None)
                last = t
            found[m] = state
    return found


def verify(receipt, label):
    assert receipt["worker_sha256"] == sha(box / "replay.cjs")
    assert receipt["input_sha256"] == sha(box / "study.json.gz")
    assert (
        receipt["script_sha256"] == hashlib.sha256(job["source"].encode()).hexdigest()
    )
    latency = receipt["transport_delay_ms"]
    candidates = {}
    message_count = 0
    for side in range(2):
        events = (
            {start}
            | {t for t in depth_times[side] if t > start}
            | {t for t in print_times[side] if t > start}
        )
        prior = None
        for clock in sorted(events):
            ts, bid, ask = best_book(side, clock)
            traded_time, _, last, _, _ = best_print(side, clock)
            item = (bid[0][0], ask[0][0], last)
            if item == prior:
                continue
            prior = item
            arrival = clock + latency[side]
            if arrival > end:
                break
            message_count += 1
            tick = start + max(10, ((arrival - start + 9) // 10) * 10)
            msg = (arrival, side, clock, ts, traded_time, item)
            candidates[tick] = max(candidates.get(tick, msg), msg)
    stored = [None, None]
    qualified = []
    first_entry = None
    min_exit = None
    for tick, msg in sorted(candidates.items()):
        stored[msg[1]] = msg
        if any(s is None for s in stored):
            continue
        a, b = stored
        qualified.append(tick)
        assert a[4] <= a[2] <= a[0] <= tick and b[4] <= b[2] <= b[0] <= tick
        cover = (D(a[5][1]) - D(b[5][0])) / 10
        min_exit = cover if min_exit is None else min(min_exit, cover)
        assert cover >= 9
        opening = (D(a[5][0]) - D(b[5][1])) / 10
        if first_entry is None:
            assert opening > equality_signal
            first_entry = (tick, opening, tuple(stored))
    assert receipt["delivered"] == len(candidates) == receipt["sourceStatuses"]
    assert receipt["plots"] == len(qualified)
    assert receipt["discardedUndelivered"] == message_count - len(candidates)
    eq(receipt["minExitSpread"], min_exit, D("1e-9"))
    eq(receipt["openPredicateStart"], first_entry[1], D("1e-9"))

    trade_time = first_entry[0]
    raw_depth = raw_books(trade_time)
    depth = [raw_depth[names[0]]["bids"], raw_depth[names[1]]["asks"]]
    assert not receipt["closed"]
    assert len(receipt["orders"]) == 20
    fee = [D(0), D(0)]
    lots = [[], []]
    for k, order in enumerate(receipt["orders"]):
        side = k % 2
        assert (
            order["market"] == names[side]
            and order["id"] == k + 1
            and order["time"] == trade_time
        )
        assert (
            order["direction"] == ["sell", "buy"][side]
            and order["orderType"] == "market"
        )
        for signal, witness in zip(order["signal"], first_entry[2], strict=True):
            arrival, s, clock, depth_at, traded_time, item = witness
            assert (
                signal["time"] == arrival <= trade_time and signal["eventTime"] == clock
            )
            assert (
                signal["quote"]["instrument_id"] == names[s]
                and signal["quote"]["depthTime"] == depth_at <= clock
            )
            assert signal["quote"]["printTime"] == traded_time <= clock
            assert (
                tuple(
                    D(signal["quote"][v]) * 10 for v in ("best_bid", "best_ask", "last")
                )
                == item
            )
        assert order["depthTime"] == best_book(side, trade_time)[0]
        assert sum(fill["q"] for fill in order["fills"]) == order["qty"] == 1
        for fill in order["fills"]:
            p = ([max, min][side])(depth[side])
            assert p == fill["p"]
            q = fill["q"]
            assert 0 < q <= depth[side][p]
            depth[side][p] -= q
            if depth[side][p] == 0:
                del depth[side][p]
            paid = D(q) * 100 / p * D("0.0005")
            eq(paid, fill["fee"])
            fee[side] += paid
            lots[side].append((D(q), p))
    assert all(sum(q for q, _ in l) == 10 for l in lots)

    peak = D("0.2")
    max_drawdown = D(0)
    marks = 0
    for t in range(start, end + 1, 500):
        marks += 1
        marked_net = marked_gross = D(0)
        mids = []
        for side in range(2):
            _, bid, ask = best_book(side, t)
            mid = (D(bid[0][0]) + D(ask[0][0])) / 20
            mids.append(mid)
            if t >= trade_time:
                marked = sum(
                    q * 100 * [-1, 1][side] * (1 / p - 1 / mid) for q, p in lots[side]
                )
                assert D("0.1") - fee[side] + min(marked, D(0)) > 1000 / mid
                marked_gross += marked
                marked_net += marked - fee[side]
        equity = D("0.2") + marked_net
        max_drawdown = max(max_drawdown, peak - equity)
        peak = max(peak, equity)
    assert receipt["markedState"]["time"] == end
    assert mids == [x["mid"] for x in receipt["markedState"]["legs"]]
    eq(receipt["markedState"]["gross"], marked_gross)
    eq(receipt["markedState"]["fees"], sum(fee))
    eq(receipt["markedState"]["equity"], equity)
    eq(receipt["markedDD"], max_drawdown)
    assert receipt["markedState"]["realized"] == 0
    assert receipt["markCount"] == marks == 7201
    for leg, signed in zip(receipt["markedState"]["legs"], (-10, 10), strict=True):
        eq(leg["netContracts"], signed)
    return {
        "scenario": label,
        "transport_ms": latency,
        "first_order_ms": trade_time,
        "signed_quote_entry_spread_usd": first_entry[1],
        "minimum_exit_spread_usd": min_exit,
        "orders": len(receipt["orders"]),
        "marked_gross_btc": marked_gross,
        "fees_btc": sum(fee),
        "marked_net_btc": marked_net,
        "marked_drawdown_btc": max_drawdown,
        "market_messages_read": len(candidates),
        "market_messages_discarded": message_count - len(candidates),
        "source_decisions_verified": len(qualified),
        "recorded_equity_marks_verified": marks,
    }


primary = verify(baseline, "baseline")
alternate = verify(control, "asymmetric transport control")
assert primary["first_order_ms"] != alternate["first_order_ms"]
report = {
    "coverage": [
        [
            1126,
            "Tested · original OKEx WebSocket hedge on dated BTC futures",
            "Original source and published numeric defaults run on BTC quarterly and weekly IDs exposed by the publisher form. Both marketable legs were verified against official dated L2, and the original latest-message read path was checked in two explicit transport modes. Ten paired opens, zero qualified exit signals.",
        ]
    ],
    "results": [
        {
            "id": 1126,
            "market": "OKX BTC-USD-260925 / BTC-USD-260904 inverse pair",
            "quote_currency": "BTC",
            "period": "2026-09-03 00:00:01–01:00:01 UTC",
            "interval": "Derived streaming BBO and recorded L2; original 10 ms polling",
            "group": "Original JavaScript / OKEx WebSocket calendar hedge",
            "exit": "Ten hedges remain open at cutoff",
            **dict.fromkeys(
                (
                    "gross",
                    "fees",
                    "after_fees",
                    "net",
                    "execution",
                    "funding",
                    "gross_dd",
                    "fee_dd",
                    "net_dd",
                    "net_dd_pct",
                    "gross_wins",
                    "fee_wins",
                    "net_wins",
                    "trades",
                ),
                0,
            ),
            "unsettled": 10,
        }
    ],
    "source": {
        "publisher": "https://www.fmz.com/strategy/144378",
        "archived_commit": "7853bb2bf262c4567ac238d3552d97f0e50cb801",
        "document_sha256": job["hashes"]["document"],
        "publisher_html_sha256": job["hashes"]["publisher"],
        "script_sha256": baseline["script_sha256"],
        "published_instrument_ids": job["default_instrument_ids"],
        "replay_parameters": job["params"],
        "fmz_dial_semantics": "https://www.fmz.com/bbs-topic/4362",
        "contract_discontinuation": "https://www.okx.com/zh-hans-sg/help/okx-to-discontinue-weekly-expiry-dates-for-coin-margined-expiry-futures",
        "expiry_and_face_spec": "https://www.okx.com/en-us/help/expiry-futures",
        "orderbook_input": "https://static.okx.com/cdn/okx/match/orderbook/pro/L2/400lv/daily/20260903/BTC-USD-futureschain-L2orderbook-400lv-2026-09-03.tar.gz",
        "trades_input": "https://static.okx.com/cdn/okex/traderecords/trades/monthly/202609/BTC-USD-futureschain-trades-2026-09.zip?v=1001",
    },
    "proof": {
        "period_start_ms": start,
        "period_end_ms": end,
        "input_sha256": baseline["input_sha256"],
        "official_archive_sha256": {
            "orderbook": sha(book_file),
            "trades": sha(trades_file),
        },
        "baseline_receipt_sha256": sha(box / "baseline1.json.gz"),
        "independent_repeat_sha256": sha(box / "baseline2.json.gz"),
        "asymmetric_delay_receipt_sha256": sha(box / "control.json.gz"),
        "worker_sha256": sha(box / "replay.cjs"),
        "node_sha256": sha(box / "node.exe"),
        "launcher_sha256": sha(box / "sandbox.ps1"),
        "derived_data": job["derived_data"],
        "scenarios": [primary, alternate],
    },
    "terminal": {
        "quarter_shorts": 10,
        "weekly_longs": 10,
        "closed_pairs": 0,
        "closed_win_rate": None,
        "initial_collateral_btc": D("0.2"),
        "marked_net_btc": primary["marked_net_btc"],
        "marked_drawdown_btc": primary["marked_drawdown_btc"],
    },
    "method": [
        "The FMZ form originally supplied LTC tenor IDs and permits configured instrument IDs. The replay selects BTC IDs for the same quarter and weekly roles and the first complete hour from the available last complete weekly trading day.",
        "The unchanged strategy receives asynchronous v3-shaped updates formed from exact official BBO depth plus its last signed trade at each source timestamp. This models the documented latest-only non-blocking Dial read. The archived transport lacks original 2019 socket packets and the two explicitly chosen delay modes are user-independent research controls.",
        "No venue requests from the isolated worker. Use the recorded book at the source submission time. Both legs consume shared levels without reuse per side. All intent fills are reconstructed against historical public depth with zero order-route latency; actual historical orders and exchange acknowledgements are not known.",
        "Use $100 face and 0.05% taker fees. Independent inverse accounting verifies starting 0.1 BTC per leg was sufficient without leverage and marks from book midpoint every half-second; no settlement or forced liquidation occurs within this study.",
        "Closed-lot P&L/fees/drawdown are zero with an undefined win rate. Marked inventory results and paid fees are recorded separately. This is a selected historical scope with separately supported cash and quote assumptions.",
    ],
}
output.write_text(
    json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n",
    encoding="utf-8",
    newline="\n",
)
for scenario in report["proof"]["scenarios"]:
    print(json.dumps(scenario, default=float))
print(sha(output))
