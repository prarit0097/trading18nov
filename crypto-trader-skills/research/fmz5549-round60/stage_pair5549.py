"""Stage causal quotes, depth, last prints, marks, and venue caps for #5549."""

import csv
import gzip
import json
import math
import sys
from datetime import datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from itertools import pairwise
from pathlib import Path

import orjson

from fetch_pair5549 import DAY, END, MARKETS, MIDNIGHT, ROOT, SOURCE, VENDOR

START = MIDNIGHT + 15 * 60
INTERVAL = 2
N = 100


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def csv_rows(file, symbol):
    with gzip.open(file, "rt", encoding="ascii", newline="") as stream:
        for d in csv.DictReader(stream):
            assert d["exchange"] == "okex-swap" and d["symbol"] == symbol
            at = int(d["local_timestamp"])
            if at >= END * 1_000_000:
                break
            yield at, d


def depth(d):
    return [
        [
            (float(d[f"{side}[{i}].price"]), float(d[f"{side}[{i}].amount"]))
            for i in range(5)
            if d[f"{side}[{i}].price"]
        ]
        for side in ("bids", "asks")
    ]


def sample(tape, clock):
    current = None
    upcoming = next(tape, None)
    for now in clock:
        while upcoming and upcoming[0] <= now:
            current = upcoming
            upcoming = next(tape, None)
            assert not upcoming or current[0] <= upcoming[0]
        assert current is not None
        yield current


def native_bands():
    out = {symbol: [] for symbol in MARKETS}
    for file in sorted(ROOT.glob("caps-*.jsonl.gz")):
        for line in gzip.decompress(file.read_bytes()).splitlines():
            if not line:
                continue
            stamp, body = line.split(b" ", 1)
            date = datetime.fromisoformat(stamp.decode())
            arrival = int(date.timestamp()) * 1_000_000 + date.microsecond
            if stamp[26:-1].strip(b"0"):
                arrival += 1
            event = json.loads(body)
            assert event["arg"]["channel"] == "price-limit"
            for record in event["data"]:
                low, high = float(record["sellLmt"]), float(record["buyLmt"])
                assert record["enabled"] is True and low < high
                out[record["instId"]].append([arrival, low, high])
    return out


def market(raw, symbol, bands, clock):
    archive = f"{DAY}-okex-swap-{symbol}"
    books, quotes, marks = (
        raw / f"{archive}-{kind}.csv.gz"
        for kind in ("book_snapshot_5", "quotes", "derivative_ticker")
    )
    tape = list(csv_rows(ROOT / f"{symbol}-trades.csv.gz", symbol))
    cfg = json.loads((ROOT / f"{symbol}-instrument.json").read_bytes())["data"][0]
    assert cfg["ctType"] == "linear" and cfg["ctValCcy"] == symbol.split("-")[0]
    unit = Decimal(cfg["ctVal"])
    hourly = sorted(json.loads((ROOT / f"{symbol}-hourly.json").read_bytes())["data"])
    assert len(hourly) >= N + 5 and all(bar[8] == "1" for bar in hourly)
    assert all(int(b[0]) - int(a[0]) == 3_600_000 for a, b in pairwise(hourly))
    assert all(Decimal(bar[5]) * unit == Decimal(bar[6]) for bar in hourly)
    tick = Decimal(cfg["tickSz"])
    p_step = math.gcd(*(int(Decimal(d["price"]) * 100) for _, d in tape))
    a_step = math.gcd(*(int(Decimal(d["amount"]) * 100) for _, d in tape))
    amount_lattice = Decimal(a_step) / 100
    assert Decimal(p_step) / 100 == tick and amount_lattice == Decimal("0.1")

    funding = set()
    priced = []
    for t, row in csv_rows(marks, symbol):
        if row["funding_timestamp"]:
            funding.add(int(row["funding_timestamp"]))
        if row["mark_price"]:
            priced.append([t, float(row["mark_price"])])
    assert (
        funding and min(x for x in funding if x >= START * 1_000_000) >= END * 1_000_000
    )
    picked = [
        sample(iter(rows), clock)
        for rows in (
            ([t, depth(d)] for t, d in csv_rows(books, symbol)),
            (
                [t, float(d["bid_price"]), float(d["ask_price"])]
                for t, d in csv_rows(quotes, symbol)
                if d["bid_price"]
                and d["ask_price"]
                and float(d["bid_price"]) <= float(d["ask_price"])
            ),
            ([t, int(d["timestamp"]), float(d["price"]), d["id"]] for t, d in tape),
            priced,
            bands,
        )
    ]
    polls = list(zip(*picked, strict=True))
    assert len(polls) == len(clock)
    for poll in polls:
        bid, ask = poll[0][1]
        assert bid and ask and bid[0][0] < ask[0][0]
    return {
        "polls": polls,
        "hourly": [[int(d[0]), float(d[4])] for d in hourly],
        "contract": str(unit),
        "price_precision": -tick.as_tuple().exponent,
        "amount_precision": -amount_lattice.as_tuple().exponent,
        "lot": str(amount_lattice),
        "minimum": str(amount_lattice),
        "funding_timestamps": sorted(funding),
        "raw": {
            p.name: {
                "sha256": sha(p),
                "url": f"{VENDOR}/{kind}/2024/07/01/{symbol}.csv.gz",
            }
            for p, kind in (
                (books, "book_snapshot_5"),
                (quotes, "quotes"),
                (marks, "derivative_ticker"),
            )
        },
        "observed_grid": {
            "price": str(Decimal(p_step) / 100),
            "amount": str(Decimal(a_step) / 100),
        },
    }


def source():
    doc = (ROOT / "5549.md").read_bytes()
    code = doc.decode().split("``` javascript\n", 1)[1].split("\n```", 1)[0]
    html = ROOT / "author-5549.html"
    encoded, _ = json.JSONDecoder().raw_decode(
        html.read_text(encoding="utf8").split(".streamController.enqueue(", 1)[1]
    )
    parts = json.loads(encoded)
    assert code in parts
    args = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["Pair_A",')
    )
    assert {v[0] for v in args} == {
        "Pair_A",
        "Pair_B",
        "Quote",
        "Pct",
        "Trade_Value",
        "Ice_Value",
        "Max_Value",
        "N",
        "Interval",
    }
    return {
        "code": code,
        "body_sha256": sha256(code.encode()).hexdigest(),
        "document_sha256": sha256(doc).hexdigest(),
        "page_sha256": sha(html),
        "url": SOURCE,
        "publisher_args": {x[0]: x[3] for x in args},
    }


def main(raw):
    original = source()
    print("Publisher arguments", original["publisher_args"], flush=True)
    spec = original["publisher_args"]
    assert spec == {
        "Pair_A": "BTC",
        "Pair_B": "ETH",
        "Quote": "USDT",
        "Pct": 0.01,
        "Trade_Value": 200,
        "Ice_Value": 200,
        "Max_Value": 2000,
        "N": N,
        "Interval": INTERVAL,
    }
    clock = list(range(START * 1_000_000, END * 1_000_000, INTERVAL * 1_000_000))
    bands = native_bands()
    markets = {symbol: market(raw, symbol, bands[symbol], clock) for symbol in MARKETS}
    inputs = json.loads((ROOT / "inputs.json").read_bytes())
    assert all(sha(ROOT / name) == d["sha256"] for name, d in inputs.items())
    data = {
        "source": original,
        "scenario": spec,
        "clock": clock,
        "market": markets,
        "input_files": inputs,
        "seed_cash": 10000,
        "fee": 0.0005,
        "end_exclusive_s": END,
    }
    output = ROOT / "pair5549-input.json.gz"
    output.write_bytes(gzip.compress(orjson.dumps(data), compresslevel=4, mtime=0))
    print(len(clock), "paired polls", output.name, sha(output), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
