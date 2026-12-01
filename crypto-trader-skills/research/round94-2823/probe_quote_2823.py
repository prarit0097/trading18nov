from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
SITE = 'https://data.binance.vision/data/futures/um/daily/bookTicker/'
REQUESTS = {
    'BTCUSDT': ('2023-01-13', '2023-02-10', '2023-03-21', '2023-05-12', '2023-06-13',
                '2023-06-15', '2023-06-20', '2023-06-25', '2023-08-17', '2023-09-03', '2023-09-13',
                '2023-09-16', '2023-10-02', '2023-10-23'),
    'ETHUSDT': ('2023-01-02', '2023-01-07', '2023-02-11', '2023-05-13', '2023-10-01', '2023-10-06',
                '2023-10-11', '2023-10-23', '2023-10-25'),
}


def fetch(args):
    market, date = args
    filename = f'{market}-bookTicker-{date}.zip'
    url = f'{SITE}{market}/{filename}.CHECKSUM'
    request = Request(url, headers={'User-Agent': 'Python archived-data witness verification'})
    try:
        with urlopen(request, timeout=20) as response:
            status = response.status
            digest, checked_file = response.read().decode().split()
            assert checked_file == filename and len(digest) == 64
            value = {'sha256_from_binance': digest}
    except HTTPError as error:
        assert error.code == 404, (url, error.code)
        status = error.code
        value = {'sha256_from_binance': None}
    return dict(market=market, session_utc=date, request=url, status=status, **value)


with ThreadPoolExecutor(max_workers=6) as pool:
    receipts = list(pool.map(fetch, ((market, date) for market, dates in REQUESTS.items() for date in dates)))
found = sum(row['status'] == 200 for row in receipts)
assert 0 < found < len(receipts)
report = {'observed_utc': datetime.now(timezone.utc).isoformat(), 'method': 'GET official daily archive checksum sidecar',
          'scope': 'Bounded native and fixed-D control dates. A missing individual archive key cannot establish that every older source or date is unavailable.',
          'observed_archive_keys': len(receipts), 'published_checksums': found, 'http_404': len(receipts)-found,
          'receipts': receipts}
(HERE/'bookticker-2823-availability.json').write_text(json.dumps(report, indent=2)+'\n',encoding='utf-8')
print(len(receipts), found, [(row['market'], row['session_utc']) for row in receipts if row['status']==404])
