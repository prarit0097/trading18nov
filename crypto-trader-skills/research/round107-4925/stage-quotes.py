"""Stage all ten quote tapes named by the registered 2022 half-year batch."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen
import os

DAYS = tuple(f"2022-{month:02d}-01" for month in range(7, 12))
ROOT = Path(sys.argv[1])
assert (ROOT/"protocol.md").exists()

def download(item):
    day, coin = item
    rel = f"{day}/{coin.lower()}/binance-quotes.csv.gz"
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://datasets.tardis.dev/v1/binance/quotes/{day.replace('-', '/')}/{coin}USDT.csv.gz"
    if not path.exists():
        part = path.with_suffix(".partial")
        with urlopen(Request(url, headers={"User-Agent": "historical-data-verification/1.0"}),timeout=30) as body:
            assert body.status == 200
            with part.open("wb") as output:
                while block := body.read(1 << 20):
                    output.write(block)
                    assert output.tell() <= 64 << 20
        os.replace(part,path)
    payload=path.read_bytes()
    assert payload[:2] == b"\x1f\x8b"
    return {"date_utc":day,"symbol":coin+"USDT","archive_path":rel,"url":url,
            "bytes":len(payload),"sha256":sha256(payload).hexdigest()}

with ThreadPoolExecutor(max_workers=6) as workers:
    receipts = list(workers.map(download,[(day,coin) for day in DAYS for coin in ("BTC","ETH")]))
protocol_hash=sha256((ROOT/"protocol.md").read_bytes()).hexdigest()
data={"protocol_sha256":protocol_hash,"historical_quote_archives":receipts}
(ROOT/"archive-receipts.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
print(f"Staged {len(receipts)} tapes, {sum(r['bytes'] for r in receipts):,} bytes")
