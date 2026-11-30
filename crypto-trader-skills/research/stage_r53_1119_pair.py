import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

base, archives = map(Path, sys.argv[1:3])
book_path = next(base.glob("*.tar.gz"))
trade_path = next(archives.glob("*trades*.zip"))
form = (base / "144406.html").read_bytes()
source_doc = (base / "1119.md").read_bytes()
hashes = {
    k: hashlib.sha256(v).hexdigest()
    for k, v in {
        "source_document": source_doc,
        "form": form,
        "book": book_path.read_bytes(),
        "trades": trade_path.read_bytes(),
    }.items()
}
assert (
    hashes["book"] == "006847cbfb2ea44bbcee190df6956d751ee0971f2921df5bb03788de8316e833"
)
assert (
    hashes["trades"]
    == "bcff25ee007aa36b8abf30cf66ba892c943fbc2ae7e627e43a0aac20f47060d2"
)
script = re.search(
    r"``` javascript\r?\n(.*?)\r?\n```", source_doc.decode("utf-8"), re.DOTALL
)[1]
params = {}
for arg in ("_Begin", "_Add", "_Profit", "_Count", "_ContractNum"):
    match = re.search(
        f'for="scriptArgList_{arg}".*?aria-valuenow="([0-9]+)"',
        form.decode("utf-8-sig"),
        re.DOTALL,
    )
    params[arg] = int(match[1])
assert list(params.values()) == [1, 1, 1, 10, 1]
instruments = {s: [] for s in ("BTC-USD-260925", "BTC-USD-260904")}
day = 1788393600000
start, end = day + 1000, day + 86400000 - 1000
with zipfile.ZipFile(trade_path) as z, z.open(z.namelist()[0]) as f:
    for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
        if (
            r["instrument_name"] in instruments
            and day - 86400000 <= int(r["created_time"]) < end
        ):
            assert r["source"] == "0" and r["side"] in ("buy", "sell")
            instruments[r["instrument_name"]].append(
                (
                    int(r["created_time"]),
                    int(r["trade_id"]),
                    round(float(r["price"]) * 10),
                    r["side"],
                    round(float(r["size"]) * 10),
                )
            )
for trades in instruments.values():
    trades.sort()

books = {}
counts = {}


def sample(timestamp, instrument, prices, last_ts, last_trade):
    if not prices[0] or not prices[1]:
        raise ValueError((timestamp, instrument, "empty book"))
    bid = max(prices[0])
    ask = min(prices[1])
    if not bid < ask:
        raise ValueError((timestamp, instrument, bid, ask, "crossed book"))

    def levels(book, top, direction):
        return [
            [price, size]
            for price, size in sorted(book.items(), reverse=direction > 0)
            if 0 <= (top - price) * direction <= 50
        ]

    return [last_ts, levels(prices[0], bid, 1), levels(prices[1], ask, -1), last_trade]


with tarfile.open(book_path, mode="r|gz") as archive:
    for member in archive:
        inst = member.name[:14]
        if inst not in instruments:
            continue
        trades = instruments[inst]
        ti = 0
        stream = archive.extractfile(member)
        prices = [{}, {}]
        last_ts = -1
        snapshot_count = 0
        rows = []
        ts = start
        events = 0
        for raw in stream:
            update = json.loads(raw)
            clock = int(update["ts"])
            assert update["instId"] == inst and clock >= last_ts
            while ts < clock and ts <= end:
                while ti < len(trades) and trades[ti][0] <= ts:
                    ti += 1
                assert ti > 0
                rows.append(sample(ts, inst, prices, last_ts, trades[ti - 1][2]))
                ts += 500
            if ts > end:
                break
            if update["action"] == "snapshot":
                prices = [{}, {}]
                snapshot_count += 1
            else:
                assert update["action"] == "update" and snapshot_count >= 1
            for book, k in zip(prices, ("bids", "asks")):
                for p, q, _ in update[k]:
                    pn, qn = round(float(p) * 10), round(float(q) * 10)
                    if qn:
                        book[pn] = qn
                    else:
                        book.pop(pn, None)
            last_ts = clock
            events += 1
        while ts <= end:
            while ti < len(trades) and trades[ti][0] <= ts:
                ti += 1
            assert ti > 0
            rows.append(sample(ts, inst, prices, last_ts, trades[ti - 1][2]))
            ts += 500
        books[inst] = rows
        counts[inst] = {
            "book_events_applied": events,
            "snapshots": snapshot_count,
            "signed_trades_in_day": sum(start <= r[0] <= end for r in trades),
            "max_book_age_ms": max(
                start + i * 500 - row[0] for i, row in enumerate(rows)
            ),
        }
        print(inst, counts[inst], len(rows), flush=True)
assert len(books) == 2 and len({len(b) for b in books.values()}) == 1
job = {
    "start": start,
    "end": end,
    "books": books,
    "counts": counts,
    "source": script,
    "params": params,
    "hashes": hashes,
}
out = gzip.compress(json.dumps(job, separators=(",", ":")).encode(), mtime=0)
(base / "sandbox" / "study.json.gz").write_bytes(out)
print(hashlib.sha256(out).hexdigest())
