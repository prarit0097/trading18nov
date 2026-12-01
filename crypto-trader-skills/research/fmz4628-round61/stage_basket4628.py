"""Bind the original three-asset FMZ rebalancer to dated Binance BTC spot books."""

import csv
import gzip
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.request import Request, urlopen

import orjson

ROOT = Path(__file__).parent
DAY = "2021-05-01"
UTC_START = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())
START = (UTC_START + 600) * 1_000_000
END = (UTC_START + 6 * 3600 + 600) * 1_000_000
COINS = ("ETH", "LTC", "BNB")
KINDS = ("quotes", "book_snapshot_5", "trades")
SOURCE = "https://www.fmz.com/strategy/120581"


def sha(p):
    with p.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def fetch(symbol, kind):
    path = ROOT / f"{symbol}-{kind}.csv.gz"
    url = f"https://datasets.tardis.dev/v1/binance/{kind}/{DAY.replace('-', '/')}/{symbol}.csv.gz"
    if not path.exists():
        req = Request(url, headers={"User-Agent": "historical-replay/1.0"})
        with urlopen(req, timeout=60) as response:
            raw = response.read()
        assert raw[:2] == b"\x1f\x8b"
        path.write_bytes(raw)
    return path, {
        "file": path.name,
        "sha256": sha(path),
        "url": url,
        "bytes": path.stat().st_size,
    }


def records(file, symbol):
    prior = 0
    with gzip.open(file, "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            assert (row["exchange"], row["symbol"]) == ("binance", symbol)
            local, event = (int(row[k]) for k in ("local_timestamp", "timestamp"))
            assert local >= prior
            prior = local
            if local >= END:
                break
            if local >= START - 180_000_000:
                yield local, event, row


def select_side(row, key):
    return [
        [float(row[f"{key}[{i}].price"]), float(row[f"{key}[{i}].amount"])]
        for i in range(5)
        if row[f"{key}[{i}].price"]
    ]


def market(coin):
    symbol = f"{coin}BTC"
    tape, proof = {}, {}
    amount_grid = price_grid = 0
    for kind in KINDS:
        path, witness = fetch(symbol, kind)
        rows = []
        for local, at, row in records(path, symbol):
            if kind == "quotes":
                if not row["bid_price"] or not row["ask_price"]:
                    continue
                bid, ask = float(row["bid_price"]), float(row["ask_price"])
                if bid >= ask:
                    continue
                item = [local, at, bid, ask]
            elif kind == "book_snapshot_5":
                bid, ask = (select_side(row, side) for side in ("bids", "asks"))
                if not bid or not ask or bid[0][0] >= ask[0][0]:
                    continue
                item = [local, at, bid, ask]
            else:
                pi, qi = (Decimal(row[k]) * 10**8 for k in ("price", "amount"))
                assert pi == int(pi) and qi == int(qi) and pi > 0 and qi > 0
                price_grid = math.gcd(price_grid, int(pi))
                amount_grid = math.gcd(amount_grid, int(qi))
                item = [local, at, float(row["price"]), row["id"]]
            rows.append(item)
        assert rows[0][0] <= START < rows[-1][0]
        tape[kind] = rows
        proof[kind] = dict(
            witness, rows=len(rows), first_us=rows[0][0], last_us=rows[-1][0]
        )
    return coin, {
        "tape": tape,
        "proof": proof,
        "quantity_lattice": amount_grid / 10**8,
        "price_lattice": price_grid / 10**8,
    }


def source():
    doc = (ROOT / "4628.md").read_bytes()
    code = doc.decode().split("``` javascript\n", 1)[1].split("\n```", 1)[0]
    html = ROOT / "author-4628.html"
    encoded, _ = json.JSONDecoder().raw_decode(
        html.read_text(encoding="utf8").split(".streamController.enqueue(", 1)[1]
    )
    parts = json.loads(encoded)
    assert code in parts
    args = next(
        json.loads(x)
        for x in parts
        if isinstance(x, str) and x.startswith('[["Ratio",')
    )
    assert {x[0] for x in args} == {
        "Ratio",
        "BaseAsset",
        "ToBuy",
        "ToSell",
        "Interval",
        "diff",
    }
    return {
        "code": code,
        "js_sha256": sha256(code.encode()).hexdigest(),
        "md_sha256": sha256(doc).hexdigest(),
        "publisher_sha256": sha(html),
        "url": SOURCE,
        "params": {x[0]: x[3] for x in args},
    }


def main():
    with ThreadPoolExecutor(3) as executor:
        markets = dict(executor.map(market, COINS))
    payload = {
        "source": source(),
        "markets": markets,
        "coins": COINS,
        "start_us": START,
        "end_us": END,
        "fee_bps": 10,
        "min_order_btc": 0.0001,
    }
    path = ROOT / "basket4628-tape.json.gz"
    path.write_bytes(gzip.compress(orjson.dumps(payload), compresslevel=4, mtime=0))
    print("Staged BTC-quoted Binance basket", sha(path), flush=True)
    print(
        {
            key: (
                m["quantity_lattice"],
                m["price_lattice"],
                {k: len(t) for k, t in m["tape"].items()},
            )
            for key, m in markets.items()
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
