from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests


ROOT = Path(__file__).resolve().parent
records = json.loads((ROOT / 'coinex831-capture-receipts.json').read_bytes())
confirmed = {
    'trades_2023_05': records['native-ethbtc-may23-trade_history']['file_url'],
    'minutes_2023_04': records['native-ethbtc-apr23-kline']['file_url'],
}
plans = []
for kind, control in confirmed.items():
    assert urlsplit(control).hostname == 'file.coinexstatic.com'
    for pair in ('ETHBTC', 'ETHBCH', 'LTCBCH', 'XRPBCH', 'CETBCH'):
        plans.append((kind, pair, control.replace('/ETHBTC-', '/' + pair + '-')))
plans.append(('minutes_2021_04', 'ETHBCH', confirmed['minutes_2023_04'].replace('/ETHBTC-', '/ETHBCH-').replace('2023-04', '2021-04')))
plans.append(('minutes_2021_04', 'ETHBTC', confirmed['minutes_2023_04'].replace('2023-04', '2021-04')))


def capture(plan):
    kind, pair, url = plan
    label = kind + '-' + pair
    try:
        with requests.get(url, timeout=(5, 10), stream=True, headers={'Range': 'bytes=0-4095'}) as response:
            sample = response.raw.read(4096, decode_content=False)
            name = label + '.prefix'
            (ROOT / name).write_bytes(sample)
            receipt = dict(url=url, status=response.status_code, content_range=response.headers.get('Content-Range'), content_type=response.headers.get('Content-Type'), content_length=response.headers.get('Content-Length'), sample=name, bytes=len(sample), sha256=sha256(sample).hexdigest(), zip_header=sample.startswith(b'PK\x03\x04'))
            return label, receipt
    except requests.RequestException as error:
        return label, dict(url=url, error=type(error).__name__)


with ThreadPoolExecutor(max_workers=12) as pool:
    receipts = dict(pool.map(capture, plans))
payload = (json.dumps(receipts, indent=2) + '\n').encode()
(ROOT / 'coinex831-direct-file-receipts.json').write_bytes(payload)
print(sha256(payload).hexdigest())
for name, receipt in receipts.items():
    print(name, receipt.get('status'), receipt.get('content_range'), receipt.get('content_length'), receipt.get('zip_header'), receipt.get('error'))
