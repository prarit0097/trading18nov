"""Download Binance public historical funding and checksummed mark candles."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT=Path(__file__).parent
BASE="https://data.binance.vision/data/futures/um/monthly/markPriceKlines"
API="https://fapi.binance.com/fapi/v1/fundingRate"
PAIRS=("BTCUSDT","ETHUSDT")
MONTHS=("2022-11","2022-12",*(f"2023-{x:02}" for x in range(1,12)))
def get(url):
    with urlopen(url,timeout=25) as response:
        return response.read()
def stamp(y,m,d,h=0):
    return int(datetime(y,m,d,h,tzinfo=UTC).timestamp()*1000)
def historical_funding(pair, first, end):
    url=API+"?"+urlencode({"symbol":pair,"startTime":first,"endTime":end-1,"limit":1000})
    output=ROOT/f"funding-{pair}-{first}.json"
    if not output.exists():
        raw=get(url)
        assert isinstance(json.loads(raw),list)
        output.write_bytes(raw)
    rows=json.loads(output.read_bytes())
    assert all(r.get("symbol")==pair for r in rows)
    print(output.name,len(rows),sum(r.get("markPrice") not in (None,"") for r in rows),flush=True)
def mark(pair,month):
    target=ROOT/f"mark-{pair}-1h-{month}.zip"
    checksum=target.with_suffix(".zip.CHECKSUM")
    file=f"{pair}-1h-{month}.zip"
    source = BASE if len(month)==7 else BASE.replace("/monthly/","/daily/")
    url=f"{source}/{pair}/1h/{file}"
    if not checksum.exists():
        checksum.write_bytes(get(url+".CHECKSUM"))
    if not target.exists():
        target.write_bytes(get(url))
    assert sha256(target.read_bytes()).hexdigest()==checksum.read_text().split()[0]
def main():
    begin, split, end=stamp(2022,11,13,16),stamp(2023,5,14),stamp(2023,11,19,16)
    with ThreadPoolExecutor(max_workers=6) as e:
        tasks=[e.submit(historical_funding,p,a,b) for p in PAIRS for a,b in ((begin,split),(split,end))]
        periods=(*MONTHS,"2023-02-24")
        tasks.extend(e.submit(mark,p,m) for p in PAIRS for m in periods)
        for task in tasks:
            task.result()
    print("Complete mark archives",len(PAIRS)*len(periods),flush=True)
if __name__=="__main__":
    main()
