from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parent
NATIVE = 'https://www.coinex.com/res/system/historical-data'
COINDESK = 'https://data-api.coindesk.com'
CRYPTOCOMPARE = 'https://data-api.cryptocompare.com'
MARKETS = 'BTC-BCH,ETH-BCH,CET-BCH,DASH-BCH,EOS-BCH,LTC-BCH,XRP-BCH'
MAY = 1682899200
APRIL = 1680307200
APRIL2021 = 1617235200
PLANS = {
    'coinex-download-page': ('https://www.coinex.com/en/markets/history', {}),
    'coindesk-spot-meta-doc': ('https://developers.coindesk.com/documentation/data-api/spot_v1_latest_instrument_metadata', {}),
    'coindesk-coinex-market': (COINDESK + '/spot/v2/markets', {'markets': 'coinex,coinbase'}),
    'coindesk-coinex-mapped': (COINDESK + '/spot/v1/markets/instruments', {'market': 'coinex', 'instrument_status': 'ACTIVE,EXPIRED,INACTIVE'}),
    'cc-coinex-mapped': (CRYPTOCOMPARE + '/spot/v1/markets/instruments', {'market': 'coinex'}),
    'cc-coinex-meta-seven': (CRYPTOCOMPARE + '/spot/v1/latest/instrument/metadata', {'market': 'coinex', 'instruments': MARKETS}),
    'cc-coinbase-meta-control': (CRYPTOCOMPARE + '/spot/v1/latest/instrument/metadata', {'market': 'coinbase', 'instruments': 'BTC-USD'}),
    'cm-coinex-market': ('https://community-api.coinmetrics.io/v4/catalog-v2/markets', {'exchanges': 'coinex', 'page_size': 25}),
    'cm-coinbase-market-control': ('https://community-api.coinmetrics.io/v4/catalog-v2/markets', {'exchanges': 'coinbase', 'page_size': 10}),
}
for pair in ('ETHBCH', 'LTCBCH', 'XRPBCH', 'CETBCH', 'ETHBTC', 'BTCUSDT'):
    for date, start, mode in (('may23', MAY, 'TRADE_HISTORY'), ('apr23', APRIL, 'KLINE'), ('apr21', APRIL2021, 'KLINE')):
        if date == 'apr21' and pair not in ('BTCUSDT', 'ETHBCH'):
            continue
        data = dict(market_type='SPOT', type=mode, market=pair, start_time=start)
        if mode == 'KLINE':
            data.update(kline_type='DEAL_PRICE', kline_interval='MINUTE')
        PLANS[f'native-{pair.lower()}-{date}-{mode.lower()}'] = (NATIVE, data)


def capture(item):
    name, (url, params) = item
    try:
        with requests.get(url, params=params, timeout=(5, 12), stream=True, headers={'User-Agent': 'Mozilla/5.0'}) as response:
            body = response.raw.read(3_500_001, decode_content=True)
            if len(body) > 3_500_000:
                return name, {'url': response.url, 'status': response.status_code, 'error': 'body exceeds size limit'}
            file = name + '.body'
            (ROOT / file).write_bytes(body)
            receipt = dict(url=response.url, status=response.status_code, file=file, bytes=len(body), sha256=sha256(body).hexdigest())
            try:
                parsed = json.loads(body)
            except ValueError:
                pass
            else:
                if isinstance(parsed, dict):
                    receipt['json_keys'] = list(parsed)
                    if name.startswith('native'):
                        receipt.update(code=parsed.get('code'), message=parsed.get('message'), file_url=(parsed.get('data') or {}).get('file_url'))
                    elif 'Err' in parsed:
                        receipt['error_summary'] = (parsed.get('Err') or {}).get('message')
                    if 'Data' in parsed and isinstance(parsed['Data'], dict):
                        receipt['data_keys'] = list(parsed['Data'])[:20]
                    elif isinstance(parsed.get('data'), list):
                        receipt['data_count'] = len(parsed['data'])
            return name, receipt
    except requests.RequestException as error:
        return name, dict(url=url, params=params, error=type(error).__name__)


with ThreadPoolExecutor(max_workers=12) as pool:
    receipts = dict(pool.map(capture, PLANS.items()))
payload = (json.dumps(receipts, indent=2) + '\n').encode()
(ROOT / 'coinex831-capture-receipts.json').write_bytes(payload)
print(sha256(payload).hexdigest())
for name, receipt in receipts.items():
    print(name, receipt.get('status'), receipt.get('code'), receipt.get('message'), 'file_url' if receipt.get('file_url') else '', receipt.get('data_keys'), receipt.get('data_count'), receipt.get('error_summary'), receipt.get('error'))
