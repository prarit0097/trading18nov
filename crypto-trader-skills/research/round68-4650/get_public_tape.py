from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
from urllib.request import Request, urlopen

base = 'https://data.binance.vision/data/futures/um'
artifacts = [
    'monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2023-02.zip',
    'monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2023-11.zip',
    'monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2023-02.zip',
    'daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-02-09.zip',
    'daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-02-13.zip',
    'daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-02-15.zip',
]
def fetch(url):
    with urlopen(Request(url, headers={'User-Agent': 'historical-research/1.0'}), timeout=45) as response:
        return response.read()

def download(relative):
    url = f'{base}/{relative}'
    path = Path(relative.rsplit('/', 1)[-1])
    checksum = fetch(url + '.CHECKSUM').decode().split()[0]
    content = path.read_bytes() if path.exists() else fetch(url)
    calculated = sha256(content).hexdigest()
    assert calculated == checksum, url
    path.write_bytes(content)
    return {'file': path.name, 'url': url, 'checksum_url': url+'.CHECKSUM', 'sha256': calculated, 'bytes': len(content)}

with ThreadPoolExecutor(max_workers=5) as pool:
    output = list(pool.map(download, artifacts))
Path('archive-manifest.json').write_bytes((json.dumps(output, indent=2)+'\n').encode())
print(json.dumps(output))
