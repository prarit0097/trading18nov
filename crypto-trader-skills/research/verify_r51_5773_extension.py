from bisect import bisect_left, bisect_right
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import sys

D = Decimal
ZERO = D(0)
INITIAL = D(10000)
TAKER = D("0.0005")


def read(raw):
    return json.loads(raw, parse_float=D)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def near(a, b):
    assert abs(a - b) <= D("0.000000001"), (a, b)


def audit(case, market, start, end):
    coin = case["coin"]
    assert case["outcome"] == "native end of backtest" and case["sourceTime"] == end
    summ = case["summary"]
    assert summ["Finished"] and summ["Progress"] == 100
    symbol = coin + "_USDT.swap"
    assert len(case["req"]) == 2 and all(x[1:] == [start - 10_000_000, end] for x in case["req"])
    assert all(known in part[0] for known, part in zip((symbol, coin + "_USDT.funding"), case["req"], strict=True))
    rows = market["data"]
    times = [row[0] for row in rows]
    books = [row for row in rows if row[1] and row[2]]
    clocks = [row[0] for row in books]
    den = 10 ** market["detail"]["quotePrecision"]
    base_den = 10 ** market["detail"]["basePrecision"]

    def book_at(t):
        return books[bisect_right(clocks, t) - 1]

    trail = case["trail"]
    orders = [item for item in trail if item["name"] in ("Buy", "Sell")]
    cancellations = {item["args"][0]: item for item in trail if item["name"] == "CancelOrder"}
    resting = {}
    for item in trail:
        if item["name"] == "GetOrders":
            for o in item["result"]:
                assert o["Status"] == 0 and o["DealAmount"] == 0
                resting[o["Id"]] = o
    assert set(resting) == set(cancellations)
    size = D(".03")
    guards, executions = [], []
    remaining = ZERO
    for order in orders:
        order_id = order["result"]
        side, t = order["name"], order["t"]
        limit, qty = order["args"]
        assert qty == size
        if order_id in resting:
            cancel = cancellations[order_id]
            o = resting[order_id]
            assert o["Time"] == t and o["Price"] == limit and o["Amount"] == qty
            assert o["Type"] == (side == "Sell") and o["Offset"] == 0 and cancel["result"] is True
            left, right = t - 200, cancel["t"] + 200
            prior = book_at(left)
            assert left - prior[0] <= 1000
            part = rows[bisect_left(times, left):bisect_right(times, right)]
            field, choose = (2, max) if side == "Sell" else (1, min)
            extreme_book = choose(D(row[field][0][0]) / den for row in [prior] + part if row[field])
            prints = [D(trade[2]) / den for row in part for trade in row[6] if left <= trade[0] <= right]
            extreme_print = choose(prints) if prints else None
            if side == "Sell":
                assert limit > extreme_book and (extreme_print is None or limit > extreme_print)
            else:
                assert limit < extreme_book and (extreme_print is None or limit < extreme_print)
            position_when_buying = None
            if side == "Buy":
                assert qty == remaining and remaining > 0
                read_book = book_at(t - 400)
                assert D(read_book[2][3][0]) / den == limit
                position_when_buying = str(remaining)
            guards.append({"id": order_id, "side": side, "submitted_ms": t, "canceled_ms": cancel["t"],
                           "limit": str(limit), "nearest_tape_book_extreme": str(extreme_book),
                           "nearest_tape_print_extreme": str(extreme_print) if extreme_print is not None else None,
                           "position_when_buying": position_when_buying})
            continue

        assert side == "Sell"
        quoted = book_at(t)
        fill = D(quoted[2][0][0]) / den
        display = D(quoted[2][0][1]) / base_den
        assert t - quoted[0] <= 200 and limit <= fill and display >= qty
        remaining += qty
        executions.append({"id": order_id, "submitted_ms": t, "quote_ms": quoted[0], "side": side,
                           "limit": limit, "fill": fill, "qty": qty, "recorded_bid_qty": display,
                           "fee": fill * qty * TAKER})
    assert len(executions) == (2 if coin == "BTC" else 1)
    positions = case["positions"]
    assert positions[0]["position"] == []
    for n, state in enumerate(positions[1:], start=1):
        current = state["position"]
        assert len(current) == 1 and current[0]["Type"] == 1 and current[0]["FrozenAmount"] == 0
        found = executions[n - 1]
        assert 0 < state["t"] - found["submitted_ms"] <= 2000
        near(current[0]["Amount"], size * n)
        near(current[0]["Price"], sum(r["fill"] for r in executions[:n]) / n)
    assert len(positions) == len(executions) + 1

    states, peak, max_dd = [], ZERO, ZERO
    for t, (snapshot,) in summ["Snapshots"]:
        active = [fill for fill in executions if fill["submitted_ms"] < t]
        charges = sum((fill["fee"] for fill in active), ZERO)
        exposure = sum((fill["qty"] for fill in active), ZERO)
        notional = sum((fill["qty"] * fill["fill"] for fill in active), ZERO)
        mark = snapshot["Symbols"][symbol]["Last"]
        reference = book_at(t)
        near(mark, D(reference[3]) / den)
        commission = snapshot["Assets"][0]["Commission"]
        near(charges, commission)
        margin = notional / 10
        pnl = notional - exposure * mark - charges
        if exposure:
            short = snapshot["Symbols"][symbol]["Short"]
            near(short["Margin"], margin)
            near(short["Amount"], exposure)
            near(short["Price"], notional / exposure)
            near(short["Profit"], pnl + charges)
            assert short["CloseProfit"] == 0
        assert "Long" not in snapshot["Symbols"][symbol]
        asset = snapshot["Assets"][0]
        assert asset["Funding"] == 0 and asset["Initial"] == INITIAL and asset["Currency"] == "USDT"
        near(INITIAL - margin - charges, asset["Amount"] + asset["FrozenAmount"])
        near(pnl, snapshot["PnL"])
        peak = max(peak, pnl)
        max_dd = max(max_dd, peak - pnl)
        states.append({"time_ms": t, "quote_market_mark": str(mark), "marked_pnl_usdt": str(pnl)})
    assert [s["time_ms"] for s in states] == list(range(start, end + 1, 60000))
    final_symbol = summ["Snapshots"][-1][1][0]["Symbols"][symbol]["TradeStatus"]
    assert final_symbol["BuyDealAmount"] == 0 and final_symbol["SellDealAmount"] == remaining
    return {"coin": coin, "public_market_events": bisect_left(times, end) - bisect_left(times, start),
            "source_cash_reads": case["counts"]["GetAccount"], "source_position_reads": case["counts"]["GetPosition"],
            "accepted_orders": len(orders), "modeled_taker_opening_fills": [{k: str(v) if isinstance(v, D) else v for k, v in fill.items()} for fill in executions],
            "market_cancellation_checks": guards,
            "terminal_short_qty": str(remaining), "terminal_marked_pnl_usdt": states[-1]["marked_pnl_usdt"],
            "sampled_max_marked_drawdown_usdt": str(max_dd), "actual_entry_fees_usdt": str(sum(r["fee"] for r in executions)),
            "closed_reductions": 0, "closed_win_rate": None, "closed_pnl_usdt": "0", "states": states}


def main(root, out):
    first, repeat, payload = [(root / n).read_bytes() for n in (
        "r51-5773-20m-verified-first.json", "r51-5773-20m-compatibility.json", "r51-5773-20m-input.json.gz")]
    exact, again = read(first), read(repeat)
    for a, b in zip(exact["cases"], again["cases"], strict=True):
        for k in ("Elapsed", "LoadElapsed"):
            assert a["summary"].pop(k) > 0 and b["summary"].pop(k) > 0
    assert exact == again
    job = read(gzip.decompress(payload))
    assert (job["start"], job["end"]) == (1795089600, 1795090800)
    assert exact["source"] == job["document_sha256"] and sha(job["source"].encode()) == job["source_sha256"]
    assert [c["coin"] for c in exact["cases"]] == ["BTC", "ETH"]
    markets = []
    for case in exact["cases"]:
        coin = case["coin"]
        funding = (root / (coin + "_funding.json")).read_bytes()
        data = read(funding)
        assert data["detail"]["symbol"] == coin + "_USDT.funding" and data["data"] == []
        metrics = audit(case, job["feeds"][coin], job["start"] * 1000, job["end"] * 1000)
        metrics.update({"market_providers": job["witness"][coin], "funding_request": case["req"][-1][0],
                        "funding_response_sha256": sha(funding)})
        markets.append(metrics)
    isolation = read((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in ("EACCES", "EPERM")
    report = {
        "id": 5773, "schema": "FMZ #5773 20-minute post-fill supplement",
        "source": "https://www.fmz.com/strategy/260806", "market_scope": "Binance USD-M BTCUSDT and ETHUSDT 2026-11-19 12:00–12:20 UTC, separate flat 10,000 USDT scoped accounts",
        "test_setup": "R50 reporting-only display and array-helper adaptation. Reference and execution use the recorded FMZ depth and trade tape and native engine. Quotes and available simulated fill size are independently matched. Maker/taker fee settings 0.02%/0.05%. AppContainer rejects network and out-of-directory reads.",
        "limits": "Three model fills open shorts. ETH places and cancels the opposite buy at its authored fourth bid and full short size, so the market never reaches a closing fill. Fees and sample marks reconcile, while filled reversal semantics, maker queue chronology and performance on a closed sample remain unverified.",
        "coverage": [], "results": [], "market_observations": markets,
        "proof": {"archive_sha256": job["document_sha256"], "source_sha256": job["source_sha256"],
                  "prior_60s_payload_sha256": job["parent_payload_sha256"], "extended_payload_sha256": sha(payload),
                  "first_receipt_sha256": sha(first), "repeat_receipt_sha256": sha(repeat),
                  "deterministic_except_engine_wall_clock_fields": ["Elapsed", "LoadElapsed"],
                  "worker_sha256": sha((root / "replay_5773.cjs").read_bytes()),
                  "staging_sha256": sha((root / "stage_5773.py").read_bytes()),
                  "verifier_sha256": sha(Path(__file__).read_bytes()), "engine_sha256": exact["engine"], "isolation": isolation}
    }
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("verified supplemental report", sha(out.read_bytes()))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
