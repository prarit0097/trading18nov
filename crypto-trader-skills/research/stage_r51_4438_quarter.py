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
market = "BTC-USD-260925"
assert (
    hashlib.sha256(script).hexdigest()
    == "0c1da31da409ea94bfddbebb0adeb5236df3ded0a5324502600e9f43c61db3a2"
)


def stamp(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp() * 1000)


begin = stamp("2026-09-02T16:00")
end = stamp("2026-09-23T16:00")
first = begin - 86400000
last = end + 7200000
paths = {
    "trades": next(files.glob("*trades*.zip")),
    "candlesticks": next(files.glob("*candlesticks*.zip")),
}
hashes = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in paths.items()}
assert hashes == {
    "trades": "bcff25ee007aa36b8abf30cf66ba892c943fbc2ae7e627e43a0aac20f47060d2",
    "candlesticks": "242ab4f25562943b003f107751cb82bcf44b877912591e7fba9b374796952745",
}


def read(part):
    with ZipFile(paths[part]) as z, z.open(z.namelist()[0]) as f:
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
            (ms, int(r["trade_id"]), int(D(r["price"]) * 10), int(D(r["size"]) * 10))
        )
rows = {}
trades = 0
for r in read("candlesticks"):
    t = int(r["open_time"])
    if not first <= t <= last:
        continue
    assert t not in rows and r["confirm"] == "1"
    values = [int(D(r[k]) * 10) for k in ("open", "high", "low", "close", "vol")]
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
        assert abs(D(r["vol_quote"]) - D(r["vol"]) * 100) < D("0.002"), r["vol_quote"]
    rows[t] = [t, *values]
assert sorted(rows) == list(range(first, last + 60000, 60000)) and not quantity
result = {
    "begin": begin,
    "end": end,
    "source": script.decode(),
    "publisher": "https://www.fmz.com/strategy/52801",
    "raw_source_sha256": hashlib.sha256(script).hexdigest(),
    "schema": ["time", "open", "high", "low", "close", "vol"],
    "detail": {
        "symbol": "BTC_USD.quarter",
        "alias": market,
        "eid": "Futures_OKCoin",
        "baseCurrency": "BTC",
        "basePrecision": 1,
        "quoteCurrency": "USD",
        "quotePrecision": 1,
        "marginCurrency": "BTC",
        "minQty": 0.1,
        "maxQty": 10000,
        "minNotional": 0,
        "maxNotional": 1e100,
        "priceTick": 0.1,
        "volumeTick": 0.1,
        "contractType": "quarter",
        "marginLevel": 10,
        "volumeMultiple": 100,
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
p = sandbox / "r51-4438-quarter-input.json.gz"
p.write_bytes(
    gzip.compress(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0
    )
)
print(result["proof"], hashlib.sha256(p.read_bytes()).hexdigest())
