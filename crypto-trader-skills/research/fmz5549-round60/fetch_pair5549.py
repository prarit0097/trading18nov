"""Fetch exact July 2024 OKX pair replay inputs with public read-only endpoints."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
DAY = "2024-07-01"
MARKETS = ("BTC-USDT-SWAP", "ETH-USDT-SWAP")
MIDNIGHT = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())
END = MIDNIGHT + 4 * 3600 + 15 * 60
SOURCE = "https://www.fmz.com/strategy/456143"
VENDOR = "https://datasets.tardis.dev/v1/okex-swap"


def jobs():
    yield "author-5549.html", SOURCE, False
    yield (
        "tardis-okex-swap.json",
        "https://api.tardis.dev/v1/exchanges/okex-swap",
        False,
    )
    for symbol in MARKETS:
        yield (
            f"{symbol}-trades.csv.gz",
            f"{VENDOR}/trades/2024/07/01/{symbol}.csv.gz",
            False,
        )
        params = {
            "instId": symbol,
            "bar": "1H",
            "after": (END + 3600) * 1000,
            "limit": 120,
        }
        yield (
            f"{symbol}-hourly.json",
            "https://app.okx.com/api/v5/market/history-candles?" + urlencode(params),
            False,
        )
        yield (
            f"{symbol}-instrument.json",
            "https://app.okx.com/api/v5/public/instruments?"
            + urlencode({"instType": "SWAP", "instId": symbol}),
            False,
        )
    filters = json.dumps(
        [{"channel": "price-limit", "symbols": MARKETS}], separators=(",", ":")
    )
    for offset in range(0, 260, 10):
        q = urlencode(
            {"from": DAY, "offset": offset, "sliceSize": 10, "filters": filters}
        )
        yield (
            f"caps-{offset:03d}.jsonl.gz",
            "https://api.tardis.dev/v1/data-feeds/okex-swap?" + q,
            True,
        )


def fetch(job):
    name, url, native = job
    path = ROOT / name
    if not path.exists():
        headers = {"User-Agent": "historical-replay/1.0"}
        if native:
            headers["Accept-Encoding"] = "gzip"
        with urlopen(Request(url, headers=headers), timeout=50) as response:
            if native:
                assert response.headers["content-encoding"] == "gzip"
                assert response.headers["x-slice-size"] == "10"
            payload = response.read()
        assert payload.startswith(b"\x1f\x8b") if name.endswith(".gz") else payload
        path.write_bytes(payload)
    raw = path.read_bytes()
    print(name, len(raw), flush=True)
    return name, {"url": url, "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as group:
        result = dict(group.map(fetch, jobs()))
    (ROOT / "inputs.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n"
    )
