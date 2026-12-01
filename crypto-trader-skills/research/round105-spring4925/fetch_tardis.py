from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from json import dumps, loads
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parent
base = 'https://datasets.tardis.dev/v1/kucoin-futures'
probes = {'coverage': 'https://api.tardis.dev/v1/exchanges/kucoin-futures',
          'january25-quotes': f'{base}/quotes/2024/01/25/XBTUSDTM.csv.gz',
          'january25-trades': f'{base}/trades/2024/01/25/XBTUSDTM.csv.gz',
          'march01-quotes': f'{base}/quotes/2024/03/01/XBTUSDTM.csv.gz',
          'march01-trades': f'{base}/trades/2024/03/01/XBTUSDTM.csv.gz'}

def capture(item):
    name, url = item
    try:
        reply = urlopen(Request(url, headers={'User-Agent': 'historical-research/1.0'}), timeout=22)
    except HTTPError as error:
        reply = error
    with reply:
        data = reply.read()
        report = {'url': url, 'status': reply.code, 'size': len(data), 'sha256': sha256(data).hexdigest()}
        if name == 'coverage' and reply.code == 200:
            report['symbols'] = [x for x in loads(data)['availableSymbols'] if x['id'] in ('XBTUSDTM','XBTUSDM','ETHUSDTM','ETHUSDM')]
        if reply.code != 200:
            report['body'] = data.decode('utf-8', errors='replace')[:500]
        if name.startswith('march') and reply.code == 200:
            (root / f'{name}.csv.gz').write_bytes(data)
    return name, report

with ThreadPoolExecutor() as pool:
    result = dict(pool.map(capture, probes.items()))
(root / 'tardis-oldest-response.json').write_text(dumps(result,indent=2) + '\n', encoding='utf-8')
print(dumps(result,indent=2))
