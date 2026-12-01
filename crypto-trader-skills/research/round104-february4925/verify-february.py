"""Verify the February receipts, wallet marks and ETH offsets from the raw quote streams."""
import argparse
from collections import defaultdict
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

def quotes(path, coin, day):
    last = day
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            event, received = int(row["timestamp"]), int(row["local_timestamp"])
            assert row["exchange"] == "binance" and row["symbol"] == coin + "USDT"
            assert event <= received and last <= received < day + 86_400_000_000
            last = received
            yield received, event, D(row["bid_price"]), D(row["ask_price"]), D(row["bid_amount"]), D(row["ask_amount"])

def selected(rows, clocks):
    next_quote = next(rows)
    prior = None
    for stamp in sorted(clocks):
        while next_quote and next_quote[0] <= stamp:
            prior, next_quote = next_quote, next(rows, None)
        assert prior and stamp - prior[0] <= 15_000_000
        assert prior[3] >= prior[2] > 0 and min(prior[4:]) > 0
        yield stamp, prior
    for _ in rows:
        pass

def read_audit(folder):
    payload = (folder / "february-replay.json").read_bytes()
    report = json.loads(payload)
    run = report["exact_source_replay"]
    day = int(datetime(2022, 2, 1, tzinfo=UTC).timestamp()) * 1_000_000
    assert report["date_utc"] == "2022-02-01" and run["stop"]["reason"] == "EndReplay"
    marks = tuple(range(day + 60_000_000, day + 86_399_000_000, 2_000_000))
    assert len(marks) == run["elapsed_polls"] == 43_170
    events, fills_by_poll = run["original_order_calls"], defaultdict(list)
    assert len(events) == 7 and [e["decision_us"] for e in events] == sorted(e["decision_us"] for e in events)
    tape = {}
    for coin in ("BTC", "ETH"):
        path = folder / coin.lower() / "binance-quotes.csv.gz"
        assert sha256(path.read_bytes()).hexdigest() == report["quote_receipts"][coin]["sha256"]
        extra = {e["seek_us"] for e in events if e["asset"] == coin}
        tape[coin] = dict(selected(quotes(path, coin, day), set(marks) | extra))
    for event in events:
        asset, side = event["asset"], event["side"]
        stamp = event["seek_us"]
        assert event["state"] == "modeled_immediate_displayed_fill"
        assert stamp - event["decision_us"] == 100_000 and event["decision_us"] in range(marks[0], marks[-1] + 1, 2_000_000)
        receive, exchange_clock, bid, ask, bids, asks = tape[asset][stamp]
        assert receive == event["book_receive_us"] and exchange_clock == event["book_event_us"]
        amount, limit = D(event["amount"]), D(event["limit"])
        price, size = (ask, asks) if side == "BUY" else (bid, bids)
        assert price == D(event["displayed_price"]) and size == D(event["displayed_qty"]) >= amount
        assert price <= limit if side == "BUY" else price >= limit
        assert limit % D("0.01") == 0 and amount % D("0.00001" if asset == "BTC" else "0.0001") == 0
        assert limit * amount >= 10 and D("0.01") <= limit <= 1_000_000 and amount <= 9000
        value = price * amount
        fee = (amount if side == "BUY" else value) / 1000
        assert value == D(event["value_usdt"]) and fee == D(event["fee"])
        assert D(event["fee_usdt"]) == value / 1000
        assert event["fee_asset"] == (asset if side == "BUY" else "USDT")
        fills_by_poll[event["decision_us"]].append((asset, side, amount, value, fee))
    def mids(stamp):
        return {asset: (book[stamp][2] + book[stamp][3]) / 2 for asset, book in tape.items()}
    opening = mids(marks[0])
    held = {c: D(mark_value) / opening[c] for c, mark_value in (("BTC", 4150), ("ETH", 3850))}
    cash, peak = D(2000), D(10000)
    max_ratio, max_cash_gap = D(0), D(0)
    for stamp in marks:
        for asset, side, amount, value, fee in fills_by_poll.get(stamp, ()):
            if side == "BUY":
                held[asset] += amount - fee
                cash -= value
            else:
                held[asset] -= amount
                cash += value - fee
        mid = mids(stamp)
        mark = cash + sum((mid[asset] * held[asset] for asset in held), D(0))
        peak = max(peak, mark)
        max_ratio = max(max_ratio, (peak - mark) / peak)
        max_cash_gap = max(max_cash_gap, peak - mark)
    assert cash == D(run["retained_cash_usdt"])
    assert held == {asset: D(value) for asset, value in run["retained_holdings"].items()}
    assert abs(mark - D(run["terminal_unrealized_mark_usdt"])) < D("1e-21")
    assert abs(max_ratio - D(run["sampled_mid_mark_max_dd_pct"])) < D("1e-24")
    assert abs(max_cash_gap - D(run["sampled_mid_mark_max_dd_usdt"])) < D("1e-21")
    opening_eth = events[1]
    assert opening_eth["asset"] == "ETH" and opening_eth["side"] == "BUY"
    net_units = D(opening_eth["amount"]) - D(opening_eth["fee"])
    alloc_fee = D(opening_eth["fee_usdt"]) / net_units
    partials = report["modeled_closed_incremental_matches"]
    sell_indices = [i for i, e in enumerate(events) if e["asset"] == "ETH" and e["side"] == "SELL"]
    assert len(partials) == len(sell_indices) == 4
    gross = fee = closed_units = D(0)
    for idx, match in zip(sell_indices, partials, strict=True):
        e = events[idx]
        quantity = D(e["amount"])
        leg_gross = quantity * (D(e["displayed_price"]) - D(opening_eth["displayed_price"]))
        leg_fee = quantity * alloc_fee + D(e["fee_usdt"])
        closed_units += quantity
        assert closed_units < net_units and not match["opening_increment_fully_offset"]
        assert match["closing_fill_index"] == idx and match["opening_fill_index"] == 1
        assert D(match["unit_quantity"]) == quantity and D(match["gross_usdt"]) == leg_gross
        assert abs(D(match["fee_usdt"]) - leg_fee) < D("1e-25")
        gross += leg_gross
        fee += leg_fee
    assert sum((D(lot["remaining"]) for lot in report["unmatched_incremental_inventory"]["ETH"]), D(0)) == sum(
        (D(e["amount"]) - D(e["fee"]) for e in events if e["asset"] == "ETH" and e["side"] == "BUY"), D(0)) - closed_units
    assert not report["results"]
    return {
        "strategy_id": 4925,
        "coverage": [[4925, "Pending · February replay verifies four partial ETH offsets",
                      "The preselected February 1 quote archives supported all 43,170 polls in the historic two-asset replay. Each of seven modeled fills matched its causal quotes. Four ETH sells offset 0.0388 ETH from the first buy, which remained open, alongside the BTC sale and second ETH buy. No full opening adjustment was recovered."]],
        "results": [],
        "replay_sha256": sha256(payload).hexdigest(),
        "protocol_sha256": sha256((folder / "preregistration.md").read_bytes()).hexdigest(),
        "independent_quote_and_account_audit": {
            "polls": len(marks), "modeled_fills": len(events), "complete_opening_adjustment_offsets": 0,
            "partial_eth_offsets": len(partials), "partial_offset_eth": str(closed_units),
            "partial_gross_usdt": str(gross), "partial_fee_usdt": str(fee), "partial_net_usdt": str(gross-fee),
            "all_fills_fee_usdt_equivalent": str(sum(D(e["fee_usdt"]) for e in events)),
            "terminal_mid_mark_usdt": str(mark), "terminal_cash_usdt": str(cash),
            "sampled_wallet_drawdown_usdt": str(max_cash_gap), "sampled_wallet_drawdown_ratio": str(max_ratio),
        },
        "scope": "Offline spot sensitivity using 10 bp received-asset fees and the staged November and January static filters. Exact February exchangeInfo and the historical weighted-price filter remain unverified. The sampled wallet drawdown is diagnostic.",
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    audit = read_audit(folder)
    raw = (json.dumps(audit, indent=2, sort_keys=True) + "\n").encode()
    (folder / "february-lifecycle4925.json").write_bytes(raw)
    print(sha256(raw).hexdigest())
    print(json.dumps(audit["independent_quote_and_account_audit"]))
