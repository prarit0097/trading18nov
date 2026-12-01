"""Audit the FMZ spot inventory replay against its source, books and trade IDs."""

import csv
import gzip
import hashlib
import itertools
import json
import sys
from collections import defaultdict, deque
from datetime import UTC, datetime
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from zipfile import ZipFile

import orjson

D = Decimal
FEE = D("0.002")
SEED_QUOTE = D(50000)
SEED_ASSET = D(4)
TOLERANCE = D("1e-10")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def number(value):
    return D(str(value))


def day_of(timestamp):
    return datetime.fromtimestamp(timestamp / 1000, UTC).date().isoformat()


def confirm_source(root, receipt):
    document = root / "22.md"
    assert digest(document) == receipt["document_sha256"]
    source = (
        document.read_text(encoding="utf-8")
        .split("``` javascript\n", 1)[1]
        .split("\n```", 1)[0]
    )
    assert hashlib.sha256(source.encode()).hexdigest() == receipt["source_sha256"]
    html = (root / "author-22.html").read_text(encoding="utf-8")
    payload = html.split(".streamController.enqueue(", 1)[1]
    entries = json.loads(json.JSONDecoder().raw_decode(payload)[0])
    args = next(
        json.loads(item)
        for item in entries
        if isinstance(item, str) and item.startswith('[["_StopWin"')
    )
    assert (
        {entry[0]: entry[3] for entry in args}
        == receipt["params"]
        == {
            "_StopWin": 500,
            "_StopLoss": 500,
            "_FirstAmount": 0.01,
            "_MaxGear": 8,
        }
    )
    assert receipt["wallet"] == [50000, 4] and number(receipt["fee_per_side"]) == FEE


def decisions(rows, run):
    active, now, opening, amount, gear = deque(run["calls"]), rows[0][0], 0.0, 0.0, 0
    counts = {
        "winning_trigger_closes": 0,
        "adverse_trigger_closes": 0,
        "max_gear_adverse_samples": 0,
    }

    def call(side, quantity, at, trigger_bid=None):
        observed = active.popleft()
        info = observed["indicators"]
        assert (
            observed["start"] == at
            and observed["amount"] == quantity
            and info["side"] == side
        )
        assert info["gear"] == gear and info["state"] == {
            "price": opening,
            "amount": amount,
        }
        if trigger_bid is not None:
            assert info["bid"] == trigger_bid
        return observed

    for timestamp, arrival, bid, _, _, _ in rows:
        if timestamp < now:
            continue
        assert timestamp == now and 0 <= now - arrival < 2000
        if amount == 0:
            entry = call("Sell", 0.01, now, bid)
            opening, amount, now = (
                entry["outcome"]["price"],
                entry["outcome"]["amount"],
                entry["end"],
            )
        elif bid < opening - 500:
            exit_ = call("Buy", amount, now, bid)
            counts["winning_trigger_closes"] += 1
            opening, amount, gear, now = 0.0, 0.0, 0, exit_["end"]
        elif bid > opening + 500:
            if gear < 8:
                exit_ = call("Buy", amount, now, bid)
                entry = call("Sell", 2 * amount, exit_["end"])
                counts["adverse_trigger_closes"] += 1
                opening, amount, gear, now = (
                    entry["outcome"]["price"],
                    entry["outcome"]["amount"],
                    gear + 1,
                    entry["end"],
                )
            else:
                counts["max_gear_adverse_samples"] += 1
        now += 500
    assert not active and now == run["finished"]
    assert run["source_gear"] == gear and run["source_hold"] == {
        "price": opening,
        "amount": amount,
    }
    return counts


def compare_raw_books(archive_root, symbol, snapshots):
    count = 0
    for day, targets in sorted(snapshots.items()):
        wanted = deque(sorted(targets.items()))
        books, last = ({}, {}), None
        with (
            ZipFile(archive_root / f"{day}_{symbol}_ob200.data.zip") as archive,
            archive.open(archive.namelist()[0]) as stream,
        ):
            for line in stream:
                entry = orjson.loads(line)
                while wanted and wanted[0][0] < entry["ts"]:
                    time, target = wanted.popleft()
                    assert last is not None and last <= time
                    bid, ask = max(books[0]), min(books[1])
                    assert [
                        last,
                        float(bid),
                        float(books[0][bid]),
                        float(ask),
                        float(books[1][ask]),
                    ] == target
                    count += 1
                if not wanted:
                    break
                for side, key in zip(books, ("b", "a"), strict=True):
                    if entry["type"] == "snapshot":
                        side.clear()
                    for price, qty in entry["data"][key]:
                        p, q = D(price), D(qty)
                        if q:
                            side[p] = q
                        else:
                            side.pop(p, None)
                last = entry["ts"]
        assert not wanted
    return count


def verify_fills(root, archive_root, run, rows):
    orders = {o["id"]: o for o in run["orders"]}
    cancels = {c["id"]: c for c in run["cancels"]}
    maker_ids, prints, books = defaultdict(set), {}, defaultdict(dict)
    for fill in run["fills"]:
        if fill["role"] == "maker":
            maker_ids[day_of(fill["time"])].add(fill["print_id"])
    for archive in run["prints"]:
        path = root / archive["file"]
        assert digest(path) == archive["sha256"]
        day = path.name.split("_", 1)[1][:10]
        if day in maker_ids:
            with gzip.open(path, "rt", newline="") as stream:
                for row in csv.DictReader(stream):
                    if int(row["id"]) in maker_ids[day]:
                        prints[day, int(row["id"])] = row

    by_call, quantity, used = defaultdict(list), defaultdict(D), defaultdict(D)
    chron = []
    for fill in run["fills"]:
        order = orders[fill["order"]]
        t, p, q = fill["time"], number(fill["price"]), number(fill["size"])
        side, limit = order["side"], number(order["price"])
        assert q > 0 and (p - limit) * side <= 0 and t >= order["time"]
        assert abs(p * q * FEE - number(fill["fee"])) < TOLERANCE
        if fill["role"] == "taker":
            sample = rows[(t - rows[0][0]) // 500]
            assert t == order["time"] == sample[0] and fill["observed_book"] == sample
            level = 4 if side == 1 else 2
            assert p == number(sample[level])
            key = (sample[1], side, p)
            used[key] += q
            assert used[key] <= number(sample[level + 1]) + TOLERANCE
            books[day_of(t)][t] = sample[1:]
        else:
            assert fill["role"] == "maker" and t > order["time"] and p == limit
            key = (day_of(t), fill["print_id"])
            row = prints[key]
            assert int(row["timestamp"]) == t and row["rpi"] == "0"
            assert (
                row["side"] == ("sell" if side == 1 else "buy")
                and (D(row["price"]) - p) * side < 0
            )
            used[key] += q
            assert used[key] <= D(row["volume"]) + TOLERANCE
        if order["id"] in cancels:
            assert t <= cancels[order["id"]]["time"]
        quantity[order["id"]] += q
        by_call[order["call"]].append((p, q, side))
        chron.append((t, p, q, side))

    for oid, order in orders.items():
        remainder = number(order["requested"]) - quantity[oid]
        expected = number(cancels.get(oid, {}).get("unfilled", order["left"]))
        assert abs(remainder - expected) < TOLERANCE
    assert all(f[0] <= g[0] for f, g in itertools.pairwise(chron))
    return (
        by_call,
        chron,
        compare_raw_books(archive_root, run["symbol"], books),
        len(prints),
    )


def max_drawdown(returns):
    value = high = loss = D(0)
    for pnl in returns:
        value += pnl
        high = max(high, value)
        loss = max(loss, high - value)
    return loss


def accounts(run, rows, by_call, chron):
    closed = []
    opening = deque()
    for call in run["calls"]:
        fills = by_call[call["id"]]
        action = call["indicators"]["side"]
        qty = sum(q for _, q, _ in fills)
        value = sum(p * q for p, q, _ in fills)
        assert abs(qty - number(call["outcome"]["amount"])) < D("0.000100001")
        fee_factor = 1 - FEE if action == "Sell" else 1 + FEE
        dp4 = D("0.0001")
        balance_difference = (value * fee_factor).quantize(dp4, rounding=ROUND_DOWN)
        template_price = (
            balance_difference / number(call["outcome"]["amount"])
        ).quantize(dp4, rounding=ROUND_DOWN)
        assert number(call["outcome"]["price"]) == template_price
        if action == "Sell":
            assert all(s == -1 for _, _, s in fills)
            opening = deque((p, q) for p, q, _ in fills)
            continue
        gross = fee = matched_size = D(0)
        for exit_, remaining, side in fills:
            assert side == 1
            while opening and remaining > TOLERANCE:
                entry, available = opening.popleft()
                q = min(available, remaining)
                gross += q * (entry - exit_)
                fee += q * (entry + exit_) * FEE
                matched_size += q
                remaining -= q
                if available > q:
                    opening.appendleft((entry, available - q))
        assert matched_size > 0
        closed.append((gross, fee, matched_size))

    cash, base, high, marked_dd = SEED_QUOTE, SEED_ASSET, D(0), D(0)
    events = deque(chron)
    marked = D(0)
    for t, _, bid, _, ask, _ in rows:
        while events and events[0][0] <= t:
            _, price, amount, side = events.popleft()
            base += amount * side
            cash -= price * amount * (side + FEE)
        delta = base - SEED_ASSET
        marked = cash - SEED_QUOTE + delta * number(ask if delta < 0 else bid)
        high = max(high, marked)
        marked_dd = max(marked_dd, high - marked)
    assert not events and abs(cash - number(run["ending"]["cash"])) < D("1e-8")
    assert abs(base - number(run["ending"]["stock"])) < TOLERANCE
    initial = SEED_QUOTE + SEED_ASSET * (number(rows[0][2]) + number(rows[0][4])) / 2
    gross, fees = (
        sum((a for a, _, _ in closed), D(0)),
        sum((b for _, b, _ in closed), D(0)),
    )
    gross_dd = max_drawdown(x[0] for x in closed)
    net_dd = max_drawdown(a - b for a, b, _ in closed)
    return (
        gross,
        fees,
        gross_dd,
        net_dd,
        initial,
        closed,
        marked,
        marked_dd,
        base - SEED_ASSET,
    )


def main(root, archive_root, output):
    first = root / "replay-22-first.json"
    assert first.read_bytes() == (root / "replay-22-repeat.json").read_bytes()
    receipt = json.loads(first.read_bytes())
    confirm_source(root, receipt)
    results, evidence = [], []
    for run in receipt["runs"]:
        tape = root / f"bbo-{run['symbol']}.json.gz"
        assert digest(tape) == run["book"]["sha256"]
        rows = orjson.loads(gzip.decompress(tape.read_bytes()))["rows"]
        for archive in run["book"]["archives"]:
            assert digest(archive_root / archive["file"]) == archive["sha256"]
        counts = decisions(rows, run)
        calls, flow, books, maker = verify_fills(root, archive_root, run, rows)
        gross, fees, gross_dd, net_dd, seed, closed, marked, peak, delta = accounts(
            run, rows, calls, flow
        )
        assert (
            len(closed)
            == counts["winning_trigger_closes"] + counts["adverse_trigger_closes"]
        )
        successes = sum(g > f for g, f, _ in closed)
        results.append(
            {
                "id": 22,
                "group": "FMZ spot inventory rotation / recorded market",
                "period": "2025-04-29 04:00 to 2025-05-02 23:58 UTC",
                "market": f"Bybit {run['symbol']} spot",
                "currency": "USDT",
                "interval": "500 ms causal market snapshots and signed resting fills",
                "exit": "Published 500-unit thresholds / matched source buyback calls",
                "trades": len(closed),
                "unsettled": int(abs(delta) > TOLERANCE),
                "gross_wins": sum(g > 0 for g, _, _ in closed),
                "fee_wins": successes,
                "net_wins": successes,
                "gross": float(gross),
                "fees": float(fees),
                "after_fees": float(gross - fees),
                "net": float(gross - fees),
                "execution": 0.0,
                "funding": 0.0,
                "gross_dd": float(gross_dd),
                "fee_dd": float(net_dd),
                "net_dd": float(net_dd),
                "net_dd_pct": float(net_dd / seed),
            }
        )
        evidence.append(
            {
                "symbol": run["symbol"],
                "orders": len(run["orders"]),
                "fills": len(run["fills"]),
                "matched_raw_books": books,
                "maker_prints": maker,
                "terminal_gear": run["source_gear"],
                "terminal_source_hold": run["source_hold"],
                "base_change_from_seed": str(delta),
                "all_fills_ending_mark_usdt": str(marked),
                "all_fills_500ms_marked_drawdown_usdt": str(peak),
                "taker_and_maker_fee_per_side": str(FEE),
                "trigger_counts": counts,
                "archived_books": run["book"],
                "archived_signed_trades": run["prints"],
            }
        )
    report = {
        "schema": "FMZ spot inventory historical replay",
        "coverage": [
            [
                22,
                "Tested · recorded spot inventory rotation and doubling limit",
                "The original four source defaults and FMZ spot library ran on BTC/USDT and ETH/USDT archives. Matched BTC buybacks, open maximum-gear inventory, and an ETH sale without a close are all documented. These are modeled spot inventory paths.",
            ]
        ],
        "results": results,
        "cases": evidence,
        "proof": {
            **{k: v for k, v in receipt.items() if k != "runs"},
            "receipt_sha256": digest(first),
            "verifier_sha256": digest(Path(__file__)),
            "public_author": "https://www.fmz.com/strategy/113986",
            "library": "https://www.fmz.com/bbs-topic/483",
        },
        "scope": "Publisher specifies the four numeric strategy arguments and leaves date, venue, cash, inventory and live latency unspecified. The modeled source sells owned spot inventory with 4 base units and 50,000 USDT per market. Source library uses direct mode and 500ms retry. The simulated fees are 0.20% in USDT on each execution. Closed values pair each authored sell with its buyback, allocating the smallest actual matched size. Unmatched base remains in the wallet and its impact appears in incremental marked P&L and drawdown. The archived source never closes automatically on the adverse branch after gear eight. The run authorizes no live orders.",
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    for row, case in zip(results, evidence, strict=True):
        print(
            row["market"],
            row["trades"],
            row["net"],
            case["all_fills_ending_mark_usdt"],
            case["all_fills_500ms_marked_drawdown_usdt"],
        )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
