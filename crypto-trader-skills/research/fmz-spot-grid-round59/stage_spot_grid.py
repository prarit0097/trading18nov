"""Stage a complete Binance spot day for the two published spot ladders."""

import gzip
import json
import sys
from hashlib import sha256
from heapq import nlargest, nsmallest
from pathlib import Path

import orjson
from stage30 import ATOM, END, START, book_rows, byte_atoms, hash_file, prints

STEP = 1_000_000
BASE_URL = "https://datasets.tardis.dev/v1/binance"
DAY = "2021/09/01"


def history(folder):
    book = folder / "binance-book.csv.gz"
    bids, asks = {}, {}
    updates = (bids, asks)
    observations, revisions = [], []
    poll = START
    prior = (0, 0, False)
    last = 0
    snapshots = count = 0
    for t, exchange, reset, side, raw_price, raw_size in book_rows(book, "binance"):
        assert t >= last
        while poll < t and poll < END:
            if bids and asks:
                bid_prices = nlargest(20, bids)
                ask_prices = nsmallest(20, asks)
                if bid_prices[0] < ask_prices[0]:
                    observations.append(
                        [
                            poll,
                            last,
                            [[p, *bids[p]] for p in bid_prices],
                            [[p, *asks[p]] for p in ask_prices],
                        ]
                    )
                else:
                    revisions.append(poll)
            else:
                revisions.append(poll)
            poll += STEP
        if poll >= END:
            break
        message = t, exchange, reset
        if reset and message != prior:
            bids.clear()
            asks.clear()
            snapshots += 1
        price, size = byte_atoms(raw_price), byte_atoms(raw_size)
        ladder = updates[side]
        if size == 0:
            ladder.pop(price, None)
        elif ladder.get(price, (None,))[0] != size:
            ladder[price] = size, t
        assert price % (ATOM // 100) == 0 and size >= 0
        last, prior = t, message
        count += 1
    # An archived day may finish before its calendar endpoint. There is no
    # price polling after the last received L2 message.
    while poll < END:
        revisions.append(poll)
        poll += STEP
    assert len(observations) + len(revisions) == (END - START) // STEP
    return observations, revisions, count, snapshots


def source(root, strategy, publisher_id):
    path = root / f"{strategy}.md"
    body = (
        path.read_bytes().decode().split("``` javascript\n", 1)[1].split("\n```", 1)[0]
    )
    html = root / f"author-{strategy}.html"
    text = html.read_text(encoding="utf8")
    marker = ".streamController.enqueue("
    parts = json.loads(json.JSONDecoder().raw_decode(text.split(marker, 1)[1])[0])
    assert body in parts
    meta = next(
        json.loads(p)
        for p in parts
        if isinstance(p, str) and p.startswith('[["Interval",')
    )
    return {
        "source": body,
        "source_sha256": sha256(body.encode()).hexdigest(),
        "document_sha256": hash_file(path),
        "publisher_sha256": hash_file(html),
        "publisher_url": f"https://www.fmz.com/strategy/{publisher_id}",
        "params": {x[0]: x[3] for x in meta},
    }


def main(raw, root):
    observations, unavailable, rows, snapshots = history(raw)
    print(
        f"L2 {rows} events, {snapshots} resets, {len(observations)} causal polls",
        flush=True,
    )
    signed, stats = prints(raw, "binance")
    assert stats["subatomic_prints_excluded"] == 0
    market = root / "spot-grid-market.json.gz"
    market.write_bytes(
        gzip.compress(orjson.dumps([observations, signed]), compresslevel=3, mtime=0)
    )
    raw_names = {"book": "incremental_book_L2", "trades": "trades"}
    market_input = {
        "file": market.name,
        "sha256": hash_file(market),
        "start_us": START,
        "end_us": END,
        "poll_missing": unavailable,
        "polls_available": len(observations),
        "depth_rows": rows,
        "books_reset": snapshots,
        "signed_prints": stats["rows"],
        "raw": {
            f"binance-{kind}.csv.gz": {
                "url": f"{BASE_URL}/{dataset}/{DAY}/BTCUSDT.csv.gz",
                "sha256": hash_file(raw / f"binance-{kind}.csv.gz"),
            }
            for kind, dataset in raw_names.items()
        },
    }
    job = {
        "market": market_input,
        "source": {str(i): source(root, i, p) for i, p in ((4619, 304), (4620, 348))},
    }
    (root / "spot-grid-job.json").write_bytes(orjson.dumps(job))
    print(
        f"Signed prints {len(signed)} and missing L2 polls {len(unavailable)}",
        flush=True,
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
