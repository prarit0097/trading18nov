import concurrent.futures
import gzip
from pathlib import Path
import sys

import requests

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
root.mkdir(parents=True, exist_ok=True)
pinned_source = 'https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E6%B5%B7%E9%BE%9F%E6%B1%A4%E7%AD%96%E7%95%A5%E5%8F%8D%E8%B6%8B%E5%8A%BF%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5.md'
first_four_hours_end_us = 1564632000000000

def collect_prefix(pair):
    asset, message_kind = pair
    destination = root / f'{asset}-{message_kind}-240m.csv'
    url = f'https://datasets.tardis.dev/v1/okex-swap/{message_kind}/2019/08/01/{asset}-USD-SWAP.csv.gz'
    with requests.get(url, stream=True, timeout=(15,30)) as response:
        response.raise_for_status()
        with gzip.GzipFile(fileobj=response.raw) as source, destination.open('wb') as file:
            file.write(source.readline())
            for line in source:
                if int(line.split(b',',4)[3]) >= first_four_hours_end_us:
                    break
                file.write(line)
    return destination

response = requests.get(pinned_source, timeout=(15, 30))
response.raise_for_status()
(root / 'pinned.body').write_bytes(response.content)
files = [(asset, kind) for asset in ('BTC', 'ETH') for kind in ('quotes', 'trades')]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
    for path in executor.map(collect_prefix, files):
        print(path.name, path.stat().st_size)
