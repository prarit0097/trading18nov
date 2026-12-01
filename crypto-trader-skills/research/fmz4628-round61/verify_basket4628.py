"""Independently replay the source schedule, shared BTC cash, and FIFO closes."""

import csv
import gzip
import json
from bisect import bisect_right
from collections import defaultdict, deque
from decimal import Decimal as D
from itertools import accumulate

import orjson

from stage_basket4628 import ROOT, sha

ZERO = D(0)
EPS = D("1e-10")


def dec(x):
    return D(str(x))


def close(x, y):
    assert abs(dec(x) - dec(y)) < EPS, (x, y)


def drawdown(values):
    peak = maximum = ZERO
    for v in values:
        peak = max(peak, v)
        maximum = max(maximum, peak - v)
    return maximum


def trim(amount, step):
    return amount // step * step


def find(tapes, key, time):
    rows = tapes[key]
    idx = bisect_right(rows, time, key=lambda r: r[0])
    assert idx > 0
    return rows[idx - 1]


def settle(lots, amount, price, fee):
    requested, earned, costs = amount, ZERO, fee
    while requested:
        qty, basis, accrued, initial = lots.popleft()
        units = min(qty, requested)
        piece = accrued * units / qty
        earned += units * (price - basis)
        costs += piece
        if qty > units:
            lots.appendleft((qty - units, basis, accrued - piece, initial))
        requested -= units
    return earned, costs


def case_metrics(job, case, needed):
    coins = job["coins"]
    books = {c: job["markets"][c]["tape"] for c in coins}
    stocks, lots = {}, {}
    time = job["start_us"]
    cash, fee_sum = D(1), ZERO
    fee_rate = dec(job["fee_bps"]) / 10000
    gross_closes, closed_costs, gross_marks, net_marks = [], [], [], []
    marks, account_calls, reads, decisions, executed, actions = (
        iter(case[k])
        for k in ("marks", "accounts", "reads", "orders", "filled", "acts")
    )
    for coin, weight in zip(coins, case["opening"]["weights"], strict=True):
        price = dec(find(books[coin], "trades", time)[2])
        step = dec(job["markets"][coin]["quantity_lattice"])
        amt = trim(dec(weight) / price, step)
        proof_amt, proof_price = case["opening"]["assets"][coin]
        close(proof_amt, amt)
        close(proof_price, price)
        stocks[coin] = amt
        cash -= amt * price
        lots[coin] = deque([(amt, price, ZERO, True)])
    close(case["opening"]["cash"], cash)

    def capture(coin, what):
        point = find(books[coin], what, time)
        needed[(coin, what)][time] = point
        return point

    def balance_read(coin):
        at, asset, quote, stock = next(account_calls)
        assert (at, asset) == (time, coin)
        close(quote, cash)
        close(stock, stocks[coin])

    class Stop(Exception):
        pass

    def sleep(us):
        nonlocal time
        expected = [dec(capture(coin, "trades")[2]) for coin in coins]
        equity = cash + sum(stocks[c] * p for c, p in zip(coins, expected, strict=True))
        mark = next(marks)
        assert mark[0] == time
        for a, b in zip(
            mark[1:], [equity, cash, *expected, *stocks.values()], strict=True
        ):
            close(a, b)
        net_marks.append(equity - 1)
        gross_marks.append(equity - 1 + fee_sum)
        time += us
        if time >= job["end_us"]:
            raise Stop

    try:
        while True:
            balance_read(coins[0])
            valuations = []
            total = cash
            for coin in coins:
                balance_read(coin)
                quote = capture(coin, "quotes")
                trade = capture(coin, "trades")
                assert next(reads) == [
                    time,
                    coin,
                    quote[0],
                    quote[2],
                    quote[3],
                    trade[0],
                    trade[2],
                    trade[3],
                ]
                value = stocks[coin] * dec(trade[2])
                valuations.append((coin, value, dec(quote[2]), dec(quote[3])))
                total += value
                sleep(1_000_000)
            for coin, value, bid, ask in valuations:
                target = total * D("0.25")
                if value > target * D("1.1"):
                    sign, limit = -1, bid
                elif value < target * D("0.9"):
                    sign, limit = 1, ask
                else:
                    continue
                order = next(decisions)
                assert (order["now"], order["coin"], order["side"]) == (
                    time,
                    coin,
                    sign,
                )
                assert next(actions) == ["send", time, order["id"]]
                request = abs(target - value) / limit
                step = dec(job["markets"][coin]["quantity_lattice"])
                quantity = trim(request + D("1e-12"), step)
                close(order["limit"], limit)
                close(order["requested"], request)
                close(order["qty"], quantity)
                blocked = None
                if quantity <= 0 or quantity * limit < dec(job["min_order_btc"]):
                    blocked = "modeled minimum"
                elif (
                    sign > 0 and quantity * limit * (1 + fee_rate) > cash + D("1e-12")
                ) or (sign < 0 and quantity > stocks[coin] + D("1e-12")):
                    blocked = "shared wallet balance"
                assert order.get("reject") == blocked
                if blocked:
                    continue
                book = capture(coin, "book_snapshot_5")
                gross_order, paid_order, gross_sale_quantity = ZERO, ZERO, ZERO
                for price, available in book[3 if sign == 1 else 2]:
                    price, available = dec(price), dec(available)
                    if quantity <= EPS or (price - limit) * sign > D("1e-12"):
                        break
                    take = min(quantity, available)
                    if take <= 0:
                        continue
                    fees = take * price * fee_rate
                    receipt = next(executed)
                    assert (
                        receipt[:4] == [order["id"], time, coin, sign]
                        and receipt[7] == book[0]
                    )
                    for a, b in zip(
                        [*receipt[4:7], receipt[8]],
                        [price, take, fees, available],
                        strict=True,
                    ):
                        close(a, b)
                    cash -= take * price * sign + fees
                    fee_sum += fees
                    stocks[coin] += sign * take
                    if sign == 1:
                        lots[coin].append((take, price, fees, False))
                    else:
                        earned, accrued = settle(lots[coin], take, price, fees)
                        gross_order += earned
                        paid_order += accrued
                        gross_sale_quantity += take
                    quantity -= take
                if gross_sale_quantity:
                    gross_closes.append(gross_order)
                    closed_costs.append(paid_order)
                close(quantity, order["left"])
                if quantity > EPS:
                    action, at, order_id, left = next(actions)
                    assert (action, at, order_id) == ("cancel", time, order["id"])
                    close(left, quantity)
                    sleep(300_000)
            sleep(10_000_000)
    except Stop:
        pass

    assert all(
        next(it, None) is None
        for it in (marks, account_calls, reads, decisions, executed, actions)
    )
    assert set(stocks) == set(case["end_stock"])
    for asset, held in stocks.items():
        close(held, case["end_stock"][asset])
        close(held, sum(entry[0] for entry in lots[asset]))
    close(cash, case["end_cash"])
    closed = [
        gross - cost for gross, cost in zip(gross_closes, closed_costs, strict=True)
    ]
    net_dd = drawdown(accumulate(closed))
    metrics = {
        "id": 4628,
        "group": f"Authored FMZ shared BTC basket / {case['name']}",
        "market": "Binance ETH/BTC, LTC/BTC and BNB/BTC",
        "period": "2021-05-01 00:10–06:10 UTC",
        "interval": "1s adapter reads, 10s loop delay, immediate cancel",
        "exit": "FIFO allocation reductions aggregated per executed sell order",
        "quote_currency": "BTC",
        "trades": len(closed),
        "unsettled": sum(not l[3] for coin in lots.values() for l in coin),
        "gross": float(sum(gross_closes)),
        "fees": float(sum(closed_costs)),
        "after_fees": float(sum(closed)),
        "net": float(sum(closed)),
        "gross_dd": float(drawdown(accumulate(gross_closes))),
        "fee_dd": float(net_dd),
        "net_dd": float(net_dd),
        "net_dd_pct": float(net_dd),
        "gross_wins": sum(g > 0 for g in gross_closes),
        "fee_wins": sum(v > 0 for v in closed),
        "net_wins": sum(v > 0 for v in closed),
        "execution": 0,
        "funding": 0,
    }
    audit = {
        "scenario": case["name"],
        "seed": case["opening"],
        "submissions": len(case["orders"]),
        "fill_slices": len(case["filled"]),
        "cancellations": sum(a[0] == "cancel" for a in case["acts"]),
        "all_fees_btc": float(fee_sum),
        "marked_gross_btc": float(gross_marks[-1]),
        "marked_pnl_btc": float(net_marks[-1]),
        "marked_dd_btc": float(drawdown(net_marks)),
        "cash_btc": float(cash),
        "assets": {c: str(q) for c, q in stocks.items()},
    }
    return metrics, audit


def raw_rows(path, kind):
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            t, exchange = int(row["local_timestamp"]), int(row["timestamp"])
            if kind == "trades":
                yield [t, exchange, float(row["price"]), row["id"]]
            elif (
                kind == "quotes"
                and row["bid_price"]
                and row["ask_price"]
                and dec(row["bid_price"]) < dec(row["ask_price"])
            ):
                yield [t, exchange, float(row["bid_price"]), float(row["ask_price"])]
            elif kind == "book_snapshot_5":
                bid, ask = (
                    [
                        [
                            float(row[f"{side}[{i}].price"]),
                            float(row[f"{side}[{i}].amount"]),
                        ]
                        for i in range(5)
                        if row[f"{side}[{i}].price"]
                    ]
                    for side in ("bids", "asks")
                )
                if bid and ask and bid[0][0] < ask[0][0]:
                    yield [t, exchange, bid, ask]


def verify_raw(job, requested):
    hits = 0
    for (coin, kind), witnessed in requested.items():
        m = job["markets"][coin]["proof"][kind]
        file = ROOT / m["file"]
        assert sha(file) == m["sha256"]
        cuts = iter(sorted(witnessed))
        cutoff, previous = next(cuts), None
        for row in raw_rows(file, kind):
            while cutoff is not None and row[0] > cutoff:
                assert previous == witnessed[cutoff], (coin, kind, cutoff)
                hits += 1
                cutoff = next(cuts, None)
            if cutoff is None:
                break
            previous = row
        assert cutoff is None
    return hits


def main():
    tape = ROOT / "basket4628-tape.json.gz"
    first, repeat = (ROOT / f"basket4628-{name}.json" for name in ("first", "repeat"))
    assert sha(first) == sha(repeat)
    job = orjson.loads(gzip.decompress(tape.read_bytes()))
    data = json.loads(first.read_bytes())
    assert data["tape_sha256"] == sha(tape) and data["worker_sha256"] == sha(
        ROOT / "replay_basket4628.cjs"
    )
    requested = defaultdict(dict)
    results, audits = [], []
    for case in data["cases"]:
        row, proof = case_metrics(job, case, requested)
        results.append(row)
        audits.append(proof)
        print(row, proof, flush=True)
    hits = verify_raw(job, requested)
    assert any(r["trades"] for r in results)
    report = {
        "coverage": [
            [
                4628,
                "Tested · original three-asset BTC basket and shared quote wallet",
                "Unchanged authored basket, original equal target weights and tolerance bands ran on date-aligned Binance ETH/BTC, LTC/BTC and BNB/BTC market events with one shared BTC quote wallet. The near-target start had no orders and an explicitly imbalanced start completed a reallocation sale.",
            ]
        ],
        "results": results,
        "case_audits": audits,
        "independent_raw_selections": hits,
        "scope": "The publisher specifies one exchange object per asset and no exact baseline venue, dates or weights. Two alternate starting books each mark to one BTC. Fees are modeled as 10 bp of executed BTC notional. Trade admission uses the observed size lattice and modeled 0.0001 BTC minimum. Visible crossing depth alone is executed and every remaining order is immediately canceled as the source directs. Closed net only scores executed sells against seeded or subsequent FIFO cost. Marked net includes all cash, inventory and all fees. Aggregate preallocation inventory was not retrospectively selected for profit.",
        "source": {k: v for k, v in job["source"].items() if k != "code"},
        "markets": {
            coin: {k: v for k, v in info.items() if k != "tape"}
            for coin, info in job["markets"].items()
        },
        "hashes": {
            "receipt": sha(first),
            "input": data["tape_sha256"],
            "worker": data["worker_sha256"],
            "stager": sha(ROOT / "stage_basket4628.py"),
            "verifier": sha(ROOT / "verify_basket4628.py"),
        },
    }
    path = ROOT / "fmz-native-round61-4628-btc-basket.json"
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print("Verified", hits, "historical capture selections", sha(path), flush=True)


if __name__ == "__main__":
    main()
