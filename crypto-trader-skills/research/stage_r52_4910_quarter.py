import csv
import gzip
import hashlib
import io
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

files = Path(sys.argv[1])
sandbox = Path(sys.argv[2])
script = Path(sys.argv[3]).read_bytes()
market = "ETH-USD-260925"
assert (
    hashlib.sha256(script).hexdigest()
    == "5e6679febf6d08117532629f089925d4673710258f6819423ca4e795d91421c5"
)


def stamp(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp() * 1000)


begin = stamp("2026-09-09T00:00")
end = stamp("2026-09-16T00:00")
first = stamp("2026-08-18T00:00")
last = end + 7200000
paths = {
    (month, field): next((files / directory).glob(f"*{field}*.zip"))
    for month, directory in (("08", "aug"), ("09", "."))
    for field in ("trades", "candlesticks")
}
hashes = {f"{m}-{k}": hashlib.sha256(p.read_bytes()).hexdigest() for (m,k), p in paths.items()}
assert hashes == {
    "08-trades": "26dd087ce1e5731dd4d5c9a555d3284a138856de3c14612369a9f6fff8c07663",
    "08-candlesticks": "ab113b4be31a11dc24f9fe108522765defbaf472984f37e3a31f734639a2b93d",
    "09-trades": "0922e29f1d2f6fc370047f54bbae5ece8688402c86b630ead489635021c009df",
    "09-candlesticks": "63ee7214104b2af2b4aadf66a1bec71bed97049489d844caee000ea14ccd592e",
}


def read(part):
    for month in ("08","09"):
        with ZipFile(paths[month, part]) as z, z.open(z.namelist()[0]) as f:
            yield from (
                r
                for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
                if r["instrument_name"] == market
            )


quantity = defaultdict(list)
for r in read("trades"):
    ms = int(r["created_time"])
    t = ms // 60000 * 60000
    if first <= t <= last:
        assert r["side"] in ("buy", "sell") and r["source"] == "0"
        quantity[t].append(
            (ms, int(r["trade_id"]), int(D(r["price"]) * 100), int(D(r["size"])))
        )
rows = {}
trades = 0
for r in read("candlesticks"):
    t = int(r["open_time"])
    if not first <= t <= last:
        continue
    assert t not in rows and r["confirm"] == "1"
    values = [int(D(r[k]) * 100) for k in ("open", "high", "low", "close")] + [int(D(r["vol"]))]
    events = sorted(quantity.pop(t, []))
    if events:
        p = [e[2] for e in events]
        assert values == [p[0], max(p), min(p), p[-1], sum(e[3] for e in events)], (
            t,
            values,
        )
        trades += len(events)
    else:
        assert values[-1] == 0
    if values[-1]:
        assert abs(D(r["vol_quote"]) - D(r["vol"]) * 10) < D("0.002"), r["vol_quote"]
    rows[t] = [t, *values]
assert sorted(rows) == list(range(first, last + 60000, 60000)) and not quantity
result = {
    "begin": begin,
    "end": end,
    "source": script.decode(),
    "publisher": "https://www.fmz.com/strategy/171038",
    "raw_source_sha256": hashlib.sha256(script).hexdigest(),
    "schema": ["time", "open", "high", "low", "close", "vol"],
    "detail": {
        "symbol": "ETH_USD.quarter",
        "alias": market,
        "eid": "Futures_OKCoin",
        "baseCurrency": "ETH",
        "basePrecision": 0,
        "quoteCurrency": "USD",
        "quotePrecision": 2,
        "marginCurrency": "ETH",
        "minQty": 1,
        "maxQty": 10000,
        "minNotional": 0,
        "maxNotional": 1e100,
        "priceTick": 0.01,
        "volumeTick": 1,
        "contractType": "quarter",
        "marginLevel": 5,
        "volumeMultiple": 10,
    },
    "data": [rows[t] for t in sorted(rows)],
    "proof": {
        "archive_hashes": hashes,
        "row_count": len(rows),
        "underlying_trades": trades,
        "zero_volume": sum(not v[-1] for v in rows.values()),
        "disposition": "Within the staged window every positive minute matches trade archive OHLCV exactly and every missing trade minute has zero volume.",
    },
}
p = sandbox / "r52-4910-quarter-input.json.gz"
p.write_bytes(
    gzip.compress(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0
    )
)
print(result["proof"], hashlib.sha256(p.read_bytes()).hexdigest())
