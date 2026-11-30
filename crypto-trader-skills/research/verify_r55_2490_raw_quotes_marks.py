"""Independently match pinned best bid/ask, mark and funding history to raw archives."""

import csv
import gzip
import hashlib
import json
import sys
from pathlib import Path

US = 1_000_000


def snapshots(path, scope, kind):
    proof = scope["proof"][kind]
    assert path.stat().st_size == proof["bytes"]
    with path.open("rb") as raw:
        assert hashlib.file_digest(raw, "sha256").hexdigest() == proof["sha256"]
    source_history = scope["data"][kind]
    start = scope["start"]
    tick = 0
    snapshot = None
    funding_times = set()
    all_funding_times = set()
    funding_field_events = 0
    clock_skews = 0
    last_local = 0
    rows = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as raw:
        for row in csv.DictReader(raw):
            rows += 1
            assert row["exchange"] == "okex-swap" and row["symbol"] == "BTC-USD-SWAP"
            local = int(row["local_timestamp"])
            exchange = int(row["timestamp"])
            assert local >= last_local
            last_local = local
            clock_skews += local < exchange
            while tick < len(source_history) and (start + tick) * US < local:
                assert snapshot == source_history[tick], (
                    path,
                    tick,
                    snapshot,
                    source_history[tick],
                )
                if snapshot:
                    assert max(snapshot[:2]) <= (start + tick) * US
                tick += 1
            if kind == "quotes":
                prices = [row["bid_price"], row["ask_price"]]
                amounts = [row["bid_amount"], row["ask_amount"]]
                if all(prices + amounts):
                    snapshot = [
                        local,
                        exchange,
                        *map(float, prices),
                        *(int(float(x)) for x in amounts),
                    ]
            else:
                stamp = row["funding_timestamp"]
                if stamp:
                    all_funding_times.add(int(stamp))
                    if local <= scope["end"] * US:
                        funding_times.add(int(stamp))
                        funding_field_events += 1
                if row["mark_price"]:
                    snapshot = [local, exchange, float(row["mark_price"])]
    assert tick == len(source_history)
    assert rows == proof["rows"] and last_local == proof["last_local_us"]
    result = {
        "archive_sha256": proof["sha256"],
        "rows": rows,
        "matching_causal_snapshots": tick,
        "local_exchange_clock_skews": clock_skews,
    }
    if kind == "derivative_ticker":
        assert sorted(funding_times) == proof["observed_funding_timestamps_us"]
        assert funding_field_events == proof["funding_field_events"]
        assert all(
            t < scope["source_start"] * US or t > scope["end"] * US
            for t in all_funding_times
        )
        result["observed_funding_timestamps_us"] = sorted(funding_times)
        result["full_day_funding_timestamps_us"] = sorted(all_funding_times)
        result["scheduled_funding_in_scope"] = 0
    return result


def main():
    scratch, root = map(Path, sys.argv[1:])
    with gzip.open(
        root / "sandbox/round23-2490-okx-swap-cold-start.json.gz",
        "rt",
        encoding="utf-8",
    ) as raw:
        cold = json.load(raw)
    results = {
        day: {
            kind: snapshots(scratch / f"{day}-{kind}.csv.gz", scope, kind)
            for kind in ("quotes", "derivative_ticker")
        }
        for day, scope in cold["scopes"].items()
    }
    (scratch / "2490-raw-quote-mark-audit.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(results), flush=True)


if __name__ == "__main__":
    main()
