from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parent
BASE = 'https://api.coinex.com/v2/spot/kline'
DOCS = {
    'v2-integration': 'https://docs.coinex.com/api/v2/guide',
    'v2-kline': 'https://docs.coinex.com/api/v2/spot/market/http/list-market-kline',
    'v1-changelog': 'https://docs.coinex.com/api/v1/',
    'v2-changelog': 'https://docs.coinex.com/api/v2/changelog',
    'v2-launch': 'https://www.coinex.com/en/announcements/detail/24081321518612',
}


def timestamp(date):
    return int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp() * 1000)


def capture(item):
    name, (url, params) = item
    try:
        reply = requests.get(url, params=params, timeout=(7, 10),
                             headers={'Accept': 'application/json, text/html', 'User-Agent': 'CoinEx-public-market-research'})
    except requests.exceptions.RequestException as error:
        return name, {'url': url, 'params': params, 'transport_failure': type(error).__name__}
    file = name + '.body'
    (ROOT / file).write_bytes(reply.content)
    record = {'url': reply.url, 'params': params, 'status': reply.status_code,
              'content_type': reply.headers.get('Content-Type'),
              'body_file': file, 'sha256': sha256(reply.content).hexdigest()}
    if params:
        try:
            body = reply.json()
        except requests.exceptions.JSONDecodeError:
            record['json_response'] = False
        else:
            record['json_response'] = True
            bars = body.get('data')
            record.update(code=body.get('code'), message=body.get('message'),
                          rows=len(bars) if isinstance(bars, list) else None)
            if isinstance(bars, list) and bars:
                mills = [row['created_at'] for row in bars]
                record['range_ms'] = [min(mills), max(mills)]
    return name, record


def main():
    start, end = timestamp('2023-05-01'), timestamp('2023-05-10')
    urls = {name: (url, None) for name, url in DOCS.items()}
    for market in ('ETHBCH', 'BTCUSDT'):
        common = {'market': market, 'limit': 20, 'period': '1day'}
        urls[market.lower() + '-may-2023'] = (
            BASE, common | {'start_time': start, 'end_time': end})
    urls['btcusdt-latest-control'] = (BASE, {'market': 'BTCUSDT', 'limit': 1, 'period': '1day'})
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        records = dict(pool.map(capture, urls.items()))
    (ROOT / 'capture-receipts.json').write_bytes((json.dumps(records, indent=2) + '\n').encode())
    for name, result in records.items():
        print(name, result.get('status'), result.get('code'), result.get('rows'), result.get('range_ms'), result.get('transport_failure'))


if __name__ == '__main__':
    main()

