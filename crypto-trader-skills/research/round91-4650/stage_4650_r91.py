from pathlib import Path
from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import json
import requests

ROOT=Path(__file__).resolve().parent
A=ROOT/"public"
FMZ="https://www.fmz.com"
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/"+quote("指标驱动型止损止盈策略An-Indicator-Driven-Stop-Loss-and-Take-Profit-Strategy.md")
ARCHIVE="https://data.binance.vision/data/futures/um/monthly/"
SOURCES={
    "4650.md":SOURCE,
    "publisher.png":FMZ+"/upload/asset/d761aeb2d9d27ca74e.png",
    "publisher.html":FMZ+"/strategy/431665",
    "publisher-2023.html":"https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665",
    "pine-fmz.html":FMZ+"/doc/9293",
    "fmz-doc-2023-en.html":"https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293",
    "fmz-doc-2023-zh.html":"https://web.archive.org/web/20230726054647id_/https://www.fmz.com/bbs-topic/9315",
    "fmz-template-2023-en.png":FMZ+"/upload/asset/28e144a607cf6db6c50f6.png",
    "fmz-template-settings.png":FMZ+"/upload/asset/28e2a5dc32f814916edf9.png",
    "fmz-matching.html":FMZ+"/user-guide/backtesting-system/backtest-modes-and-order-matching",
    "fmz-synthetic-ticks.html":FMZ+"/bbs-topic/9127",
    "BTCUSDT-aggTrades-2023-09-11.zip":
        "https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-09-11.zip",
}
for yearmonth in ("2022-12",*(f"2023-{x:02d}" for x in range(1,12))):
    basename=f"BTCUSDT-1h-{yearmonth}.zip"
    SOURCES[basename]=ARCHIVE+"klines/BTCUSDT/1h/"+basename
    if yearmonth.startswith("2023"):
        SOURCES["mark-"+basename]=ARCHIVE+"markPriceKlines/BTCUSDT/1h/"+basename
        fundname=f"BTCUSDT-fundingRate-{yearmonth}.zip"
        SOURCES[fundname]=ARCHIVE+"fundingRate/BTCUSDT/"+fundname

def fetch(item):
    name,url=item
    r=requests.get(url,timeout=(8,20))
    r.raise_for_status()
    data=r.content
    digest=sha256(data).hexdigest()
    if name.endswith(".zip"):
        check=requests.get(url+".CHECKSUM",timeout=(7,15))
        check.raise_for_status()
        assert digest==check.text.split()[0],name
        (A/(name+".CHECKSUM")).write_bytes(check.content)
    (A/name).write_bytes(data)
    print(name,len(data),digest,flush=True)
    return name,{"url":url,"sha256":digest,"bytes":len(data)}

if __name__=="__main__":
    A.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        manifest=dict(pool.map(fetch,SOURCES.items()))
    (ROOT/"r91-staged-4650.json").write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
