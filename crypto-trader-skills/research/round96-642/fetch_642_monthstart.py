from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

BASE = Path(__file__).resolve().parent
ARCHIVE = BASE / 'archive'
ARCHIVE.mkdir(exist_ok=True)
DAYS = {
    '2019-11-01': ['191101', '191108'],
    '2019-12-01': ['191206'],
    '2020-03-01': ['200306'],
    '2020-04-01': ['200403'],
}
CMC = 'https://api.coinmarketcap.com/data-api/v3.1/cryptocurrency/historical'
JOBS = {}
for day, deliveries in DAYS.items():
    start = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
    JOBS[f'{day}-cmc15m.json'] = (CMC, {
        'id': 825, 'convertId': 2781, 'timeStart': start, 'timeEnd': start + 86399, 'interval': '15m'
    })
    for asset in ('BTC', 'ETH'):
        for venue, symbol in [('okex', f'{asset}-USDT')] + [('okex-futures', f'{asset}-USD-{delivery}') for delivery in deliveries]:
            filename = f'{day}-{symbol}-trades.csv.gz'
            url = f'https://datasets.tardis.dev/v1/{venue}/trades/{day.replace("-", "/")}/{symbol}.csv.gz'
            JOBS[filename] = (url, None)

def fetch(task):
    filename, (url, query) = task
    output = ARCHIVE / filename
    try:
        with requests.get(url, params=query, timeout=(10, 24), stream=True) as response:
            response.raise_for_status()
            length = 0
            digest = sha256()
            temporary = output.with_suffix(output.suffix + '.partial')
            with temporary.open('wb') as file:
                for part in response.iter_content(524288):
                    length += len(part)
                    if length > 20_000_000:
                        raise ValueError('file exceeds plan')
                    digest.update(part)
                    file.write(part)
            temporary.replace(output)
            return filename, {'url': response.url, 'bytes': length, 'sha256': digest.hexdigest()}
    except (OSError, requests.RequestException, ValueError) as error:
        return filename, {'url': url, 'error': str(error)}

if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = dict(pool.map(fetch, JOBS.items()))
    (BASE / 'inputs642.json').write_text(json.dumps(rows, indent=2) + '\n', encoding='utf8', newline='\n')
    for name, receipt in rows.items():
        print(name, receipt.get('bytes') or receipt.get('error'), flush=True)

