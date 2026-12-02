from datetime import datetime, timezone
from pathlib import Path
from html import unescape
import hashlib
import json
import re

directory = Path(__file__).resolve().parent
sources = json.loads((directory / '4629-io-sources.json').read_text(encoding='utf-8'))
contents = {}
for name, source in sources.items():
    assert source['status'] == 200, name
    raw = (directory / f'{name}.html').read_bytes()
    assert len(raw) == source['bytes'], name
    assert hashlib.sha256(raw).hexdigest() == source['sha256'], name
    contents[name] = unescape(raw.decode('utf-8'))

binance = contents['binance-2021-archive']
order = binance.split("id='new-order-trade'", 1)[1].split('</table>', 1)[0]
assert 'POST /fapi/v1/order' in re.sub('<[^>]+>', '', order), 'archived order path'
assert re.search(r'<td>timestamp</td>\s*<td>LONG</td>\s*<td>YES</td>', order), 'mandatory LONG timestamp'
assert 'Duplicate values for a parameter detected.' in binance.split("id='1101-too_many_parameters'", 1)[1].split('</ul>', 1)[0]
assert '/fapi/v1/order' in contents['fmz-2020']
assert 'Date.now()' in contents['fmz-2020']
assert '用传params方式是正常的' in contents['fmz-2020']
assert '/fapi/v1/order' in contents['fmz-2023-tutorial']
assert 'timestamp="+Date.now()' in contents['fmz-2023-tutorial']
assert 'Order would immediately trigger.' in contents['fmz-2023-thread']
assert '调用时不用传入时间戳之类的参与签名的参数' in contents['fmz-2023-thread']

report = {
    'strategy_id': 4629,
    'status': 'Legacy FMZ adapter handling of the authored decimal-text timestamp remains unresolved.',
    'authored_timestamp': '1635724965000.0',
    'timestamp_if_normalized_utc': datetime.fromtimestamp(1635724965, timezone.utc).isoformat(),
    'venue_requirement': 'The official Binance Futures docs captured on 2021-11-03 require a LONG timestamp for POST /fapi/v1/order and document duplicate parameter values under -1101.',
    'fmz_2020_thread': 'On the May 11, 2020 thread, a contributor shows the exact order route with a supplied integer from Date.now(). The user reports success with the regular parameter-string approach. The request lines sent to Binance are unavailable.',
    'fmz_2023_tutorial': 'A March 10, 2023 tutorial last revised November 11, 2024 shows an explicit integer Date.now() on the same endpoint in an asynchronous exchange.IO call.',
    'fmz_2023_thread': 'The October 2023 user reports the Binance -2021 order-trigger rejection while supplying an integer Date.now(). FMZ staff says timestamp need not be passed. The request lines sent to Binance are unavailable.',
    'limit': 'These observations do not establish whether the November 1, 2021 FMZ adapter forwarded, overwrote, duplicated, or normalized an incoming decimal-text timestamp. The replay requirement remains conditional.',
    'sources': sources,
}
(directory / 'round110-4629-io-provenance.json').write_text(json.dumps(report, indent=2)+'\n',encoding='utf-8')
print('Verified four captured source hashes, the archived order schema, the duplicate-parameter error and the dated FMZ examples.')
