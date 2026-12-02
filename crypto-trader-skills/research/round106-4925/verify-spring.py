"""Independently verify the spring quote receipts and accounting for strategy 4925."""
import argparse
from collections import defaultdict, deque
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

COINS = ("BTC", "ETH")
DAYS = ("2022-03-01", "2022-04-01", "2022-05-01")
SECOND = 1_000_000
FEE = D("0.001")

def read_quotes(path, symbol, clocks, begin):
    stamps = iter(sorted(clocks))
    stamp = next(stamps, None)
    latest, last, chosen = None, begin, {}
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance" and row["symbol"] == symbol
            event, received = int(row["timestamp"]), int(row["local_timestamp"])
            assert event <= received and last <= received < begin + 86400 * SECOND
            last = received
            while stamp is not None and stamp < received:
                chosen[stamp] = latest
                stamp = next(stamps, None)
            if stamp is not None:
                vals = [row[x] for x in ("bid_price", "ask_price", "bid_amount", "ask_amount")]
                latest = (received, event, *map(D, vals)) if all(vals) else None
    while stamp is not None:
        chosen[stamp] = latest
        stamp = next(stamps, None)
    return chosen

def usable(quote, stamp):
    return quote and 0 <= stamp - quote[0] <= 15 * SECOND and quote[3] >= quote[2] > 0 and min(quote[4:]) > 0

def decimal_equal(left, right, tolerance="1e-22"):
    assert abs(D(left) - D(right)) < D(tolerance), (left, right)

def verify_day(root, day, registry):
    directory = root / day
    path = directory / "replay.json"
    report = json.loads(path.read_bytes())
    run = report["exact_source_replay"]
    assert report["date_utc"] == day
    assert report["preregistration_sha256"] == registry["protocol_sha256"]
    assert report["published_argument_changes"] == {"symbols": "BTC,ETH", "percent": "0.4,0.4", "init_fund": 10000, "delta": 0.0025}
    assert report["initial_marked_wallet_usdt"] == {"BTC": 4150, "ETH": 3850, "USDT": 2000}
    begin = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * SECOND
    first, last = begin + 60 * SECOND, run["stop"]["timestamp_us"]
    if run["stop"]["reason"] == "EndReplay":
        assert last == begin + 86398 * SECOND and run["elapsed_polls"] == 43170
    else:
        assert run["stop"]["reason"] in {"UnresolvedFill", "InvalidBook"} and last == first + 2 * SECOND * run["elapsed_polls"]
    marks = range(first, last + 1, 2 * SECOND)
    orders = run["original_order_calls"]
    assert [e["decision_us"] for e in orders] == sorted(e["decision_us"] for e in orders)
    tape = {}
    for coin in COINS:
        q = directory / coin.lower() / "binance-quotes.csv.gz"
        sha = sha256(q.read_bytes()).hexdigest()
        source = next(r for r in registry["historical_quote_archives"] if r["symbol"] == coin + "USDT" and r["date_utc"] == day)
        assert source["sha256"] == sha == report["quote_receipts"][coin]["sha256"]
        assert source["url"] == report["quote_receipts"][coin]["url"]
        arrivals = {e["seek_us"] for e in orders if e["asset"] == coin}
        tape[coin] = read_quotes(q, coin + "USDT", set(marks) | arrivals, begin)

    mids = lambda clock: {coin: (q[clock][2] + q[clock][3]) / 2 for coin, q in tape.items()}
    starting_mark = mids(first)
    holdings = {coin: D(mark) / starting_mark[coin] for coin, mark in zip(COINS, (4150, 3850), strict=True)}
    starting = holdings.copy()
    cash = D(2000)
    cash_after = {}
    holdings_after = {}
    full = defaultdict(int)
    lots = {coin: deque() for coin in COINS}
    matches = []
    total_fees = D(0)
    fills = 0
    for index, event in enumerate(orders):
        stamp, arrival = event["decision_us"], event["seek_us"]
        assert stamp in marks and arrival - stamp == 100_000
        coin, side = event["asset"], event["side"]
        buy = side == "BUY"
        assert buy or side == "SELL"
        amount, limit = D(event["amount"]), D(event["limit"])
        assert limit % D("0.01") == 0 and D("0.01") <= limit <= 1_000_000
        step = D("0.00001" if coin == "BTC" else "0.0001")
        assert step <= amount <= 9000 and amount % step == 0 and limit * amount >= 10
        quote = tape[coin][arrival]
        state = event["state"]
        if state == "unresolved_book":
            assert not usable(quote, arrival) and index == len(orders) - 1
            continue
        assert usable(quote, arrival)
        received, venue, bid, ask, bid_size, ask_size = quote
        assert received == event["book_receive_us"] and venue == event["book_event_us"]
        price, displayed = (ask, ask_size) if buy else (bid, bid_size)
        assert D(event["displayed_price"]) == price and D(event["displayed_qty"]) == displayed
        can_execute = amount <= displayed and (price <= limit if buy else price >= limit)
        if state == "unresolved_resting_or_deeper_fill":
            assert not can_execute and index == len(orders) - 1
            continue
        assert state == "modeled_immediate_displayed_fill" and can_execute
        gross_value = amount * price
        fee = FEE * (amount if buy else gross_value)
        assert D(event["value_usdt"]) == gross_value and D(event["fee"]) == fee
        assert event["fee_asset"] == (coin if buy else "USDT") and D(event["fee_usdt"]) == gross_value * FEE
        fills += 1
        total_fees += gross_value * FEE
        units = amount - fee if buy else amount
        cash += -gross_value if buy else gross_value - fee
        holdings[coin] += units if buy else -units
        cash_after[stamp], holdings_after[stamp] = cash, holdings.copy()
        allocation = gross_value * FEE / units
        queue = lots[coin]
        while units and queue and queue[0]["buy"] != buy:
            opening = queue[0]
            quantity = min(opening["units"], units)
            gross = quantity * (price - opening["price"]) * (-1 if buy else 1)
            allocated_fee = quantity * (opening["fee"] + allocation)
            assert opening["index"] < index
            opening["units"] -= quantity
            units -= quantity
            finished = opening["units"] == 0
            matches.append((coin, opening["index"], index, quantity, gross, allocated_fee, finished))
            if finished:
                queue.popleft()
                full[coin] += 1
        if units:
            queue.append({"index": index, "buy": buy, "units": units, "price": price, "fee": allocation})

    claimed = report["modeled_closed_incremental_matches"]
    for (coin, entry, exit_, qty, gross, fee, finished), check in zip(matches, claimed, strict=True):
        assert (coin, entry, exit_, finished) == (check["symbol"], check["opening_fill_index"], check["closing_fill_index"], check["opening_increment_fully_offset"])
        assert D(check["unit_quantity"]) == qty and D(check["gross_usdt"]) == gross
        decimal_equal(fee, check["fee_usdt"])
        decimal_equal(gross-fee, check["net_usdt"])
    for coin in COINS:
        assert [(lot["index"], lot["units"]) for lot in lots[coin]] == [
            (lot["index"], D(lot["remaining"])) for lot in report["unmatched_incremental_inventory"][coin]]
    assert cash == D(run["retained_cash_usdt"])
    for c in COINS:
        decimal_equal(holdings[c], run["retained_holdings"][c])
    current_cash, pos = D(2000), starting.copy()
    peak, drawdown, drawdown_value = D(10000), D(0), D(0)
    terminal = None
    for stamp in marks:
        current_cash = cash_after.get(stamp, current_cash)
        pos = holdings_after.get(stamp, pos)
        if not all(usable(tape[c][stamp], stamp) for c in COINS):
            assert stamp == last and run["terminal_unrealized_mark_usdt"] is None
            continue
        mark = current_cash + sum((pos[c] * price for c, price in mids(stamp).items()), D(0))
        peak = max(mark, peak)
        drawdown = max(drawdown, (peak - mark) / peak)
        drawdown_value = max(drawdown_value, peak - mark)
        if stamp == last:
            terminal = mark
    if terminal is not None:
        decimal_equal(terminal, run["terminal_unrealized_mark_usdt"])
    decimal_equal(drawdown, run["sampled_mid_mark_max_dd_pct"])
    decimal_equal(drawdown_value, run["sampled_mid_mark_max_dd_usdt"])
    totals = defaultdict(lambda: [0,D(0),D(0)])
    for coin, _, _, _, gross, fee, _ in matches:
        totals[coin][0] += 1
        totals[coin][1] += gross
        totals[coin][2] += fee
    return {
        "date_utc": day, "sha256": sha256(path.read_bytes()).hexdigest(),
        "stop": run["stop"], "polls": run["elapsed_polls"],
        "order_intents": len(orders), "modeled_fills": fills, "complete_offsets": dict(full),
        "matched_legs": {coin: {"count": count, "gross_usdt": str(gross), "allocated_fee_usdt": str(fee),
                                 "net_usdt": str(gross - fee)} for coin, (count, gross, fee) in totals.items()},
        "all_fill_fees_usdt_equivalent": str(total_fees),
        "wallet_drawdown_ratio": str(drawdown), "wallet_drawdown_usdt": str(drawdown_value),
        "terminal_mid_mark_usdt": str(terminal) if terminal is not None else None,
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch",type=Path)
    p.add_argument("registry",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    registry = json.loads(args.registry.read_bytes())
    sessions = [verify_day(args.scratch, day, registry) for day in DAYS]
    output = {"strategy_id": 4925, "sessions": sessions, "results": [],
              "scope": "Offline top-of-book replay under the prior static-filter and spot fee assumptions."}
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(sessions))
