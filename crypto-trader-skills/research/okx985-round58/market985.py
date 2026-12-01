"""Read exact March-quarter public book snapshots, quotes and mark updates."""

import csv
import gzip
import hashlib
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
SYMBOL = "BTC-USD-210326"
DAY = "2021-03-01"
US = 1_000_000


def archive(kind):
    return ROOT / f"{DAY}-{kind}.csv.gz"


def table(kind):
    with gzip.open(archive(kind), "rt", newline="", encoding="utf-8") as raw:
        last = 0
        for row in csv.DictReader(raw):
            assert row["exchange"] == "okex-futures" and row["symbol"] == SYMBOL
            local, venue = int(row["local_timestamp"]), int(row["timestamp"])
            stamp = max(local, venue)
            assert stamp >= last
            last = stamp
            yield stamp, local, venue, row


def quotes(polls):
    book = []
    j = 0
    for clock, local, venue, row in table("quotes"):
        while j < len(polls) and clock > polls[j]:
            poll = polls[j]
            assert book and 0 <= poll - book[0] <= US
            yield poll, book
            j += 1
        if j == len(polls):
            return
        book = [
            clock,
            local,
            venue,
            row["bid_price"],
            row["bid_amount"],
            row["ask_price"],
            row["ask_amount"],
        ]
    assert j == len(polls)


def snapshots(polls):
    side_level = {"bid": {}, "ask": {}}
    active_snapshot = None
    final_clock = 0

    def update(part):
        nonlocal active_snapshot, final_clock
        if part.empty:
            return
        snapshot = part.loc[part["is_snapshot"], ["timestamp", "local_timestamp"]]
        if not snapshot.empty:
            pair = tuple(snapshot.iloc[-1])
            if pair != active_snapshot:
                first = snapshot.index[
                    (snapshot["timestamp"] == pair[0])
                    & (snapshot["local_timestamp"] == pair[1])
                ][0]
                part = part.loc[first:]
                for book in side_level.values():
                    book.clear()
                active_snapshot = pair
        if active_snapshot is None:
            return
        for side, price, amount, local, venue in (
            part[["side", "price", "amount", "local_timestamp", "timestamp"]]
            .drop_duplicates(["side", "price"], keep="last")
            .itertuples(index=False, name=None)
        ):
            point = Decimal(price)
            assert point > 0
            assert amount >= 0 and int(amount) == amount
            if amount:
                side_level[side][point] = (int(amount), int(local), int(venue))
            else:
                side_level[side].pop(point, None)
        newest = part.iloc[-1]
        final_clock = int(max(newest["local_timestamp"], newest["timestamp"]))

    dtype = {
        "exchange": "category",
        "symbol": "category",
        "is_snapshot": "bool",
        "side": "category",
        "price": "str",
    }
    index = 0
    prior = 0
    for part in pd.read_csv(
        archive("incremental_book_L2"), dtype=dtype, chunksize=200_000
    ):
        assert set(part["exchange"].unique()) == {"okex-futures"}
        assert set(part["symbol"].unique()) == {SYMBOL}
        assert set(part["side"].unique()) <= set(side_level)
        t = np.maximum(part["timestamp"].to_numpy(), part["local_timestamp"].to_numpy())
        assert prior <= t[0] and np.all(t[:-1] <= t[1:])
        prior = t[-1]
        start = 0
        while prior > polls[index]:
            poll = polls[index]
            stop = np.searchsorted(t, poll, side="right")
            update(part.iloc[start:stop])
            start = stop
            bid, ask = max(side_level["bid"]), min(side_level["ask"])
            assert 0 < bid < ask and 0 <= poll - final_clock <= US
            targets = {
                "bid": (bid, side_level["bid"][bid]),
                "ask": (ask, side_level["ask"][ask]),
            }
            yield (
                poll,
                {
                    "book_clock_us": final_clock,
                    "book": {
                        side: [str(p), *meta] for side, (p, meta) in targets.items()
                    },
                },
            )
            index += 1
            if index == len(polls):
                return
        update(part.iloc[start:])
    assert index == len(polls)


def evidence(polls):
    if not polls:
        return {}, []
    assert sorted(set(polls)) == polls
    archive_info = []
    for kind in ("quotes", "incremental_book_L2", "derivative_ticker"):
        path = archive(kind)
        with path.open("rb") as raw:
            digest = hashlib.file_digest(raw, "sha256").hexdigest()
        archive_info.append(
            {
                "file": path.name,
                "bytes": path.stat().st_size,
                "sha256": digest,
                "url": f"https://datasets.tardis.dev/v1/okex-futures/{kind}/2021/03/01/{SYMBOL}.csv.gz",
            }
        )
    quotes_at = dict(quotes(polls))
    books_at = dict(snapshots(polls))
    assert sorted(books_at) == sorted(quotes_at) == polls
    for t, market in books_at.items():
        q = quotes_at[t]
        bid, ask = market["book"]["bid"], market["book"]["ask"]
        assert Decimal(q[3]) == Decimal(bid[0]) and Decimal(q[5]) == Decimal(ask[0])
        market["quote"] = q
    return books_at, archive_info
