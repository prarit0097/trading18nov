"""Stage full, observed-second book depth and signed market trades for both original-era days."""

import csv
import gzip
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

US = 1_000_000
SYMBOL = "BTC-USD-SWAP"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def tick(value):
    decimal = Decimal(value) * 10
    assert decimal % 1 == 0
    return int(decimal)


def contracts(value):
    decimal = Decimal(value)
    assert decimal % 1 == 0
    return int(decimal)


def capture_books(path, source):
    start, end = source["start"], source["end"]
    wanted = source["source_start"]
    book = {"bid": {}, "ask": {}}
    levels = []
    clock = last_snapshot = None
    matches = mismatch = 0

    def record(second):
        nonlocal matches, mismatch
        assert all(book.values()) and clock is not None
        causal = clock[0] <= second * US and clock[1] <= second * US
        assert causal, (second, clock)
        latest = [
            sorted(book["bid"].items(), reverse=True)[:40],
            sorted(book["ask"].items())[:40],
        ]
        assert latest[0][0][0] < latest[1][0][0]
        quote = source["data"]["quotes"][second - start]
        consistent = [tick(str(quote[2])), quote[4]] == list(latest[0][0]) and [
            tick(str(quote[3])),
            quote[5],
        ] == list(latest[1][0])
        matches += int(consistent)
        mismatch += int(not consistent)
        levels.append([second, list(clock), latest, consistent])

    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == "okex-swap" and row["symbol"] == SYMBOL
            stamp = (int(row["local_timestamp"]), int(row["timestamp"]))
            if clock:
                assert clock[0] <= stamp[0]
            while wanted <= end and stamp[0] > wanted * US:
                record(wanted)
                wanted += 1
            if wanted > end:
                break
            if row["is_snapshot"] == "true" and stamp != last_snapshot:
                last_snapshot = stamp
                for side in book.values():
                    side.clear()
            side = book[row["side"]]
            price, qty = tick(row["price"]), contracts(row["amount"])
            assert price > 0 and qty >= 0
            if qty:
                side[price] = qty
            else:
                side.pop(price, None)
            clock = stamp
    assert wanted == end + 1 and matches + mismatch == len(levels)
    return levels, [matches, mismatch]


def capture_tape(path, source):
    begin, end = source["source_start"] * US, source["end"] * US
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        tape = []
        for row in csv.DictReader(stream):
            ts, local = int(row["timestamp"]), int(row["local_timestamp"])
            if local >= end:
                break
            if local < begin:
                continue
            assert row["exchange"] == "okex-swap" and row["symbol"] == SYMBOL
            assert row["side"] in ("buy", "sell")
            time = max(ts, local)
            if time < end:
                tape.append(
                    [
                        time,
                        local,
                        ts,
                        row["id"],
                        row["side"],
                        tick(row["price"]),
                        contracts(row["amount"]),
                    ]
                )
    assert tape
    return sorted(tape)


def pack_day(root, day, source):
    book = root / f"2490-{day}-incremental_book_L2.csv.gz"
    trades = root / f"2490-{day}-trades.csv.gz"
    levels, comparables = capture_books(book, source)
    signed = capture_tape(trades, source)
    result = {
        "book": levels,
        "signed": signed,
        "BBO_matches_and_mismatches": comparables,
        "source_sha256": {"incremental_book_L2": sha(book), "trades": sha(trades)},
    }
    assert result["source_sha256"]["trades"] == source["proof"]["trades"]["sha256"]
    print(day, len(levels), len(signed), comparables, flush=True)
    return day, result


def main(root):
    prior = root / "sandbox/round23-2490-okx-swap-cold-start.json.gz"
    previous = json.loads(gzip.decompress(prior.read_bytes()))
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [
            pool.submit(pack_day, root, day, source)
            for day, source in previous["scopes"].items()
        ]
        evidence = dict(item.result() for item in pending)
    payload = {
        "format": "R55 causal depth and signed trades",
        "base_sha256": sha(prior),
        "evidence": evidence,
    }
    raw = gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0)
    (root / "sandbox/2490-microstructure.json.gz").write_bytes(raw)
    stage_sha = hashlib.sha256(raw).hexdigest()
    print("microstructure sha256", stage_sha, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
