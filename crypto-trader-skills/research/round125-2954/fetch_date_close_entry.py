from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from urllib.request import urlopen
import sys
root=Path(sys.argv[1])
days=("2023-06-21","2023-10-01")
base="https://data.binance.vision/data/futures/um/daily"
def get(a):
    day,kind=a
    name=f"BTCUSDT-{kind}-{day}.zip"
    file=root/name
    side=file.with_suffix(".zip.CHECKSUM")
    url=f"{base}/{kind}/BTCUSDT/{name}"
    for target,request in ((side,url+".CHECKSUM"),(file,url)):
        if target.is_file():continue
        temporary=target.with_suffix(".part")
        with urlopen(request,timeout=25) as src,temporary.open("wb") as out:
            while block:=src.read(1048576):
                out.write(block)
                assert out.tell()<=280_000_000
        temporary.replace(target)
    with file.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()==side.read_text().split()[0]
    print(file.name,file.stat().st_size,flush=True)
with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(get,[(day,kind) for day in days for kind in ("bookTicker","aggTrades")]))
