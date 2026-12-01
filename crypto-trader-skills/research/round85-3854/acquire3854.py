"""Acquire and pin public market data chosen by earliest first-day coverage."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
import json
import requests

DIR=Path(__file__).resolve().parent
base="https://data.binance.vision/data/spot/daily"
vendor="https://datasets.tardis.dev/v1/binance"
sources = {
    "candles-20190331.zip": f"{base}/klines/BTCUSDT/1m/BTCUSDT-1m-2019-03-31.zip",
    "candles-20190401.zip": f"{base}/klines/BTCUSDT/1m/BTCUSDT-1m-2019-04-01.zip",
    "agg-20190401.zip": f"{base}/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2019-04-01.zip",
    "tardis-l25.csv.gz": f"{vendor}/book_snapshot_25/2019/04/01/BTCUSDT.csv.gz",
    "tardis-trades.csv.gz": f"{vendor}/trades/2019/04/01/BTCUSDT.csv.gz",
}


def get_file(name,url):
    p=DIR/name
    if not p.is_file() or not p.stat().st_size:
        r=requests.get(url,timeout=60)
        r.raise_for_status()
        p.write_bytes(r.content)
    with p.open("rb") as data:
        sha=file_digest(data,"sha256").hexdigest()
    if name.endswith(".zip"):
        p_sha=DIR/(name+".CHECKSUM")
        if not p_sha.is_file():
            r=requests.get(url+".CHECKSUM",timeout=15)
            r.raise_for_status()
            p_sha.write_bytes(r.content)
        assert p_sha.read_text().split()[0]==sha
    print(name,p.stat().st_size,sha,flush=True)
    return name,{"url":url,"sha256":sha}


if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=5) as p:
        got=dict(p.map(lambda kv:get_file(*kv),sources.items()))
    (DIR/"market-sources.json").write_text(json.dumps(got,indent=2)+"\n",encoding="utf8")
