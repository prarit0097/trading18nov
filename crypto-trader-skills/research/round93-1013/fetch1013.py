from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import urllib.request
from urllib.error import HTTPError
from urllib.parse import urlencode

HERE=Path(__file__).resolve().parent
ARCHIVE="https://data.binance.vision/data/futures/um/monthly"
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/Trading-Strategy-Following-Dual-Timeframe-Trends.md"
EIA="https://www.eia.gov/dnav/pet/hist/RCLC1D.htm"
files=[(SOURCE,"source1013.md"),(EIA,"eia-wti.html")]
for asset in ("BTCUSDT","ETHUSDT"):
    for month in ("2023-08","2023-09"):
        for kind,interval,prefix in (("klines","15m",""),("markPriceKlines","1m","mark-"),("fundingRate","fundingRate","")):
            file=f"{asset}-{interval}-{month}.zip"
            url=f"{ARCHIVE}/{kind}/{asset}/"+(f"{interval}/" if kind!="fundingRate" else "")+file
            files.extend([(url+end,prefix+file+end) for end in ("",".CHECKSUM")])


def get(item):
    url,name=item
    path=HERE/name
    if not path.exists():
        with urllib.request.urlopen(url,timeout=30) as inp:
            body=inp.read(5_000_001)
            assert 0<len(body)<5_000_001,name
        path.write_bytes(body)
    return name,path.stat().st_size


source_dir=HERE.parent.parent/"round92"/"dual2248"
for name in ("wti-60m.csv","wti-daily.csv","eia-wti.html"):
    src=source_dir/name
    dst=HERE/name
    if src.is_file() and not dst.exists():
        shutil.copyfile(src,dst)

with ThreadPoolExecutor(6) as pool:
    acquired=dict(pool.map(get,files))
print("public files verified for download",len(acquired))

control={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":14400000,
         "from":1691769600,"to":1694390400,"feeder":"local","depth":5,"trades":0,"custom":0}
for symbol in ("BTC_USDT.swap","USOIL"):
    path=HERE/f"native-control-{symbol}.json"
    if path.exists():
        continue
    url="https://q.fmz.com/data/history?"+urlencode({**control,"symbol":symbol})
    try:
        with urllib.request.urlopen(url,timeout=20) as response:
            assert symbol=="BTC_USDT.swap" and response.status==200
            body=response.read(500_000)
    except HTTPError as error:
        assert symbol=="USOIL" and error.code==500
        body=error.read(1000)
    path.write_bytes(body)
