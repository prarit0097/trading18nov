import csv
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

scratch, prior = map(Path, sys.argv[1:])
days = ("2021-01-01", "2022-07-01")
markets = {
    "kraken": ("ETH/XBT",), "binance": ("ETHUSDT", "BTCUSDT"),
    "okex": ("ETH-USDT", "BTC-USDT"),
}
protocol = scratch / "protocol.md"
assert protocol.is_file()
engine = prior.read_bytes()
assert hashlib.sha256(engine).hexdigest() == "b6f2e89151171dc1eb0730a1e0221fd6e768779b86e21af2d5500138341ee14a"


def fetch(item):
    day, venue, symbol = item
    url = f"https://datasets.tardis.dev/v1/{venue}/quotes/{day.replace('-', '/')}/{symbol.replace('/', '%2F')}.csv.gz"
    first = f"{day}-{venue}-{symbol.replace('/', '')}-quotes.csv.gz"
    dest = scratch / first
    receipt = {"day": day, "venue": venue, "symbol": symbol, "url": url}
    try:
        if not dest.exists():
            tmp = dest.with_suffix(".part")
            with urlopen(url, timeout=22) as response, tmp.open("wb") as output:
                assert response.status == 200
                total = 0
                while chunk := response.read(262144):
                    total += len(chunk)
                    assert total <= 40_000_000
                    output.write(chunk)
            tmp.replace(dest)
        with gzip.open(dest, "rt", encoding="ascii") as gz:
            reader = csv.reader(gz)
            assert next(reader) == ["exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]
            [head] = [next(reader)]
            assert head[:2] == [venue, symbol]
        with dest.open("rb") as inp:
            digest = hashlib.file_digest(inp, "sha256").hexdigest()
        return receipt | {"http": 200, "file": first, "bytes": dest.stat().st_size, "sha256": digest, "has_quote_rows": True}
    except OSError as error:
        return receipt | {"error": type(error).__name__, "http": getattr(error, "code", None)}


with ThreadPoolExecutor(max_workers=5) as executor:
    downloads = list(executor.map(fetch, [(d, v, s) for d in days for v, symbols in markets.items() for s in symbols]))
manifest = scratch / "triangle39-market-manifest.json"
manifest.write_text(json.dumps(downloads, indent=2) + "\n", encoding="utf-8", newline="\n")
print("Archives", [(r["day"], r["venue"], r["symbol"], r.get("http")) for r in downloads], flush=True)
for day in days:
    assert sum(r.get("has_quote_rows", False) for r in downloads if r["day"] == day) >= 3
subprocess.run([sys.executable, "-B", str(prior), str(scratch)], check=True)
scan = json.loads((scratch / "screen39-kraken.json").read_bytes())
assert scan["threshold_strict_btc_per_eth"] == 0.0007
assert {r["day"] for r in scan["routes"]} == set(days)
counts = scan["counts"]
strict = counts["event_threshold_polls_causal_5s"]
max_raw = max(
    view["max_gap"]["gap_btc_per_eth"]
    for r in scan["routes"] for view in r["market_change_clock"]["both"]
)
max_strict = max(
    view["max_both_clocks_recent_gap"]["gap_btc_per_eth"]
    for r in scan["routes"] for view in r["market_change_clock"]["both"]
    if view["max_both_clocks_recent_gap"] is not None
)
summary = (
    f"{counts['route_days']} new route-days produced {counts['usable_event_polls']:,} usable receipt-time polls "
    f"and {counts['usable_500ms_polls']:,} usable fixed polls. "
    f"The largest raw gap was {max_raw:.8f} BTC per ETH and the largest two-clock fresh gap was {max_strict:.8f}. "
    f"{strict} fresh event polls exceeded the authored 0.0007 threshold. "
    "These are alternate venue settings and original account mapping and settled orders remain unresolved."
)
report = {
    "id": 39,
    "coverage": [[39, "Pending · New Kraken multi-venue receipt-time tests", summary]],
    "results": [],
    "protocol_sha256": hashlib.sha256(protocol.read_bytes()).hexdigest(),
    "screen_engine_sha256": hashlib.sha256(engine).hexdigest(),
    "fixed_days": list(days),
    "scope": "Full-day Kraken direct quotes with Binance or OKEx synthetic quotes. This market gate does not settle orders or infer fees.",
    "scan": scan,
}
(scratch / "round112-39-kraken-stress.json").write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n",
)
print(summary)

