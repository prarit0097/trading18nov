"""Verify the source's two modes and reconcile the recorded spot hedge replay."""

import csv
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict, deque
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import orjson

ASSETS = ("BTCUSDT", "ETHUSDT")
D = Decimal
FEE = D("0.002")
FUNDING = D(0)
STARTING_CASH = D(50000)
INITIAL = (D(0), D(15))
HOUR = 3600000


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def decimal(value):
    return D(str(value))


def verify_decisions(books, calls, start):
    prev_hour, total, divisor, held = start, 0.0, 1, False
    rates = []
    active_calls = iter((calls[:2], calls[2:]))
    current = next(active_calls, None)
    resume = start
    for btc, eth in zip(books[0], books[1], strict=True):
        now = btc[0]
        assert now == eth[0]
        if now < resume:
            continue
        assert 0 <= now - btc[1] < 2000 and 0 <= now - eth[1] < 2000
        ratio = ((btc[2] + btc[4]) / 2 * 0.998) / ((eth[2] + eth[4]) / 2 * 1.002)
        if now - prev_hour > HOUR:
            rates.append(ratio)
            prev_hour += HOUR
            total, divisor = 0.0, 1
        else:
            total += ratio
            divisor += 1
            if rates:
                rates[-1] = total / divisor
        if len(rates) <= 60:
            continue
        fast = [sum(rates[-11:-1]) / 10, sum(rates[-10:]) / 10]
        slow = [sum(rates[-61:-1]) / 60, sum(rates[-60:]) / 60]
        if not (
            (fast[0] > slow[0] and fast[1] < slow[1])
            if held
            else (fast[0] < slow[0] and fast[1] > slow[1])
        ):
            continue
        first, second = current
        assert first["start"] == now and second["start"] == first["end"]
        assert [first["asset"], second["asset"]] == [1, 0]
        assert all(
            math.isclose(a, b, abs_tol=1e-10)
            for a, b in zip(fast, first["indicators"]["sma_10"], strict=True)
        )
        assert all(
            math.isclose(a, b, abs_tol=1e-10)
            for a, b in zip(slow, first["indicators"]["sma_60"], strict=True)
        )
        if not held:
            expected = (
                math.trunc(
                    first["outcome"]["price"]
                    * first["outcome"]["amount"]
                    / btc[4]
                    * 100
                )
                / 100
            )
            assert first["amount"] == 5 and second["amount"] == expected
        else:
            assert first["amount"] == calls[0]["outcome"]["amount"]
            assert second["amount"] == calls[1]["amount"]
        resume = second["end"] + 500
        held = not held
        current = next(active_calls, None)
    assert current is None and not held


def raw_books(root, snapshots):
    matched = 0
    for asset, symbol in enumerate(ASSETS):
        targets = deque(sorted(snapshots[asset].items()))
        bids, asks = {}, {}
        observed = -1
        with (
            ZipFile(root / f"2025-05-02_{symbol}_ob200.data.zip") as archive,
            archive.open(archive.namelist()[0]) as stream,
        ):
            for line in stream:
                event = orjson.loads(line)
                while targets and targets[0][0] < event["ts"]:
                    timestamp, expected = targets.popleft()
                    best_bid, best_ask = max(bids), min(asks)
                    assert [
                        observed,
                        float(best_bid),
                        float(bids[best_bid]),
                        float(best_ask),
                        float(asks[best_ask]),
                    ] == expected
                    assert observed <= timestamp
                    matched += 1
                if not targets:
                    break
                if event["type"] == "snapshot":
                    bids.clear()
                    asks.clear()
                for side, key in ((bids, "b"), (asks, "a")):
                    for price, size in event["data"][key]:
                        price, size = D(price), D(size)
                        if size:
                            side[price] = size
                        else:
                            side.pop(price, None)
                observed = event["ts"]
        assert not targets
    return matched


def check_fills(root, run, books, start):
    orders = {o["id"]: o for o in run["orders"]}
    cancellations = {c["id"]: c for c in run["cancels"]}
    requested_prints = [set(), set()]
    for row in run["fills"]:
        if row["role"] == "maker":
            requested_prints[orders[row["order"]]["asset"]].add(row["print_id"])
    raw_prints = []
    for asset, symbol in enumerate(ASSETS):
        with gzip.open(
            root / f"{symbol}_2025-05-02.csv.gz", "rt", newline=""
        ) as stream:
            raw_prints.append(
                {
                    int(row["id"]): row
                    for row in csv.DictReader(stream)
                    if int(row["id"]) in requested_prints[asset]
                }
            )

    books_at_orders = [{}, {}]
    consumed_depth, consumed_prints, filled = (
        defaultdict(D),
        defaultdict(D),
        defaultdict(D),
    )
    lots = {0: deque(), 1: deque()}
    cash, inventory = [STARTING_CASH, STARTING_CASH], list(INITIAL)
    gross = fees = D(0)
    for row in run["fills"]:
        order = orders[row["order"]]
        asset, side, time_t = order["asset"], order["side"], row["time"]
        size, price = decimal(row["size"]), decimal(row["price"])
        limit = decimal(order["price"])
        assert (price - limit) * side <= 0 and time_t >= order["time"]
        fee = size * price * FEE
        assert abs(decimal(row["fee"]) - fee) < D("1e-12")
        if row["role"] == "taker":
            sample = books[asset][(time_t - start) // 500]
            assert (
                time_t == order["time"] == sample[0] and row["observed_book"] == sample
            )
            level = 4 if side == 1 else 2
            assert price == decimal(sample[level])
            key = (asset, side, sample[1], price)
            consumed_depth[key] += size
            assert consumed_depth[key] <= decimal(sample[level + 1]) + D("1e-12")
            books_at_orders[asset][time_t] = sample[1:]
        else:
            assert row["role"] == "maker" and time_t > order["time"] and price == limit
            print_ = raw_prints[asset][row["print_id"]]
            assert time_t == int(print_["timestamp"]) and print_["rpi"] == "0"
            assert print_["side"] == ("sell" if side == 1 else "buy")
            assert (D(print_["price"]) - limit) * side < 0
            key = (asset, row["print_id"])
            consumed_prints[key] += size
            assert consumed_prints[key] <= D(print_["volume"]) + D("1e-12")
        if order["id"] in cancellations:
            assert time_t <= cancellations[order["id"]]["time"]
        filled[order["id"]] += size
        inventory[asset] += size * side
        cash[asset] -= size * price * side + fee
        assert cash[asset] >= 0 and inventory[asset] >= 0
        if order["call"] <= 2:
            lots[asset].append((size, price, side))
            continue
        remaining = size
        while remaining > D("1e-12"):
            open_size, entry, open_side = lots[asset].popleft()
            assert open_side == -side
            matched = min(remaining, open_size)
            gross += matched * (price - entry) * open_side
            fees += matched * (price + entry) * FEE
            remaining -= matched
            if open_size > matched:
                lots[asset].appendleft((open_size - matched, entry, open_side))

    for order in orders.values():
        remainder = decimal(order["requested"]) - filled[order["id"]]
        expected = decimal(cancellations.get(order["id"], {}).get("unfilled", 0))
        assert abs(remainder - expected) < D("1e-12")
    for idx, observed in enumerate(run["exposure"]):
        assert abs(cash[idx] - decimal(observed["cash"])) < D("1e-9")
        assert abs(inventory[idx] - decimal(observed["stock"])) < D("1e-12")
    assert abs(inventory[1] - D("14.99997")) < D("1e-12")
    assert abs(inventory[0]) < D("1e-12")
    return (
        gross,
        fees,
        raw_books(root, books_at_orders),
        len(consumed_prints),
        cash,
        inventory,
    )


def main(root, output):
    first = root / "replay-407-first.json"
    assert first.read_bytes() == (root / "replay-407-repeat.json").read_bytes()
    receipt = json.loads(first.read_bytes())
    default, active = receipt["runs"]
    assert (
        default["completed"]
        and default["mode"] == 0
        and default["counts"]["BOLL"] == 222959
    )
    assert not default["calls"] and not default["orders"] and not default["fills"]
    assert active["completed"] and active["mode"] == 1 and len(active["calls"]) == 4
    book_files = [root / f"bbo-{s}.json.gz" for s in ASSETS]
    books = [orjson.loads(gzip.decompress(p.read_bytes()))["rows"] for p in book_files]
    for i, asset in enumerate(ASSETS):
        assert digest(book_files[i]) == receipt["tapes"][i]["sha256"]
        assert (
            digest(root / f"{asset}_2025-05-02.csv.gz") == receipt["signed_sha256"][i]
        )
    start = receipt["tapes"][0]["start"]
    verify_decisions(books, active["calls"], start)
    gross, fees, book_count, print_count, cash, inventory = check_fills(
        root, active, books, start
    )
    net = gross - fees
    assert net < gross < 0 and book_count == 8 and print_count == 12
    period = "2025-04-29 04:00 to 2025-05-02 23:58 UTC"
    close = D(str((books[1][0][2] + books[1][0][4]) / 2))
    seed = STARTING_CASH * 2 + INITIAL[1] * close
    rows = []
    for mode, profit, cost, close_count, residue in (
        ("BOLL default", D(0), D(0), 0, 0),
        ("SMA alternative", gross, fees, 1, 1),
    ):
        adjusted = profit - cost
        rows.append(
            {
                "id": 407,
                "group": f"Original FMZ hedge / {mode}",
                "period": period,
                "market": "Bybit BTCUSDT and ETHUSDT spot",
                "currency": "USDT",
                "interval": "500ms causal paired BBO, source hour accumulator",
                "exit": (
                    "Source opposite SMA crossover / matched BTC and ETH legs"
                    if close_count
                    else "Published BOLL mode plots the ratio without trading"
                ),
                "trades": close_count,
                "unsettled": residue,
                "gross": float(profit),
                "fees": float(cost),
                "after_fees": float(adjusted),
                "net": float(adjusted),
                "execution": 0,
                "funding": float(FUNDING),
                "gross_wins": 0,
                "fee_wins": 0,
                "net_wins": 0,
                "gross_dd": float(-profit),
                "fee_dd": float(-adjusted),
                "net_dd": float(-adjusted),
                "net_dd_pct": float(-adjusted / seed),
            }
        )
    details = {
        key: receipt[key]
        for key in (
            "tapes",
            "signed_sha256",
            "signed_counts",
            "engine_sha256",
            "source_sha256",
            "document_sha256",
            "worker_sha256",
            "host_sha256",
            "template_sha256",
        )
    }
    report = {
        "schema": "FMZ recorded two-market hedge replay",
        "coverage": [
            [
                407,
                "Tested · default chart mode and recorded SMA spot rotation",
                "The unchanged BOLL default plotted and sent no orders. The exact alternative SMA branch with the published FMZ spot library completed one matched BTC/ETH rotation on archived Bybit books and signed prints, with one sub-minimum ETH residual. Publisher deployment settings were unavailable and modeled scope is explicit.",
            ]
        ],
        "results": rows,
        "scope": {
            "publisher": "https://www.fmz.com/strategy/48536",
            "template": "https://www.fmz.com/bbs-topic/483",
            "model": "Alternate historical Bybit spot market, two wallets funded with 50,000 USDT each, 15 ETH seed, immediate order admission using archived BBO size, 500ms retries, 5 units max per order, no limit slide, modeled 0.20% quote fee per fill. Remainders persist until original library cancel and can fill strictly through their limit from observed signed non-RPI trades. No private queue ranks were observed.",
            "observable": "The author only identifies BTC/ETH and the mode; venue, initial inventory and original library config are unspecified. Closed P&L allocates fees by matched leg size; retained ETH inventory is 0.00003 ETH below seed. Drawdown is measured at the closed rotation relative to starting two-wallet value.",
            "accumulator": "The source resets divisor to one and sum to zero after each hourly roll. The first partial-hour observation is divided by two, which accounts for the sharp fast/slow changes at the recorded exit. Exact source behavior was retained.",
        },
        "admissions": active["calls"],
        "verification": {
            **details,
            "receipt_sha256": digest(first),
            "stager_sha256": digest(root / "stage_r56_407_bybit.py"),
            "verifier_sha256": digest(Path(__file__)),
            "raw_order_books": book_count,
            "raw_maker_prints": print_count,
            "fill_slices": len(active["fills"]),
            "final_cash_usdt": list(map(str, cash)),
            "final_base": list(map(str, inventory)),
            "clock_start": datetime.fromtimestamp(start / 1000, UTC).isoformat(),
        },
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(rows)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
