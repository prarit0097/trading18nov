"""Stage one preselected UTC day of causal spot quotes, L2 and signed prints."""

import csv
import gzip
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path

import orjson

VENUES = ("binance", "huobi")
STAMP = "2021-09-01"
START = int(datetime.fromisoformat(STAMP).replace(tzinfo=UTC).timestamp()) * 1_000_000
END = START + 86_400_000_000
STEP = 300_000
ATOM = 100_000_000
SOURCE = "1356004ea51f7bea71a9aa5fb98a8650041b96324740638719a152df177f0fb1"
KINDS = {"quotes": "quotes", "book": "incremental_book_L2", "trades": "trades"}


def atoms(value, *, exact=True):
    whole, sep, frac = value.partition(".")
    if (not frac or frac.isdigit()) and whole.isdigit() and len(frac) <= 8:
        return int(whole) * ATOM + (int(frac.ljust(8, "0")) if sep else 0)
    scaled = Decimal(value) * ATOM
    if exact:
        assert scaled == scaled.to_integral_value(), value
    return int(scaled)



def byte_atoms(value, *, exact=True):
    whole, separator, frac = value.partition(b".")
    if (not frac or frac.isdigit()) and whole.isdigit():
        if exact and len(frac) > 8:
            assert not any(atom != 48 for atom in frac[8:]), value
        return int(whole) * ATOM + (int(frac[:8].ljust(8, b"0")) if separator else 0)
    return atoms(value.decode("ascii"), exact=exact)


def hash_file(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source(root):
    raw = (root / "30.md").read_bytes()
    assert sha256(raw).hexdigest() == SOURCE
    published = (root / "author.html").read_bytes()
    body = raw.decode().split("``` javascript\n", 1)[1].split("\n```", 1)[0]
    html = published.decode("utf8")
    marker = ".streamController.enqueue("
    encoded, _ = json.JSONDecoder().raw_decode(html[html.index(marker) + len(marker) :])
    parts = json.loads(encoded)
    authentic = next(
        x for x in parts if isinstance(x, str) and x.startswith("var preSumBalance = 0")
    )
    assert body == authentic
    assert not re.search(
        r"/\*\s*backtest|^\s*(?:start|end|period|exchanges):", body, re.MULTILINE
    )
    args = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["_HedgePrice",')
    )
    params = {x[0]: x[3] for x in args}
    assert params == {
        "_HedgePrice": 10,
        "_HedgeAmount": 0.02,
        "_CurrencyPrecision": 2,
        "_BaseCurrencyPrecision": 2,
    }
    return {
        "pinned_markdown_sha256": SOURCE,
        "author_sha256": sha256(published).hexdigest(),
        "javascript_sha256": sha256(body.encode()).hexdigest(),
        "params": params,
        "source": body,
        "assigned_start_us": START,
        "assigned_end_exclusive_us": END,
        "step_us": STEP,
        "starting_coin_atoms_per_venue": ATOM,
        "starting_quote_usdt_per_venue": 50000,
        "fee_bps_per_venue": [10, 20],
        "venues": list(VENUES),
    }


def rows(path, venue):
    with gzip.open(path, "rt", encoding="ascii", newline="") as zipped:
        for row in csv.DictReader(zipped):
            assert (row["exchange"], row["symbol"]) == (venue, "BTCUSDT")
            yield row


def quotes(root, venue):
    path = root / f"{venue}-quotes.csv.gz"
    picks, latest, time = [], None, START
    count, prior, future_exchange = 0, 0, 0
    for row in rows(path, venue):
        local, exchange = int(row["local_timestamp"]), int(row["timestamp"])
        assert local >= prior
        while time < min(local, END):
            picks.append(latest)
            time += STEP
        count += 1
        prior = local
        future_exchange += int(exchange > local)
        if local >= END:
            continue
        bid, ask, buy_size, sell_size = (
            atoms(row[k], exact=k.endswith("price"))
            for k in ("bid_price", "ask_price", "bid_amount", "ask_amount")
        )
        assert 0 < bid <= ask and buy_size >= 0 and sell_size >= 0
        latest = [local, exchange, bid, ask, buy_size, sell_size]
    while time < END:
        picks.append(latest)
        time += STEP
    assert len(picks) == (END - START) // STEP
    return picks, {"count": count, "exchange_timestamp_after_local": future_exchange}


def book_rows(path, venue):
    venue_bytes = venue.encode("ascii")
    with gzip.open(path, "rb") as source:
        assert source.readline() == (
            b"exchange,symbol,timestamp,local_timestamp,is_snapshot,side,price,amount\n"
        )
        for row in source:
            venue_id, symbol, exchange, local, snapshot, side, price, amount = row.rstrip().split(b",")
            assert venue_id == venue_bytes and symbol == b"BTCUSDT"
            assert side in (b"bid", b"ask") and snapshot in (b"true", b"false")
            yield int(local), int(exchange), snapshot == b"true", 0 if side == b"bid" else 1, price, amount

def books(root, venue, windows, slot):

    path = root / f"{venue}-book.csv.gz"
    levels = [{}, {}]
    picks, i, previous, revision, snapshots, rows_seen = (
        {},
        0,
        (0, 0, False),
        None,
        0,
        0,
    )

    def record():
        tick, direction, price_limit = windows[i]
        local, exchange = revision
        assert local <= START + tick * STEP
        bid_side = direction == slot
        side = "bid" if bid_side else "ask"
        book = levels[0 if bid_side else 1]
        prices = sorted(
            (
                p
                for p in book
                if (p >= price_limit if bid_side else p <= price_limit)
            ),
            reverse=bid_side,
        )
        picks[str(tick)] = [local, exchange, side, [[p, *book[p]] for p in prices]]

    for local, exchange, initial, side, price, amount in book_rows(path, venue):
        assert local >= previous[0]
        while i < len(windows) and START + windows[i][0] * STEP < local:
            if revision is not None:
                record()
            i += 1
        current = (local, exchange, initial)
        if initial and current != previous:
            levels = [{}, {}]
            snapshots += 1
        rows_seen += 1
        previous = current
        revision = (local, exchange)
        p, q = byte_atoms(price), byte_atoms(amount, exact=False)
        if q:
            previous_level = levels[side].get(p)
            if previous_level is None or previous_level[0] != q:
                levels[side][p] = [q, local]
        else:
            levels[side].pop(p, None)
    while i < len(windows):
        record()
        i += 1
    return picks, {
        "rows": rows_seen,
        "snapshot_groups": snapshots,
        "qualified_book_snapshots": len(picks),
    }


def prints(root, venue):
    path = root / f"{venue}-trades.csv.gz"
    out = []
    subatomic_ids = []
    previous = 0
    for row in rows(path, venue):
        local, exchange = int(row["local_timestamp"]), int(row["timestamp"])
        assert local >= previous
        previous = local
        if START <= local < END:
            side = row["side"]
            assert side in ("buy", "sell")
            price, amount = atoms(row["price"]), atoms(row["amount"], exact=False)
            assert price > 0 and amount >= 0
            if not amount:
                assert 0 <= Decimal(row["amount"]) < Decimal("0.00000001")
                subatomic_ids.append(row["id"])
                continue
            out.append(
                [local, exchange, row["id"], 1 if side == "buy" else -1, price, amount]
            )
    return out, {"rows": len(out), "subatomic_prints_excluded": len(subatomic_ids), "subatomic_print_ids": subatomic_ids}


def output(root, name, obj):
    path = root / name
    path.write_bytes(gzip.compress(orjson.dumps(obj), compresslevel=3, mtime=0))
    return {"file": name, "sha256": hash_file(path)}


def stage_venue(root, venue, candidates, slot):
    book_ref = root / f"stage-{venue}-book.json.gz"
    trades_ref = root / f"stage-{venue}-trades.json.gz"
    if not trades_ref.is_file():
        trades, stats = prints(root, venue)
        output(root, trades_ref.name, [trades, stats])
    if not book_ref.is_file():
        depth, stats = books(root, venue, candidates, slot)
        output(root, book_ref.name, [depth, stats])
    print(f"{venue} signed prints and causal L2 checkpoints staged", flush=True)
    return book_ref, trades_ref

def main(root):

    job = source(root)
    raw = {
        v: {
            k: {
                "file": f"{v}-{k}.csv.gz",
                "sha256": hash_file(root / f"{v}-{k}.csv.gz"),
                "url": f"https://datasets.tardis.dev/v1/{v}/{kind}/2021/09/01/BTCUSDT.csv.gz",
            }
            for k, kind in KINDS.items()
        }
        for v in VENUES
    }
    picks = []
    for venue in VENUES:
        quote, stats = quotes(root, venue)
        raw[venue]["quotes"].update(stats)
        picks.append(quote)
    candidates = []
    for tick, (left, right) in enumerate(zip(*picks, strict=True)):
        if not left or not right:
            continue
        for direction, (sell, buy) in enumerate(((left, right), (right, left))):
            if sell[2] - buy[3] > 10 * ATOM:
                assert not candidates or candidates[-1][0] != tick
                # Source precision is two price decimals. Truncation mirrors the FMZ order boundary.
                limit = (sell[2] + buy[3]) // (2 * (ATOM // 100)) * (ATOM // 100)
                candidates.append([tick, direction, limit])
    assert len(candidates) == 8930
    job["quote_polls"] = output(root, "quote-polls.json.gz", picks)
    print(f"{len(candidates)} causal quote candidates staged. Processing venue tapes in parallel.", flush=True)
    all_books, all_prints = [], []
    with ProcessPoolExecutor(max_workers=2) as group:
        futures = [
            group.submit(stage_venue, root, venue, candidates, slot)
            for slot, venue in enumerate(VENUES)
        ]
        for venue, future in zip(VENUES, futures, strict=True):
            book_file, trades_file = future.result()
            depth, stats = orjson.loads(gzip.decompress(book_file.read_bytes()))
            raw[venue]["book"].update(stats)
            all_books.append(depth)
            trades, stats = orjson.loads(gzip.decompress(trades_file.read_bytes()))
            raw[venue]["trades"].update(stats)
            all_prints.append(trades)
    job.update(
        raw=raw,
        qualified_polls=candidates,
        books=output(root, "candidate-books.json.gz", all_books),
        signed_prints=output(root, "signed-prints.json.gz", all_prints),
    )
    (root / "job30.json").write_bytes(orjson.dumps(job))
    print(
        {"polls": len(picks[0]), "qualified": len(candidates), "sources": raw},
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
