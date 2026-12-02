from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json

p=Path(__file__).resolve().parent
exchange="https://data.binance.vision/data/spot/daily"
jobs={}
for s in ("BTCFDUSD","ETHFDUSD"):
    for t in ("trades","aggTrades"):
        name=f"{s}-{t}-2023-08-04.zip"
        jobs[name]=f"{exchange}/{t}/{s}/{name}"
        jobs[name+".CHECKSUM"]=jobs[name]+".CHECKSUM"
archives=("www.fmz.com/bbs-topic/5447","www.fmz.com/bbs-topic/9091","www.fmz.com/strategy/324178",
    "www.binance.com/en/trade/BTC_FDUSD","www.binance.com/en/trade/ETH_FDUSD",
    "api.binance.com/api/v3/exchangeInfo","www.binance.com/api/v3/exchangeInfo",
    "data-api.binance.vision/api/v3/exchangeInfo?symbol=BTCFDUSD")
for name in archives:
    jobs["probe:"+name]="https://archive.org/wayback/available?"+urlencode({"url":name,"timestamp":"20230804"})
def collect(item):
    name,url=item
    try:
        with urlopen(Request(url,headers={"User-Agent":"Public historical listing research"}),timeout=17) as response:
            raw=response.read(1_500_001)
            assert response.status==200 and len(raw)<1_500_001
        receipt={"url":url,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}
        if name.startswith("probe:"):
            receipt["discovery"]=json.loads(raw)
        else:
            p.joinpath(name).write_bytes(raw)
        return name,receipt
    except OSError as error:
        return name,{"url":url,"error":str(error)}
with ThreadPoolExecutor(max_workers=12) as pool:
    results=dict(pool.map(collect,jobs.items()))
p.joinpath("1384-capture-receipts.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
for k,v in results.items():
    print(k,v.get("bytes"),v.get("error"),v.get("discovery",{}).get("archived_snapshots"))

