from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from decimal import Decimal as D
from hashlib import sha256
from zipfile import ZipFile
import csv
import json
import io

ROOT = Path(__file__).resolve().parent
DAYS = ["2022-08-01","2022-10-01","2022-11-01",*(f"2026-{m:02d}-01" for m in range(1,12))]
MARKETS = ["BTCUSDT","ETHUSDT"]
ARCHIVE = "https://data.binance.vision/data/futures/um/daily/klines/"


def get_file(path, url):
    if not path.exists():
        request = Request(url, headers={"User-Agent":"public-market-research/1.0"})
        with urlopen(request,timeout=30) as response:
            path.write_bytes(response.read())
    return path.read_bytes()


def evaluate(task):
    market,date=task
    name=f"{market}-1m-{date}.zip"
    url=ARCHIVE+f"{market}/1m/"+name
    raw=get_file(ROOT/name,url)
    digest=sha256(raw).hexdigest()
    assert get_file(ROOT/(name+".CHECKSUM"),url+".CHECKSUM").decode().split()[0]==digest,name
    with ZipFile(io.BytesIO(raw)) as archive:
        all_rows=list(csv.reader(archive.read(archive.namelist()[0]).decode().splitlines()))
    bars=[(int(t)//1000,D(o),D(h),D(l),D(c)) for t,o,h,l,c,*_ in all_rows if t.isdigit()]
    assert len(bars)==1440
    assert all(b[0]-a[0]==60 for a,b in zip(bars,bars[1:]))
    found=[]
    # Five-minute refresh means the first maker rung can fill only when the
    # trading range crosses the authored double spread within the elected window.
    # Sample the launch clock every 5m. A candle opens near, not at, the BBO mid.
    for i in range(0,1434,5):
        t,op,*_=bars[i]
        up=max(b[2] for b in bars[i:i+5])/op
        down=min(b[3] for b in bars[i:i+5])/op
        if up>D("1.0201") or down<D(".9801"):
            found.append({"start_s":t,"sell_proxy":str(up),"buy_proxy":str(down)})
    return {"market":market,"date":date,"archive":url,"digest":digest,"launch_screen":found}


def main():
    with ThreadPoolExecutor(6) as pool:
        results=list(pool.map(evaluate,((m,d) for m in MARKETS for d in DAYS)))
    for day in results:
        if day["launch_screen"]:
            print(day["market"],day["date"],day["launch_screen"])
    (ROOT/"predeclared-launch-screen.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
