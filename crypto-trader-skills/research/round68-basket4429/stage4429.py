"""Prepare the exact FMZ source and recorded five-market USD-M replay inputs."""
import csv
import gzip
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from math import gcd
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
DAY = "2020-06-01"
D0 = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * 1_000_000
START = D0 + 600_000_000
END = D0 + 28_200_000_000
SCALE = 100_000_000
COINS = ("BTC", "ETH", "LTC", "XRP", "ADA")


def digest(p):
    with p.open("rb") as h:
        return file_digest(h, "sha256").hexdigest()


def fixed(v):
    x = Decimal(v) * SCALE
    assert x == int(x)
    return int(x)


def input_for(coin):
    symbol = coin + "USDT"
    qfile = ROOT / f"{symbol}-{DAY}-quotes.csv.gz"
    tfile = ROOT / f"{symbol}-trades-{DAY}.zip"
    chk = tfile.with_suffix(".zip.CHECKSUM").read_text().split()
    assert chk == [digest(tfile), tfile.name]
    quotes = []
    pp, qq = 0, 0
    with gzip.open(qfile, "rt", newline="") as f:
        last = 0
        for row in csv.DictReader(f):
            venue, received = (int(row[k]) for k in ("timestamp", "local_timestamp"))
            assert received >= last and row["exchange"] == "binance-futures" and row["symbol"] == symbol
            last = received
            if received < START - 60_000_000:
                continue
            if received > END:
                break
            values = [fixed(row[k]) for k in ("bid_price", "bid_amount", "ask_price", "ask_amount")]
            if values[0] <= 0 or values[0] >= values[2] or min(values[1::2]) <= 0:
                continue
            quotes.append([max(venue, received), venue, received, *values])
            pp = gcd(pp, values[0], values[2])
            qq = gcd(qq, values[1], values[3])
    bookfile = ROOT / f"{symbol}-{DAY}-book5.csv.gz"
    old_count = len(quotes)
    quote_identity = {(x[1], x[2]): x[3:] for x in quotes}
    equal = 0
    with gzip.open(bookfile, "rt", newline="") as f:
        last = 0
        for row in csv.DictReader(f):
            venue, received = (int(row[k]) for k in ("timestamp", "local_timestamp"))
            assert received >= last and row["exchange"] == "binance-futures" and row["symbol"] == symbol
            last = received
            if received < START - 60_000_000:
                continue
            if received > END:
                break
            values = [fixed(row[k]) if row[k] else 0 for k in (
                "bids[0].price", "bids[0].amount", "asks[0].price", "asks[0].amount"
            )]
            if values[0] <= 0 or values[0] >= values[2] or min(values[1::2]) <= 0:
                continue
            matching = quote_identity.get((venue, received))
            if matching is not None:
                assert matching == values
                equal += 1
                continue
            pp = gcd(pp, values[0], values[2])
            qq = gcd(qq, values[1], values[3])
            quotes.append([max(venue, received), venue, received, *values])
    del quote_identity
    assert equal and len(quotes) > old_count
    trades = []
    with ZipFile(tfile) as z:
        [member] = z.namelist()
        with io.TextIOWrapper(z.open(member), newline="") as h:
            for tid, price, amount, _notional, ms, maker in csv.reader(h):
                ts = int(ms) * 1000
                if ts < START - 60_000_000:
                    continue
                if ts > END:
                    break
                assert maker in ("true", "false")
                p, q = fixed(price), fixed(amount)
                trades.append([ts, int(tid), int(maker == "true"), p, q])
                pp = gcd(pp, p)
                qq = gcd(qq, q)
    assert quotes and trades and pp and qq
    return {
        "quotes": sorted(quotes), "trades": sorted(trades),
        "price_grid": pp, "size_grid": qq, "minimum_order_model": qq,
        "minimum_observed_print": min(x[4] for x in trades),
        "evidence": {
            "snapshot_sha256": digest(qfile), "trades_sha256": chk[0],
            "snapshot_url": f"https://datasets.tardis.dev/v1/binance-futures/quotes/2020/06/01/{symbol}.csv.gz",
            "signed_trades_url": f"https://data.binance.vision/data/futures/um/daily/trades/{symbol}/{tfile.name}",
            "quotes": len(quotes), "native_quote_rows": old_count, "duplicate_rows_verified": equal,
            "book5_sha256": digest(bookfile), "trades": len(trades),
            "book5_url": f"https://datasets.tardis.dev/v1/binance-futures/book_snapshot_5/2020/06/01/{symbol}.csv.gz",
        },
    }


archive = ROOT / "4429.md"
html = ROOT / "publisher.html"
mk = chr(96) * 3
code = archive.read_text(encoding="utf-8").split(mk + " javascript\n", 1)[1]
code = code.split("\n" + mk, 1)[0].strip()
marker = "window.__reactRouterContext.streamController.enqueue("
doc = html.read_text(encoding="utf-8")
blocks = [json.loads(json.JSONDecoder().raw_decode(chunk)[0]) for chunk in doc.split(marker)[1:]]
[key] = [x for x in blocks if isinstance(x, list) and "source" in x and "args" in x]
assert key[key.index("source") + 1].replace("\r\n", "\n").strip() == code
params = {x[0].split("@", 1)[0]: x[3] for x in json.loads(key[key.index("args") + 1])}
assert params["Trade_value"] == 50 and params["Ice_value"] == params["Adjust_value"] == 20
assert params["Interval"] == 5 and not params["Reset"]
assert "BTC" not in params["Trade_symbols"].split(",") and "ETH" not in params["Trade_symbols"].split(",")
assert set(COINS[2:]) <= set(params["Trade_symbols"].split(","))
markets = {}
for coin in COINS:
    data = input_for(coin)
    markets[coin] = data
    print(coin,data["price_grid"],data["size_grid"],data["minimum_observed_print"], data["evidence"]["quotes"], data["evidence"]["trades"], flush=True)
packed = {"source": code, "source_evidence": {"document_sha256": digest(archive), "body_sha256": sha256(code.encode()).hexdigest(),
                          "publisher_sha256": digest(html), "publisher": "https://www.fmz.com/strategy/196445"},
          "params": params, "markets": markets, "start": START, "end": END, "scale": SCALE}
payload = json.dumps(packed, separators=(",", ":"), ensure_ascii=False).encode()
with gzip.GzipFile(fileobj=(ROOT / "basket-input.json.gz").open("wb"), mode="wb", mtime=0, filename="") as f:
    f.write(payload)
print(digest(ROOT / "basket-input.json.gz"))
