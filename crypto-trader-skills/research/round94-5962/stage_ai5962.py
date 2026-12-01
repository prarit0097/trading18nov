from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
SITE = 'https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1s/'
DATES = ('2025-03-03', '2025-03-04', '2025-03-05', '2025-03-06', '2025-03-07')


def download(day):
    file = f'BTCUSDT-1s-{day}.zip'
    with urlopen(SITE + file + '.CHECKSUM', timeout=20) as handle:
        receipt = handle.read()
    checksum, name = receipt.decode().split()
    assert name == file
    target = HERE / file
    if not target.exists():
        with urlopen(SITE + file, timeout=45) as handle:
            data = handle.read(12*1024*1024+1)
        assert len(data) <= 12*1024*1024
        assert sha256(data).hexdigest() == checksum
        target.write_bytes(data)
    assert sha256(target.read_bytes()).hexdigest() == checksum
    target.with_suffix('.zip.CHECKSUM').write_bytes(receipt)
    return file, target.stat().st_size, checksum

with ThreadPoolExecutor(max_workers=5) as pool:
    for check in pool.map(download, DATES):
        print(*check)
