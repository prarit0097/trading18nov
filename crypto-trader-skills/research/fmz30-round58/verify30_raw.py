"""Audit staged quote decisions and used signed trade messages against raw CSVs."""

import csv
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path

import orjson

ATOM = 10**8


def raw_quotes(file, start, step, planned):
    with gzip.open(file, "rt", encoding="ascii", newline="") as source:
        rows = iter(csv.DictReader(source))
        current, previous = next(rows, None), None
        for tick, expected in enumerate(planned):
            end = start + tick * step
            while current is not None and int(current["local_timestamp"]) <= end:
                previous, current = current, next(rows, None)
            if previous is None:
                assert expected is None
                continue
            assert expected is not None
            local, exchange = (
                int(previous["local_timestamp"]),
                int(previous["timestamp"]),
            )
            bid, ask, bid_qty, ask_qty = (
                int(Decimal(previous[field]) * ATOM)
                for field in ("bid_price", "ask_price", "bid_amount", "ask_amount")
            )
            assert expected == [local, exchange, bid, ask, bid_qty, ask_qty]


def raw_trades(file, venue, needed):
    seen = set()
    with gzip.open(file, "rt", encoding="ascii", newline="") as source:
        for row in csv.DictReader(source):
            id_ = row["id"]
            if id_ not in needed or id_ in seen:
                continue
            assert (row["exchange"], row["symbol"]) == (venue, "BTCUSDT")
            p, q = (int(Decimal(row[c]) * ATOM) for c in ("price", "amount"))
            if q == 0:
                continue
            local, exchange = (int(row[c]) for c in ("local_timestamp", "timestamp"))
            total = 0
            for order, fill in needed[id_]:
                assert order["time"] < local == fill["time"]
                assert fill["witness"] == [id_, exchange, p, q]
                assert fill["p"] == order["limit"]
                assert (p - order["limit"]) * order["side"] < 0
                assert row["side"] == ("sell" if order["side"] == 1 else "buy")
                total += fill["q"]
            assert 0 < total <= q
            seen.add(id_)
    assert seen == needed.keys()



def raw_depth(file, venue, fills):
    tests = defaultdict(list)
    relevant = set()
    capacities = defaultdict(int)
    for order, fill in fills:
        book_revision, level_revision, price, visible = fill["witness"]
        side = "bid" if order["side"] < 0 else "ask"
        assert fill["time"] == order["time"] and fill["p"] == price
        key = (side, price)
        relevant.add(key)
        tests[fill["time"]].append((book_revision, level_revision, key, visible))
        capacities[key, level_revision] += fill["q"]
        assert capacities[key, level_revision] <= visible
    schedule = iter(sorted(tests))
    check_time = next(schedule, None)
    if check_time is None:
        return 0
    levels = {}
    latest_group = (0, b"")
    verified = 0

    def check(time):
        for book_revision, level_revision, key, visible in tests[time]:
            assert latest_group[0] == book_revision <= time
            assert levels[key] == (visible, level_revision)

    expected_venue = venue.encode("ascii")
    with gzip.open(file, "rb") as source:
        names = source.readline().strip().split(b",")
        assert names == [
            b"exchange", b"symbol", b"timestamp", b"local_timestamp",
            b"is_snapshot", b"side", b"price", b"amount",
        ]
        for line in source:
            exchange_id, product, _, local, snapshot, side, price, quantity = line.strip().split(b",")
            assert exchange_id == expected_venue and product == b"BTCUSDT"
            received = int(local)
            while check_time is not None and check_time < received:
                check(check_time)
                verified += len(tests[check_time])
                check_time = next(schedule, None)
            if check_time is None:
                break
            group = (received, snapshot)
            if snapshot == b"true" and group != latest_group:
                levels.clear()
            latest_group = group
            # Published price always uses cents for these instruments. Parse
            # price text directly and reserve Decimal for matched qty.
            whole, _, fraction = price.partition(b".")
            assert not fraction[8:].strip(b"0")
            price_value = int(whole) * ATOM + int(fraction[:8].ljust(8, b"0"))
            key = ("bid" if side == b"bid" else "ask", price_value)
            if key not in relevant:
                continue
            observed = int(Decimal(quantity.decode("ascii")) * ATOM)
            if observed <= 0:
                levels.pop(key, None)
            elif key not in levels or levels[key][0] != observed:
                levels[key] = (observed, received)
        while check_time is not None:
            check(check_time)
            verified += len(tests[check_time])
            check_time = next(schedule, None)
    assert verified == len(fills)
    return verified


def main(root):
    def file_hash(name):
        with (root / name).open("rb") as stream:
            return file_digest(stream, "sha256").hexdigest()

    job = orjson.loads((root / "job30.json").read_bytes())
    primary = orjson.loads((root / "replay-first.json").read_bytes())
    for files in job["raw"].values():
        for item in files.values():
            assert file_hash(item["file"]) == item["sha256"]
    metadata = job["quote_polls"]
    assert file_hash(metadata["file"]) == metadata["sha256"]
    polls = orjson.loads(gzip.decompress((root / metadata["file"]).read_bytes()))
    requests = [defaultdict(list), defaultdict(list)]
    crossing = [[], []]
    for fill in primary["fills"]:
        order = primary["orders"][fill["id"] - 1]
        if fill["role"] == "resting-through":
            requests[order["slot"]][fill["witness"][0]].append((order, fill))
        else:
            assert fill["role"] == "crossing-l2"
            crossing[order["slot"]].append((order, fill))
    with ProcessPoolExecutor(max_workers=2) as workers:
        books = [
            workers.submit(raw_depth, root / f"{venue}-book.csv.gz", venue, crossing[i])
            for i, venue in enumerate(job["venues"])
        ]
        for i, venue in enumerate(job["venues"]):
            raw_quotes(
                root / f"{venue}-quotes.csv.gz",
                job["assigned_start_us"],
                job["step_us"],
                polls[i],
            )
            raw_trades(root / f"{venue}-trades.csv.gz", venue, requests[i])
        audited_l2 = [f.result() for f in books]
    proof = {
        "raw_input_hashes_verified": 6,
        "raw_ticker_polls_verified": [len(rows) for rows in polls],
        "raw_l2_crossing_fill_witnesses_verified": audited_l2,
        "raw_signed_trade_ids_used_and_verified": [len(ids) for ids in requests],
        "verifier_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "replay_sha256": file_hash("replay-first.json"),
    }
    (root / "verified30-raw.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(proof, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
