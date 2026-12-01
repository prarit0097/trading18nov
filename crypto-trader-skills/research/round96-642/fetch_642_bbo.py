from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'archive'
ROUTE = 'https://api.coinmarketcap.com/v2/ticker/825/'
MARKETS = {
    'okex': ('spot', ['BTC-USDT', 'ETH-USDT']),
    'okex-futures': ('futures', ['BTC-USD-200403', 'ETH-USD-200403']),
}
PLAN = {'legacy-cmc-original': (ROUTE, None), 'cmc-migration-page': ('https://pro.coinmarketcap.com/migrate/', None)}
for venue, (scope, symbols) in MARKETS.items():
    for minute in (1364, 1365, 1366):
        PLAN[f'apr01-{venue}-{minute}'] = (
            f'https://api.tardis.dev/v1/data-feeds/{venue}',
            {'from': '2020-04-01', 'offset': minute,
             'filters': json.dumps([{'channel': f'{scope}/{key}', 'symbols': symbols}
                                    for key in ('ticker', 'depth')])}
        )


def download(item):
    name, (url, params) = item
    try:
        with requests.get(url, params=params, timeout=(10, 25), stream=True) as response:
            block = response.raw.read(12_000_000, decode_content=True)
            assert len(block) < 12_000_000
            path = ARCHIVE / (name + '.body')
            path.write_bytes(block)
            text = block.decode('utf8', 'ignore')
            if 'migrate' in name or 'migration' in name:
                shape = 'migration text' if 'March 5, 2020' in text else 'no dated migration text in this response'
            else:
                try:
                    json.loads(text)
                    shape = 'JSON'
                except json.JSONDecodeError:
                    shape = 'HTML' if text.lstrip().lower().startswith(('<!doctype html', '<html')) else 'line stream or text'
            return name, {'url': response.url, 'http_status': response.status_code, 'content_type': response.headers.get('content-type'),
                          'bytes': len(block), 'sha256': sha256(block).hexdigest(), 'shape': shape}
    except (OSError, requests.RequestException) as error:
        return name, {'url': url, 'error': str(error)}


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = dict(pool.map(download, PLAN.items()))
    (ROOT/'targeted642.json').write_text(json.dumps(results, indent=2)+'\n', encoding='utf8', newline='\n')
    for name, r in results.items():
        print(name, r.get('http_status'), r.get('bytes'), r.get('shape'), flush=True)

