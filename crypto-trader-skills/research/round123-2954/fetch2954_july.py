from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import file_digest
from urllib.request import urlopen
import sys

root=Path(sys.argv[1])
dates=("2023-07-01","2023-08-17")
types=("bookTicker","aggTrades")
base="https://data.binance.vision/data/futures/um/daily"
def get(item):
    day, kind = item
    name=f"BTCUSDT-{kind}-{day}.zip"
    path=root/name
    side=path.with_suffix(".zip.CHECKSUM")
    url=f"{base}/{kind}/BTCUSDT/{name}"
    if not side.exists():
        with urlopen(url+".CHECKSUM",timeout=25) as response:
            side.write_bytes(response.read(200))
    if not path.exists():
        tmp=path.with_suffix(".part")
        with urlopen(url,timeout=25) as response, tmp.open("wb") as out:
            while block:=response.read(2_097_152):
                out.write(block)
                assert out.tell() <= 325_000_000
        tmp.replace(path)
    with path.open("rb") as source:
        assert file_digest(source,"sha256").hexdigest()==side.read_text().split()[0]
    print(path.name,path.stat().st_size,flush=True)
with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(get,[(day,kind) for day in dates for kind in types]))
