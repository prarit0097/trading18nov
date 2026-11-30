"""Stage authentic BTC quarterly OHLC and narrow execution books for the original TCI strategy."""

import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

DAY = 86_400_000
MINUTE = 60_000
OFFSET = 16 * 3_600_000
MARKET = "BTC-USD-260925"
KNOWN = {
    "07": "cf78ad21be83d45d7fe218f80a64fa33a2d52a264fd9f02d6335cb8ff3bf8e4d",
    "08": "d92aa7a56ef4d2f678214647adfde8079aac1e53b737ac2ef6194f95471995f9",
    "09": "242ab4f25562943b003f107751cb82bcf44b877912591e7fba9b374796952745",
    "trades": "bcff25ee007aa36b8abf30cf66ba892c943fbc2ae7e627e43a0aac20f47060d2",
    "01": "697ec3db6db81fa5933d1b05a8bed40f8213ddffefc62a1fbc3a0b5d4e2681f2",
    "20": "f4a620be140e2195812f0a76fd83abce48a61a85599e618b14a207fca512bccd",
}


def stamp(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=UTC).timestamp() * 1000)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as member:
        yield from (
            row
            for row in csv.DictReader(io.TextIOWrapper(member, encoding="utf-8-sig"))
            if row["instrument_name"] == MARKET
        )


def ticks(value):
    amount = Decimal(value) * 10
    assert amount == amount.to_integral_value()
    return int(amount)


def daily_bars(root, trades):
    minutes = {}
    for m in ("07", "08", "09"):
        path = root / f"BTC-USD-futureschain-candlesticks-2026-{m}.zip"
        assert digest(path) == KNOWN[m]
        for row in rows(path):
            timestamp = int(row["open_time"])
            assert timestamp not in minutes and row["confirm"] == "1"
            minutes[timestamp] = [
                ticks(row[key]) for key in ("open", "high", "low", "close", "vol")
            ]
    first = min(minutes)
    last = stamp("2026-09-22T16:00")
    missing = [t for t in range(first, last, MINUTE) if t not in minutes]
    assert missing == [stamp("2026-09-01T10:48"), stamp("2026-09-01T10:58")]
    by_minute = defaultdict(list)
    for row in trades:
        by_minute[row[0] // MINUTE * MINUTE].append(row)
    for timestamp in missing:
        matched = by_minute[timestamp]
        if matched:
            assert len(matched) == 1 and matched[0][1] == 1924820
            price, volume = matched[0][2:4]
        else:
            price = minutes[timestamp - MINUTE][3]
            assert price == minutes[timestamp + MINUTE][0]
            volume = 0
        minutes[timestamp] = [price] * 4 + [volume]
    # Match the signed September trades to each corresponding minute.
    active = range(stamp("2026-08-31T16:00"), last, MINUTE)
    for timestamp in active:
        m = minutes[timestamp]
        tape = by_minute[timestamp]
        if tape:
            ps = [row[2] for row in tape]
            assert m == [ps[0], max(ps), min(ps), ps[-1], sum(x[3] for x in tape)], (
                timestamp
            )
        else:
            assert m[-1] == 0, timestamp
    assert first % DAY == OFFSET and last % DAY == OFFSET
    days = []
    for timestamp in range(first, last, DAY):
        day = [minutes[t] for t in range(timestamp, timestamp + DAY, MINUTE)]
        days.append(
            [
                timestamp,
                day[0][0],
                max(x[1] for x in day),
                min(x[2] for x in day),
                day[-1][3],
                sum(x[-1] for x in day),
            ]
        )
    return days, {str(t): minutes[t] for t in missing}


def book_window(archive_path, edge):
    begin, end = edge - 60_000, edge + 240_000
    ladder = [{}, {}]
    output = []
    last = -1
    snapshots = 0
    with tarfile.open(archive_path, mode="r|gz") as archive:
        for member in archive:
            if not member.name.startswith(MARKET + "-"):
                continue
            with archive.extractfile(member) as stream:
                for raw in stream:
                    row = json.loads(raw)
                    ts = int(row["ts"])
                    assert row["instId"] == MARKET and ts >= last
                    if ts > end:
                        break
                    if row["action"] == "snapshot":
                        ladder = [{}, {}]
                        snapshots += 1
                    else:
                        assert row["action"] == "update" and snapshots >= 1
                    for prices, key in zip(ladder, ("bids", "asks"), strict=True):
                        for price, size, _ in row[key]:
                            px, qty = ticks(price), ticks(size)
                            if qty:
                                prices[px] = qty
                            else:
                                prices.pop(px, None)
                    if ts >= begin:
                        both = [
                            sorted(mapping.items(), reverse=(not i))[:12]
                            for i, mapping in enumerate(ladder)
                        ]
                        assert both[0][0][0] < both[1][0][0]
                        output.append([ts, *both])
                    last = ts
            break
    assert len(output) > 25
    return output


def main(root, official_trades):
    assert digest(official_trades) == KNOWN["trades"]
    source = (root / "4679.md").read_bytes()
    match = re.search(rb"\x60{3} javascript\n(.*?)\n\x60{3}", source, re.DOTALL)
    assert match
    code = match[1]
    times = [stamp("2026-09-01T16:00"), stamp("2026-09-20T16:00")]
    trades = sorted(
        (
            int(r["created_time"]),
            int(r["trade_id"]),
            ticks(r["price"]),
            ticks(r["size"]),
            r["side"],
        )
        for r in rows(official_trades)
    )
    days, reconstructed = daily_bars(root, trades)
    book = {}
    for m, edge in zip(("01", "20"), times, strict=True):
        path = root / f"BTC-USD-futureschain-L2orderbook-400lv-2026-09-{m}.tar.gz"
        assert digest(path) == KNOWN[m]
        book[edge] = book_window(path, edge)
    study = {
        "market": MARKET,
        "begin": times[0] - 10_000,
        "end": stamp("2026-09-21T16:00"),
        "days": days,
        "source": code.decode(),
        "source_document_sha256": hashlib.sha256(source).hexdigest(),
        "source_sha256": hashlib.sha256(code).hexdigest(),
        "trades": [
            r
            for r in trades
            if times[0] - 3_600_000 <= r[0] <= stamp("2026-09-21T16:00")
        ],
        "books": book,
        "reconstructed": reconstructed,
        "archive_hashes": KNOWN,
    }
    blob = gzip.compress(
        json.dumps(study, separators=(",", ":"), ensure_ascii=False).encode(), mtime=0
    )
    (root / "sandbox/4679-input.json.gz").write_bytes(blob)
    print(
        len(days),
        len(study["trades"]),
        [(k, len(v)) for k, v in book.items()],
        hashlib.sha256(blob).hexdigest(),
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
