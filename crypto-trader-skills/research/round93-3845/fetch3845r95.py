from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json

ROOT=Path(__file__).resolve().parent
BASE="https://data.binance.vision/data/futures/um/monthly"
FILES={}
for folder,interval,prefix in (("klines","1m",""),("markPriceKlines","1m","mark-"),("fundingRate","fundingRate","")):
    n=f"ETHUSDT-{interval}-2024-01.zip"
    url=f"{BASE}/{folder}/ETHUSDT/"+("1m/" if folder!="fundingRate" else "")+n
    FILES.update({prefix+n+ext:url+ext for ext in ("",".CHECKSUM")})
start=int(datetime(2024,1,8,16,tzinfo=UTC).timestamp())
end=int(datetime(2024,1,15,16,tzinfo=UTC).timestamp())
for symbol in ("BTC_USDT.swap","NGAS"):
    FILES[f"control-{symbol}.dat"]="https://q.fmz.com/data/history?"+urlencode(
        {"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":14400000,
         "from":start,"to":end,"feeder":"local","depth":5,"trades":0,"custom":0,"symbol":symbol})


def fetch(item):
    n,url=item
    request=Request(url)
    try:
        with urlopen(request,timeout=35) as response:
            status=response.status
            payload=response.read(5_000_001)
    except HTTPError as exc:
        if n!="control-NGAS.dat" or exc.code!=500:
            raise
        status=exc.code
        payload=exc.read(2000)
    assert 0<len(payload)<=5_000_000
    (ROOT/n).write_bytes(payload)
    return n,{"url":url,"http":status,"bytes":len(payload)}


if __name__=="__main__":
    with ThreadPoolExecutor(6) as pool:
        info=dict(pool.map(fetch,FILES.items()))
    (ROOT/"download-receipts.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(len(info),{n:info[n]["http"] for n in info})
