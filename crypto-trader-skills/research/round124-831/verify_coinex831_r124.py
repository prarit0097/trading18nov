from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
from urllib.parse import urlsplit
from xml.etree import ElementTree


root = Path(__file__).resolve().parent
capture_file = root / 'coinex831-capture-receipts.json'
object_file = root / 'coinex831-direct-file-receipts.json'
captures = json.loads(capture_file.read_bytes())
objects = json.loads(object_file.read_bytes())
for receipts, key in ((captures, 'file'), (objects, 'sample')):
    for row in receipts.values():
        if key in row:
            body = (root / row[key]).read_bytes()
            assert row['bytes'] == len(body)
            assert row['sha256'] == sha256(body).hexdigest()

controls = {}
for label, expected_name in (
    ('minutes_2023_04-ETHBTC', 'ETHBTC-Kline-MINUTE-Spot-2023-04.csv'),
    ('minutes_2021_04-ETHBTC', 'ETHBTC-Kline-MINUTE-Spot-2021-04.csv'),
    ('trades_2023_05-ETHBTC', 'ETHBTC-Trades-Spot-2023-05.csv'),
):
    receipt = objects[label]
    archive_prefix = (root / receipt['sample']).read_bytes()
    assert receipt['status'] == 206 and archive_prefix.startswith(b'PK\x03\x04')
    member_len = unpack_from('<H', archive_prefix, 26)[0]
    member_name = archive_prefix[30:30 + member_len].decode('ascii')
    assert member_name == expected_name
    controls[label] = {**receipt, 'zip_local_member': member_name}

for api_label, object_label in (
    ('native-ethbtc-apr23-kline', 'minutes_2023_04-ETHBTC'),
    ('native-ethbtc-may23-trade_history', 'trades_2023_05-ETHBTC'),
):
    receipt = captures[api_label]
    assert receipt['status'] == 200 and receipt['code'] == 0
    assert receipt['file_url'] == objects[object_label]['url']
    assert urlsplit(receipt['file_url']).hostname == 'file.coinexstatic.com'

target_checks = {}
for pair in ('ETHBCH', 'LTCBCH', 'CETBCH', 'XRPBCH'):
    windows = [
        ('apr23-kline', 'minutes_2023_04'),
        ('may23-trade_history', 'trades_2023_05'),
    ]
    if pair == 'ETHBCH':
        windows.append(('apr21-kline', 'minutes_2021_04'))
    rows = []
    for api_window, object_window in windows:
        api = captures[f'native-{pair.lower()}-{api_window}']
        cdn = objects[f'{object_window}-{pair}']
        assert api['status'] == 200 and api['code'] == 233 and api['file_url'] is None
        assert cdn['status'] == 403 and not cdn['zip_header']
        code = ElementTree.fromstring((root / cdn['sample']).read_bytes()).findtext('Code')
        assert code == 'AccessDenied'
        rows.append({
            'endpoint_url': api['url'], 'endpoint_code': api['code'],
            'inferred_object_url': cdn['url'], 'object_http': cdn['status'], 'object_code': code,
            'endpoint_sha256': api['sha256'], 'object_response_sha256': cdn['sha256'],
        })
    target_checks[pair] = rows

for label in ('cc-coinex-meta-seven', 'cc-coinbase-meta-control'):
    assert captures[label]['status'] == 401
    assert captures[label]['error_summary'].startswith('API key required')

report = {
    'strategy_id': 831,
    'coverage': [[831, 'Pending · working CoinEx archive controls confirm delisted BCH files remain inaccessible',
                  'CoinEx returned native ETH/BTC April 2023 minute bars and May prints via a working public download API and issuer ZIPs. The same API gives market-not-found on ETH/BCH, LTC/BCH, CET/BCH and XRP/BCH and the inferred CDN objects deny access. April 2021 ETH/BCH warmup also remains unavailable. Exact provider depth, settings and attributable closes remain unverified.']],
    'results': [],
    'native_export_page': captures['coinex-download-page']['url'],
    'native_download_checks': target_checks,
    'native_ethbtc_controls': controls,
    'coinex_archive_scope': 'April 2023 per-minute and May 2023 public prints were tested in the published product windows. April 2021 was an additional ETH/BCH warmup check. A working ETH/BTC control proves public service availability at the matching endpoints. Object URLs for BCH targets are inferred by substituting the independently recorded market IDs into the observed filename pattern. AccessDenied cannot distinguish an inaccessible object from a missing object. ETH/BTC is a separate instrument and supplies no BCH replay evidence.',
    'third_party_catalogue_boundary': 'CoinDesk spot instrument metadata for the seven source symbols and Coinbase BTC/USD control both require an API key. Their 401 responses establish neither the presence nor absence of an individual market or order book. The earlier Kaiko exact spot trade-range catalogue still does not verify order-book history.',
    'third_party_catalogue_receipts': {label: captures[label] for label in ('cc-coinex-meta-seven', 'cc-coinbase-meta-control')},
    'missing_for_replay': 'Original FMZ period, venue list/order and initialized balances. For an exact BCH pair, use dated native candles, causal quotes and aligned prints throughout the original 120-second status/cancel windows and later exit or fallback, with sourced executed size and fee treatment.',
    'reproduction': 'Use Python 3 and Requests. Run capture_coinex831_r124.py then check_coinex_direct_files.py to recollect. The offline verifier checks saved lengths, SHA-256 values, API codes, ZIP local CSV names and CDN error codes.',
    'receipt_sha256': {path.name: sha256(path.read_bytes()).hexdigest() for path in (capture_file, object_file)},
}
payload = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode()
output = root / 'round124-831-coinex-native-archive-controls.json'
output.write_bytes(payload)
print(output.name, sha256(payload).hexdigest())
