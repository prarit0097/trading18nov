"""Fetch and checksum the four issuer aggregate trade archives for July 1 rule validation."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

root=Path(sys.argv[1])
def stage(item):
    coin, day=item
    symbol=coin+"USDT"
    name=f"{symbol}-aggTrades-{day}.zip"
    url=f"https://data.binance.vision/data/spot/daily/aggTrades/{symbol}/{name}"
    with urlopen(url+".CHECKSUM",timeout=20) as response:
        expected, filename=response.read(500).decode("ascii").split()
        assert filename==name
    out=root/name
    if not out.exists():
        with urlopen(url,timeout=35) as response:
            data=response.read(60_000_001)
        assert len(data)<=60_000_000 and sha256(data).hexdigest()==expected
        out.write_bytes(data)
    assert sha256(out.read_bytes()).hexdigest()==expected
    return {"symbol":symbol,"date_utc":day,"file":name,"sha256":expected,"url":url,"bytes":out.stat().st_size}

with ThreadPoolExecutor(max_workers=4) as workers:
    receipts=list(workers.map(stage,[(coin,day) for coin in ("BTC","ETH") for day in ("2022-06-30","2022-07-01")]))
(root/"july-trade-receipts.json").write_text(json.dumps(receipts,indent=2)+"\n",encoding="utf-8",newline="\n")
print(f"Verified {len(receipts)} Binance aggregate trade archives against issuer checksums.")
