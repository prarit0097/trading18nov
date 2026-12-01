from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.parse import quote
import json
import requests

ROOT=Path(__file__).resolve().parent
A=ROOT/"public"
FMZ="https://www.fmz.com"
TV="https://www.tradingview.com/script/6VfA6sTZ-noro-s-zz-strategy-v1-0/"
BASE="https://data.binance.vision/data/futures/um/"
SOURCES={
    "pinned2954.md":"https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/"+quote("基于ZigZag的趋势追踪策略ZigZag-Based-Trend-Following-Strategy.md"),
    "publisher.html":FMZ+"/strategy/430572",
    "chart2954.png":FMZ+"/upload/asset/195b667574c43be95b7.png",
    "settings-2023.png":FMZ+"/upload/asset/28e144a607cf6db6c50f6.png",
    "manual-2023.html":"https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293",
    "pine-context.html":"https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/",
    "author-link.html":TV,
    "author-wayback.json":"https://archive.org/wayback/available?url="+TV,
    "BTCUSDT-aggTrades-2023-01-13.zip":BASE+"daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-01-13.zip",
    "BTCUSDT-bookDepth-2023-01-13.zip":BASE+"daily/bookDepth/BTCUSDT/BTCUSDT-bookDepth-2023-01-13.zip",
}

for date in (*(f"2022-{m:02}" for m in range(5,13)),*(f"2023-{m:02}" for m in range(1,5))):
    for spec in ("klines","markPriceKlines","fundingRate"):
        for market in ("BTCUSDT","ETHUSDT") if spec=="klines" else ("BTCUSDT",):
            interval="/1h" if spec!="fundingRate" else ""
            basename=f"{market}-{interval[1:] or spec}-{date}.zip"
            file=basename if spec!="markPriceKlines" else "mark-"+basename
            SOURCES[file]=f"{BASE}monthly/{spec}/{market}{interval}/{basename}"
for date in ("2023-01-12","2023-01-13","2023-04-12","2023-04-13"):
    file=f"BTCUSDT-1m-{date}.zip"
    SOURCES[file]=BASE+"daily/klines/BTCUSDT/1m/"+file

def fetch(entry):
    n,url=entry
    response=requests.get(url,timeout=(8,25))
    if n!="author-link.html":
        response.raise_for_status()
    content=response.content
    digest=sha256(content).hexdigest()
    if n.endswith(".zip"):
        raw=requests.get(url+".CHECKSUM",timeout=12)
        raw.raise_for_status()
        assert raw.text.split()[0]==digest
        (A/(n+".CHECKSUM")).write_bytes(raw.content)
    (A/n).write_bytes(content)
    return n,{"url":url,"sha256":digest,"status":response.status_code,"bytes":len(content)}

if __name__=="__main__":
    A.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=7) as p:
        m=dict(p.map(fetch,SOURCES.items()))
    (ROOT/"staged2954.json").write_bytes((json.dumps(m,indent=2,sort_keys=True)+"\n").encode())
    print("Checked",len(m),"public sources and market archives")
