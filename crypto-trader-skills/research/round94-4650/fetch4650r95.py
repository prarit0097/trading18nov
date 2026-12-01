from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,UTC
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import json

ROOT=Path(__file__).resolve().parent
H=3600000
DAY=24*H


def fetch(tup):
    sym,n,iv=tup
    file=ROOT/f"fmz-{sym}-{n}.json"
    start=int(datetime(2022,12,27,tzinfo=UTC).timestamp())
    end=int(datetime(2023,11,10,tzinfo=UTC).timestamp())
    par={"detail":"true","round":"true","event":"feed","eid":"Futures_Binance","period":iv,
         "from":start,"to":end,"feeder":"local","depth":5,"trades":0,"custom":0,"symbol":sym}
    url="https://q.fmz.com/data/history?"+urlencode(par)
    if not file.exists():
        with urlopen(url,timeout=40) as response:
            assert response.status==200
            payload=response.read(4_000_001)
        assert 0<len(payload)<=4_000_000
        data=json.loads(payload)
        assert isinstance(data,dict) and data["detail"]["symbol"]==sym
        file.write_bytes(payload)
    return file.name,{"url":url,"sha256":sha256(file.read_bytes()).hexdigest(),"http":200,"bytes":file.stat().st_size}


if __name__=="__main__":
    work=[(asset,n,p) for asset in ("BTC_USDT.swap","ETH_USDT.swap") for n,p in (("1h",H),("1d",DAY))]
    with ThreadPoolExecutor(4) as pool:
        data=dict(pool.map(fetch,work))
    (ROOT/"fmz-receipts.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
    print({k:v["bytes"] for k,v in data.items()})
