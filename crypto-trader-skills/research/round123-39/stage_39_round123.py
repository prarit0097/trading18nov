import gzip
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from urllib.parse import quote

import requests

root, previous, engine = map(Path, sys.argv[1:])
all_direct = {"bitstamp":"ETHBTC", "poloniex":"BTC_ETH", "gate-io":"ETH_BTC", "gemini":"ETHBTC", "kraken":"ETH/XBT", "ftx":"ETH/BTC", "ftx-us":"ETH/BTC", "bybit-spot":"ETHBTC"}
all_pairs = {"binance":("ETHUSDT","BTCUSDT"), "okex":("ETH-USDT","BTC-USDT"), "bitfinex":("ETHUST","BTCUST")}
first, second = "2021-05-01", "2022-04-01"

def specs(day, direct, pairs):
    out = [(day, venue, pair) for venue, pair in direct.items()]
    out.extend((day, venue, contract) for venue, legs in pairs.items() for contract in legs)
    return out

needed = specs(first, all_direct, all_pairs) + specs(second, all_direct, all_pairs)
guard = Lock()
reserved = 0
root.mkdir(parents=True, exist_ok=True)

def fetch(row):
    day, venue, pair = row
    symbol = quote(pair, safe="")
    url = f"https://datasets.tardis.dev/v1/{venue}/quotes/{day.replace('-', '/')}/{symbol}.csv.gz"
    name = f"{day}-{venue}-{symbol}-quotes.csv.gz"
    target = root / name
    part = target.with_suffix(".part")
    result = {"day":day, "venue":venue, "symbol":pair, "url":url}
    owned = 0
    global reserved
    try:
        selected = target if target.exists() else part
        if selected == part:
            with requests.get(url, stream=True, timeout=(7, 25)) as response:
                result["http"] = response.status_code
                if response.status_code != 200:
                    return result
                with part.open("wb") as f:
                    for chunk in response.iter_content(262144):
                        with guard:
                            if owned + len(chunk) > 35_000_000 or reserved + len(chunk) > 200_000_000:
                                raise OSError("download cap")
                            owned += len(chunk)
                            reserved += len(chunk)
                        f.write(chunk)
        else:
            owned = target.stat().st_size
            with guard:
                reserved += owned
            result["http"] = 200
        with gzip.open(selected, "rb") as data:
            has_quotes = data.readline().startswith(b"exchange,symbol,") and bool(data.readline())
        if not has_quotes:
            raise ValueError("no quote rows")
        if selected == part:
            part.replace(target)
        with target.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        result.update(file=name, bytes=target.stat().st_size, sha256=digest, has_quote_rows=True)
    except (requests.RequestException, OSError, EOFError, ValueError) as exc:
        if part.exists():
            part.unlink()
        with guard:
            reserved -= owned
        result.update(error=type(exc).__name__, detail=str(exc) if isinstance(exc, (ValueError,OSError)) else None)
    finally:
        print(day, venue, pair, result.get("http"), result.get("bytes"), result.get("detail"), flush=True)
    return result

with ThreadPoolExecutor(max_workers=12) as pool:
    received = list(pool.map(fetch, needed))
source = previous / "39.md"
assert hashlib.sha256(source.read_bytes()).hexdigest() == "256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f"
(root / "39.md").write_bytes(source.read_bytes())
manifest = root / "triangle39-market-manifest.json"
manifest.write_text(json.dumps(received, indent=2) + "\n", encoding="utf-8")

raw = (engine / "verify_39_market.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "e6a4627c279e07d1af519e1ef78a1200e1c406ce215d2adb2367bc7e60848e3e"
script = raw.decode("utf-8-sig")
updates = [
    ("B_C={'binance':('ETHUSDT','BTCUSDT'),'huobi':('ETHUSDT','BTCUSDT'),'okex':('ETH-USDT','BTC-USDT')}", f"B_C={all_pairs!r}"),
    ("A={'binance':'ETHBTC','huobi':'ETHBTC','okex':'ETH-BTC','coinbase':'ETH-BTC','bitstamp':'ETHBTC','gemini':'ETHBTC','poloniex':'BTC_ETH'}", f"A={all_direct!r}"),
]
for old_text,new_text in updates:
    assert script.count(old_text) == 1
    script = script.replace(old_text, new_text)
adapted = root / "verify_39_market_round121.py"
adapted.write_text(script, encoding="utf-8", newline="\n")
print("ready", reserved, sum(row.get("has_quote_rows", False) for row in received), flush=True)

