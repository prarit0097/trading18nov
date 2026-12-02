from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,UTC
from decimal import Decimal
import hashlib,json,sys
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

root=Path(sys.argv[1]); selected=json.loads((root/"candidate-receipt.json").read_bytes())["selected"]
base="https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT"
def market_tick(item):
    day, threshold, is_buy = item
    limit=Decimal(threshold)
    name=f"BTCUSDT-aggTrades-{day}.zip"
    path=root/name
    checksum=path.with_suffix(".zip.CHECKSUM")
    for file,url in ((checksum,f"{base}/{name}.CHECKSUM"),(path,f"{base}/{name}")):
        if file.is_file(): continue
        tmp=file.with_suffix(".part")
        with urlopen(url,timeout=25) as resp,tmp.open("wb") as out:
            while part:=resp.read(1048576):
                out.write(part)
                assert out.tell()<=80_000_000
        tmp.replace(file)
    with path.open("rb") as stream:
        digest=hashlib.file_digest(stream,"sha256").hexdigest()
    assert digest==checksum.read_text().split()[0]
    with ZipFile(path) as z,z.open(z.namelist()[0]) as f:
        header=f.readline().strip()
        assert header==b"agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker"
        prev=(-1,-1)
        for idx,line in enumerate(f,1):
            row=line.strip().split(b",")
            price=Decimal(row[1].decode())
            pair=(int(row[5]),int(row[0]))
            assert pair>prev
            prev=pair
            if (is_buy and price>=limit) or (not is_buy and price<=limit):
                t=pair[0]
                dt=datetime.fromtimestamp(t/1000,UTC)
                return {"day":day,"hour":dt.strftime("%H"),"print_utc":dt.isoformat(),"trade_ms":t,
                        "trigger":threshold,"price":str(price),"agg_trade_id":pair[1],
                        "rows_before":idx-1,"sha256":digest,"url":f"{base}/{name}"}
    raise AssertionError(f"Missing threshold {day}")
with ThreadPoolExecutor(max_workers=4) as pool:
    ticks=list(pool.map(market_tick,[leg for row in selected for leg in ((row["entry"],row["enter"],True),(row["exit"],row["leave"],False))]))
(root/"later-triggers.json").write_text(json.dumps(ticks,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(ticks,indent=1))

