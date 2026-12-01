from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import urllib.request
from urllib.error import HTTPError
from urllib.parse import urlencode

ROOT=Path(__file__).resolve().parent
RESEARCH=ROOT.parent.parent
ARCHIVE="https://data.binance.vision/data/futures/um/monthly"
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%A4%9A%E6%97%B6%E6%AE%B5MACD-StochRSI%E7%BB%84%E5%90%88%E7%AD%96%E7%95%A5Multi-Timeframe-MACD-StochRSI-Combo-Strategy.md"
EIA="https://www.eia.gov/dnav/ng/hist/rngc1d.htm"
FILES=[(SOURCE,"source4021.md"),(EIA,"eia-ng.html")]
for symbol in ("BTCUSDT","ETHUSDT"):
    for month in ("2023-08","2023-09"):
        for folder,interval,prefix in (("klines","15m",""),("markPriceKlines","1m","mark-"),("fundingRate","fundingRate","")):
            name=f"{symbol}-{interval}-{month}.zip"
            url=f"{ARCHIVE}/{folder}/{symbol}/"+(f"{interval}/" if folder!="fundingRate" else "")+name
            FILES.extend((url+ext,prefix+name+ext) for ext in ("",".CHECKSUM"))


def fetch(item):
    url,name=item
    file=ROOT/name
    previous=RESEARCH/"round93"/"oil1013"/name
    if not file.exists():
        if previous.exists():
            shutil.copyfile(previous,file)
        else:
            with urllib.request.urlopen(url,timeout=30) as r:
                payload=r.read(5_000_001)
                assert 0<len(payload)<=5_000_000
            file.write_bytes(payload)
    return name,file.stat().st_size


with ThreadPoolExecutor(6) as pool:
    print("public archive downloads",len(dict(pool.map(fetch,FILES))))
par={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":14400000,
     "from":1691856000,"to":1694476800,"feeder":"local","depth":5,"trades":0,"custom":0}
for symbol in ("BTC_USDT.swap","NGAS"):
    file=ROOT/f"control-{symbol}.dat"
    if file.exists():
        continue
    item="https://q.fmz.com/data/history?"+urlencode({**par,"symbol":symbol})
    try:
        with urllib.request.urlopen(item,timeout=25) as response:
            assert response.status==200 and symbol=="BTC_USDT.swap"
            payload=response.read(500_000)
    except HTTPError as exc:
        assert symbol=="NGAS" and exc.code==500
        payload=exc.read(4000)
    file.write_bytes(payload)
