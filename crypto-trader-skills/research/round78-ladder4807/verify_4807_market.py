import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
from pathlib import Path
import json, sys
from datetime import datetime, timezone
from decimal import Decimal as D
from collections import Counter

import requests

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
root.mkdir(parents=True, exist_ok=True)
urls = {
    'book': ('20170914172325','depth','9208c5802203e0cc5cb4ab648a8a22c5a4302cb72b5e9b4d3140bbe62365420e','MWMRXLILFKAOPDCPDRNWHRFBCFV6D6IE'),
    'detail': ('20170914172324','detail','c6094313ab01a3f959d1bce60abb1fab14126ba00650b188735b91a06b5ad0b1','HLYIV7L4CQZ2G6P5DDVNYCUAOPJFJPVI'),
    'top': ('20170914172327','ticker','83cd547da2317de7f6f1ae9f13506e4a333c46156d9a3a70abf467f252fdcca0','WRI4ZA7ZW2IMIAHYWNHM5L4L2MJWCXDJ'),
}
source_pin = 'https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E6%AF%94%E7%89%B9%E5%B8%81%E7%8E%B0%E8%B4%A7%E9%98%B6%E6%A2%AF%E5%B7%AE%E4%BB%B7%E5%AF%B9%E5%86%B2.md'

def replay(key):
    captured, endpoint, expected_sha, cdx_digest = urls[key]
    url = f'https://web.archive.org/web/{captured}id_/https://api.huobi.com/staticmarket/{endpoint}_btc_json.js'
    path = root/f'hb-{key}-20170914.body'
    fetch = '--fetch' in sys.argv[2:]
    if fetch:
        response = requests.get(url, timeout=(15,25))
        response.raise_for_status()
        assert response.url == url
        assert '14 Sep 2017' in response.headers['memento-datetime']
        path.write_bytes(response.content)
    payload = path.read_bytes()
    assert sha256(payload).hexdigest() == expected_sha
    digest = base64.b32encode(sha1(payload).digest()).decode()
    manifest = {'replay_url':url,'capture_utc': captured, 'sha256':expected_sha,'archive_cdx_sha1_base32':cdx_digest,'decoded_payload_sha1_base32':digest,'decoded_matches_archive_cdx_digest':digest==cdx_digest}
    return key, (json.loads(payload,parse_float=D), manifest)

with ThreadPoolExecutor(max_workers=3) as threads:
    data = dict(threads.map(replay, urls))

if '--fetch' in sys.argv[2:]:
    response = requests.get(source_pin, timeout=(15,25))
    response.raise_for_status()
    (root/'4807.md').write_bytes(response.content)
assert sha256((root/'4807.md').read_bytes()).hexdigest() == 'ad0bc27bd7f17da91b102207736ded174081ddccd08b749997f70094242df436'

def utc(ms):
    return datetime.fromtimestamp(ms / 1000,tz=timezone.utc).isoformat(timespec='milliseconds')

a, b, c = (data[key][0] for key in ('book','detail','top'))
assert a['symbol'] == b['symbol'] == c['ticker']['symbol'] == 'btccny'
assert a['id'] == a['ts'] == 1505409803500
assert len(a['bids']) == len(a['asks']) == 150
assert all(pair[0] > 0 and pair[1] > 0 for side in ('bids','asks') for pair in a[side])
assert all(x[0] > y[0] for x,y in zip(a['bids'],a['bids'][1:]))
assert all(x[0] < y[0] for x,y in zip(a['asks'],a['asks'][1:]))
bid,ask = a['bids'][0],a['asks'][0]
assert bid == [D('20770'),D('0.135')] and ask == [D('20770.9'),D('0.1')]
assert bid == [b['buys'][0]['price'],b['buys'][0]['amount']]
assert ask == [b['sells'][0]['price'],b['sells'][0]['amount']]
assert c['ticker']['buy'] == bid[0] and c['ticker']['sell'] == ask[0]
trades = b['trades']
assert len({r['id'] for r in trades}) == len(trades) == 60
assert all(r['id'] == r['tradeId'] and r['amount']>0 and r['direction'] in ('buy','sell') for r in trades)
start,end = min(t['ts'] for t in trades),max(t['ts'] for t in trades)
assert end == int(c['time'])*1000 and a['ts'] - end == 4500
assert all(t['ts']<a['ts'] for t in trades)
counts = Counter(r['direction'] for r in trades)
assert counts == {'buy':27,'sell':33}
assert sum(r['amount'] for r in trades)==D('2.6635')
assert data['detail'][1]['decoded_matches_archive_cdx_digest'] and data['top'][1]['decoded_matches_archive_cdx_digest']
assert all(x[1]['archive_cdx_sha1_base32'] for x in data.values())
result = {'market':'Huobi BTC-CNY spot','captures':{key:value[1] for key,value in data.items()},'book_exchange_utc':utc(a['ts']),'levels_each_side':150,'best_bid_cny_btc':list(map(str,bid)),'best_ask_cny_btc':list(map(str,ask)),'source_Huobi_only_size_limits_btc':{'sell_at_best_bid':str(bid[1].quantize(D('0.01'),rounding='ROUND_DOWN')),'buy_at_best_ask':str(ask[1].quantize(D('0.01'),rounding='ROUND_DOWN'))},'trades':{'record_count':len(trades),'side_counts':dict(sorted(counts.items())),'total_quantity_btc':str(sum(r['amount'] for r in trades)), 'oldest_trade_utc':utc(start),'latest_trade_utc':utc(end),'latest_trade_ms_before_book':a['ts']-end}, 'ticker_exchange_utc':utc(int(c['time'])*1000)}
output = root/'verified_4807_huobi.json'
output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(output.name,sha256(output.read_bytes()).hexdigest())
