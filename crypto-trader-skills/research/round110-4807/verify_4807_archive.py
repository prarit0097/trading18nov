import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parent
huobi_at = datetime.fromisoformat('2017-09-14T17:23:23.500+00:00')
sources = {
    'first_notice': ('native-route-results', 'departure', '17a7d4b1897c8125bf0a1722fe7dff28b757b562a318e3741de2f30018ba11fb'),
    'final_notice': ('final-route-results', 'final-departure', 'cb0f5ec0772be15ffa8159e265f183059d74fe45b2199a9f0a4e9ecb92843126'),
    'okcoin_home': ('probe-results', 'okcoin-native-wayback-home', '8dfd20821cd44d4a567ad24ee57849c7e3ae0a91cf20b8fa8bd6a79e1ef067b4'),
    'okcoin_october_market': ('final-route-results', 'oct2-market', 'd0631899fe8c3948bcc8489243fe718f45efaeaea0e9debf64b029b5af12726e'),
    'october_huobi_ticker_index': ('final-route-results', 'oct2-huobi-ticker-availability', 'd5bcdf8ac2286faf1bc1a228cb2983cf1db2bf6e38ba6939c56ae4823420d9bb'),
    'common_crawl_depth_index': ('probe-results', 'CC-MAIN-2017-39-depth', 'fe8536d06b6832fc864e72ea158085b5064375195f95e8edf2bb5c320b24a821'),
}
parser = argparse.ArgumentParser()
parser.add_argument('--fetch', action='store_true')
args = parser.parse_args()
contents, records = {}, {}
for key, (manifest, artifact, digest) in sources.items():
    source = json.loads((root / (manifest + '.json')).read_text(encoding='utf-8'))[artifact]
    path = root / (artifact + '.bin')
    if args.fetch:
        request = Request(source['final_url'], headers={'User-Agent': 'HistoricalResearch/1.0 contact: public archive verification'})
        from urllib.error import HTTPError
        try:
            response = urlopen(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            assert response.code == source['status'], key
            path.write_bytes(response.read())
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest, key
    contents[key] = data.decode('utf-8')
    records[key] = {field: source[field] for field in ('final_url', 'status', 'bytes', 'sha256')}

assert '2017-09-15 21:36' in contents['first_notice']
assert '2017年9月15日21:30起' in contents['first_notice']
assert '将于10月31日前，依次逐步停止所有数字资产兑人民币的交易业务' in contents['first_notice']
assert '2017-10-30 16:51' in contents['final_notice']
assert '从10月31日24时起' in contents['final_notice'] and '将停止人民币和比特币交易' in contents['final_notice']
assert 'id="btcLastPrice">--</em>' in contents['okcoin_home']
assert '/js3.0/ws/websocket.js' in contents['okcoin_home']
assert all(re.search(r'id="depth_' + side + r'_context">\s*</ul>', contents['okcoin_october_market']) for side in ('buy', 'sell'))
assert json.loads(contents['october_huobi_ticker_index'])['archived_snapshots']['closest']['timestamp'] == '20170928165122'
assert json.loads(contents['common_crawl_depth_index'])['message'].startswith('No Captures found')
at_home = datetime.strptime('20170914040455', '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
report = {
    'strategy_id': 4807,
    'status': 'Pending - matched Huobi and OKCoin CNY depth/legs',
    'reason': 'The September 14 OKCoin homepage had blank BTC prices. The nearest archived BTC trading page had empty bid and ask containers, and the October 30 native exit notice provides the venue end date. No synchronized executable OKCoin book, original starting inventory or paired fills was recovered.',
    'sources': records,
    'huobi_existing_book_utc': huobi_at.isoformat(),
    'okcoin_home_capture_precedes_huobi_exchange_book_seconds': (huobi_at - at_home).total_seconds(),
    'october_2_huobi_ticker_archive_nearest_utc': '2017-09-28T16:51:22Z',
    'okcoin_native_announced_btc_cny_stop': '2017-10-31T16:00:00Z',
    'first_notice_time_zone': 'Asia/Shanghai inferred from original Chinese venue and compared against archive timestamp',
    'academic_publication_links': {
        'restricted_okcoin_order_book_ends_2017_07_28': 'https://doi.org/10.1371/journal.pone.0218341',
        'kaiko_minute_books_documented': 'https://eprints.lse.ac.uk/118909/1/DP782.pdf',
        'related_replication_folder_lists_readme_only': 'https://doi.org/10.3886/E116459V1',
    },
    'scope': 'Common Crawl explicit no captures applies to the 2017-39 index and www.okcoin.cn/api/v1/depth.do prefix only. Timeouts and upstream errors are inconclusive.',
    'results': [],
}
(root / 'round110-4807-evidence.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('Verified six hashes, both native closure notices, empty September ticker, empty October depth, and archive index limits.')
