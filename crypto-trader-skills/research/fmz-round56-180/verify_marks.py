"""Verify staged mark quotes against the primary archive and mark every raw update."""

import csv
import gzip
import json
import pathlib
import sys
from decimal import Decimal


def unpack(path):
    with gzip.open(path, "rt", encoding="utf-8") as raw:
        return json.load(raw)


def mark_archive(path, end):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as raw:
        for r in csv.DictReader(raw):
            t, x = int(r["local_timestamp"]), int(r["timestamp"])
            clock = max(t, x)
            if clock > end:
                break
            if r["mark_price"]:
                yield float(r["mark_price"]), clock, x


def check(scratch, filename, source_filename):
    box = scratch / "sandbox"
    replay = unpack(box / filename)
    staged = unpack(box / source_filename)
    start, end = staged["start"], staged["end"]
    orders = replay["fills"]
    next_order = 0
    marks = iter(
        mark_archive(scratch / f"{staged['day']}-bybit-derivative_ticker.csv.gz", end)
    )
    nxt = next(marks, None)
    last = None
    wallet = peak = Decimal(1)
    signed = 0
    basis = Decimal(0)
    dd = Decimal(0)
    count = 0
    actual = wallet

    def check_equity():
        nonlocal peak, dd, actual
        if signed:
            assert last
            mark = Decimal(str(last[0]))
            actual = wallet + (1 if signed > 0 else -1) * (basis - abs(signed) / mark)
        else:
            actual = wallet
        peak = max(peak, actual)
        dd = max(dd, peak - actual)

    for row in staged["steps"]:
        poll = row[0]
        while nxt and nxt[1] <= poll:
            last = nxt
            if nxt[1] >= start:
                count += 1
                check_equity()
            nxt = next(marks, None)
        assert list(last) if last else row[4] is None
        if last:
            assert list(last) == row[4]
        while next_order < len(orders) and orders[next_order]["time"] == poll:
            order = orders[next_order]
            sign = 1 if order["side"] == "buy" else -1
            for fill in order["executions"]:
                size = fill["amount"]
                price = Decimal(str(fill["price"]))
                amount = Decimal(size) / price
                cash_fee = amount * Decimal("0.00075")
                closing = fill["closing"]
                if closing:
                    released = basis * closing / abs(signed)
                    wallet += (1 if signed > 0 else -1) * (released - closing / price)
                    basis -= released
                basis += (size - closing) / price
                signed += sign * size
                wallet -= cash_fee
            next_order += 1
            check_equity()
    assert (
        next_order == len(orders)
        and abs(float(actual) - replay["summary"]["endMarkedEquity"]) < 1e-14
    )
    assert float(dd) >= replay["summary"]["markedDrawdown"] - 1e-14
    return {
        "source": source_filename,
        "execution": filename,
        "verified_600ms_mark_snapshots": len(staged["steps"]),
        "raw_mark_events_during_scope": count,
        "continuous_raw_mark_drawdown_btc": str(dd),
        "final_equity_btc": str(actual),
    }


def main():
    scratch = pathlib.Path(sys.argv[1])
    jobs = []
    for day in ("2021-03-01", "2021-07-01"):
        jobs.append((f"{day}-1000-first.json.gz", f"{day}-replay-input.json.gz"))
    if (scratch / "sandbox/2021-03-01-1000-extended.json.gz").exists():
        jobs.append(
            (
                "2021-03-01-1000-extended.json.gz",
                "2021-03-01-replay-input-extended.json.gz",
            )
        )
    results = [check(scratch, *meter) for meter in jobs]
    (scratch / "raw-mark-audit.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(results), flush=True)


if __name__ == "__main__":
    main()
