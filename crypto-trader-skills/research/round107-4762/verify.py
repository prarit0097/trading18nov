from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json
import re

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent.parent / 'round65' / 'weekly4762'
WAYBACK = 'https://web.archive.org/web/'
HKT = timezone(timedelta(hours=8))
UTC = timezone.utc


def stamp(date):
    return datetime.strptime(date, '%Y%m%d%H%M%S').replace(tzinfo=UTC)


def iso(value):
    return value.isoformat().replace('+00:00', 'Z')


def witness(path, url):
    return {
        'url': url,
        'sha256': sha256(path.read_bytes()).hexdigest(),
        'bytes': path.stat().st_size,
        'source_file': path.name,
    }


def read_tables(path, timestamp):
    soup = BeautifulSoup(path.read_bytes(), 'html.parser')
    capture = stamp(timestamp)
    local_day = capture.astimezone(HKT).date()
    books = {}
    for tag in ('buy_consign', 'sell_consign', 'recode_data'):
        books[tag] = [
            [cell.get_text(strip=True) for cell in row.select('td')]
            for row in soup.select(f'#{tag} tr')[1:]
        ]
    bids, asks = books['buy_consign'], books['sell_consign']
    assert len(bids) == len(asks) == len(books['recode_data']) == 100
    bid_price, bid_qty = D(bids[0][2]), D(bids[0][1])
    ask_price, ask_qty = D(asks[0][0]), D(asks[0][1])
    assert bid_price > 0 and ask_price > bid_price
    assert [D(row[2]) for row in bids] == sorted((D(row[2]) for row in bids), reverse=True)
    assert [D(row[0]) for row in asks] == sorted(D(row[0]) for row in asks)
    trades = []
    for clock, price, qty in books['recode_data']:
        local_time = datetime.strptime(clock, '%H:%M:%S').time()
        trade_time = datetime.combine(local_day, local_time, HKT)
        if trade_time > capture:
            trade_time -= timedelta(days=1)
        trades.append((int(trade_time.timestamp()), D(price), D(qty)))
    assert [row[0] for row in trades] == sorted((row[0] for row in trades), reverse=True)
    return capture, bid_price, bid_qty, ask_price, ask_qty, asks, trades


source = witness(
    PRIOR / '4762.md',
    'https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/'
    '%E6%9C%9F%E8%B4%A7%E5%8F%8D%E6%89%8B%E5%8A%A0%E5%80%8D%E7%AE%97%E6%B3%95.md',
)
assert source['sha256'] == 'fc2225faba6f0edda82124c2553d88f1fb0521e9c49f5232c5524b35f19938b3'
eng_url = 'https://796.com/weeklyFutures/market?lang=en'
cn_url = 'https://796.com/weeklyFutures/market?lang=zh-cn'
eng_time, cn_time = '20140829174906', '20140829165819'
eng_path = HERE / 'lang-en-if_.raw'
cn_path = HERE / 'lang-cn.raw'
eng = read_tables(eng_path, eng_time)
assert eng == read_tables(HERE / 'lang-en-.raw', eng_time)
cn = read_tables(cn_path, cn_time)
assert cn == read_tables(HERE / 'lang-cn-if_.raw', cn_time)
archive_trades = witness(
    PRIOR / 'trades-20140829.txt',
    WAYBACK + '20140829220122id_/http://api.796.com/v3/futures/trades.html?type=weekly',
)
assert archive_trades['sha256'] == '451553110ef8a943cc425de94d3157a7e8c2cd0d39fb870e766c7f1493b99225'
tape = list(reversed(json.loads((PRIOR / archive_trades['source_file']).read_bytes())))
assert [int(row['tid']) for row in tape] == list(range(464418, 464518))
assert [row['date'] for row in tape] == sorted(row['date'] for row in tape)

eng_before = [row for row in tape if row['date'] <= eng[0].timestamp()]
eng_after = [row for row in tape if row['date'] > eng[0].timestamp()]
signed_triplets = [(row['date'], D(row['price']), D(row['amount'])) for row in reversed(eng_before)]
assert signed_triplets == eng[6][:len(signed_triplets)]
assert (len(signed_triplets), int(eng_before[-1]['tid']), int(eng_after[0]['tid'])) == (48, 464465, 464466)

entry_limit = eng[3] + D('.10')
assert entry_limit == D('508.60')
assert eng[4] == D('20.16') and eng[4] >= 1
baseline_entry = eng[3]
stop = (baseline_entry * D('.999')).quantize(D('.0001'))
target = (baseline_entry * D('1.002')).quantize(D('.0001'))
crossings = [r for r in eng_after if D(r['price']) < stop or D(r['price']) >= target]
target_witness = crossings[0]
assert target_witness == {
    'date': 1409336885, 'price': '509.55', 'amount': '10', 'tid': '464478', 'type': 'buy',
}
pre = eng_after[:eng_after.index(target_witness)]
pre_min = min(D(r['price']) for r in pre)
pre_max = max(D(r['price']) for r in pre)
assert (len(pre), pre_min, pre_max) == (12, D('508.12'), D('509.50'))

cn_limit = cn[3] + D('.10')
cn_quantity = sum(D(qty) for price, qty, _ in cn[5] if D(price) <= cn_limit)
assert cn_quantity == D('.11')
latest_public_share_path = HERE / '1kTA8Jwr-yun.baidu.com-now.raw'
share = next(json.loads(s) for s in latest_public_share_path.read_text(encoding='utf8').splitlines()
             if s.lstrip().startswith('{"uk"'))
assert share['public'] == 1 and share['loginstate'] == 0
assert [f['server_filename'] for f in share['file_list']] == ['tradeHistoryCVS']
assert share['file_list'][0]['isdir'] == 1
share_reply_path = HERE / 'directory-pan.baidu.com-0.raw'
assert json.loads(share_reply_path.read_bytes())['errno'] == 9019
assert json.loads(share_reply_path.read_bytes())['errmsg'] == 'need verify'
share_reply_url = next(x['url'] for x in json.loads((HERE/'directory-fetch.json').read_bytes())
                       if x['name'] == 'directory-pan.baidu.com-0')

before_target = [{**row, 'utc': iso(datetime.fromtimestamp(row['date'], UTC))}
                 for row in [*pre, target_witness]]
report = {
    'id': 4762,
    'status': 'Pending · synchronized 796 book and signed trades, native order lifecycle unverified',
    'strategy': source,
    'rules': witness(PRIOR / 'rules-20140829.txt',
                     WAYBACK + '20140829213820id_/https://796.com/help/futures.html'),
    'settlement': witness(PRIOR / 'settle-20160406.txt',
                          WAYBACK + '20160406014318id_/https://796.com/weeklyFutures/settle'),
    'expiry_utc': '2014-08-30T02:00:00Z',
    'book_and_trade_witnesses': {
        'entry_book': witness(eng_path, WAYBACK + eng_time + 'if_/' + eng_url),
        'entry_book_second_replay': witness(HERE / 'lang-en-.raw', WAYBACK + eng_time + '/' + eng_url),
        'earlier_book': witness(cn_path, WAYBACK + cn_time + 'id_/' + cn_url),
        'signed_trade_history': archive_trades,
        'api_documentation': witness(PRIOR/'api-doc-20140705.txt',
                                     WAYBACK + '20140705173231id_/https://796.com/other/apiV3.html'),
    },
    'entry_book': {
        'capture_utc': iso(eng[0]), 'best_bid_usd': str(eng[1]), 'best_bid_btc': str(eng[2]),
        'best_ask_usd': str(eng[3]), 'best_ask_btc': str(eng[4]),
        'html_trade_overlap_rows': len(signed_triplets), 'first_overlap_tid': int(eng_before[0]['tid']),
        'last_overlap_tid': int(eng_before[-1]['tid']),
        'latest_print_utc': iso(datetime.fromtimestamp(eng_before[-1]['date'], UTC)),
        'latest_print_to_book_seconds': int(eng[0].timestamp() - eng_before[-1]['date']),
        'book_to_next_print_seconds': int(eng_after[0]['date'] - eng[0].timestamp()),
    },
    'earlier_book': {
        'capture_utc': iso(cn[0]), 'best_bid_usd': str(cn[1]), 'best_ask_usd': str(cn[3]),
        'buy_limit_usd': str(cn_limit), 'displayed_btc_within_limit': str(cn_quantity),
        'book_to_first_available_signed_print_seconds': int(tape[0]['date'] - cn[0].timestamp()),
    },
    'conditional_order_arithmetic': {
        'configured_open_size_btc': '1', 'buy_limit_usd': str(entry_limit),
        'illustrative_fill_at_best_ask_usd': str(baseline_entry),
        'stop_strictly_below_usd': str(stop), 'take_profit_limit_usd': str(target),
        'consecutive_trade_ids_after_book': len(eng_after),
        'pre_target_prints': len(pre), 'pre_target_min_usd': str(pre_min), 'pre_target_max_usd': str(pre_max),
        'first_threshold_crossing': before_target[-1],
        'first_crossing_seconds_after_book': int(target_witness['date'] - eng[0].timestamp()),
        'supporting_prints': before_target,
        'disposition': 'A material post-book print sequence now exists. The first out-of-band print is a buy above the proposed target and has enough displayed size under either one-sided or two-sided volume treatment. This constrains a hypothetical fill under accepted price priority. Historical order entry, target acceptance and queue/position state are unverified.',
    },
    'official_trade_csv': {
        '2014_directory': witness(HERE/'historical-20140705131636if_.raw',
                                  WAYBACK + '20140705131636if_/https://796.com/other/historical_data.html'),
        '2016_directory': witness(HERE/'historical-20160514230246if_.raw',
                                  WAYBACK + '20160514230246if_/https://796.com/other/historical_data.html'),
        'schema': ['time', 'type', 'cjnum', 'cjprice'],
        'units': 'GMT+8 wall clock with second precision. Buy/sell is aggressor side. The CSV integer is expressed in satoshis and is the sum of buyer and seller quantities. Divide by 2 for single-side quantity.',
        'older_share': witness(HERE/'1dDGfV01-pan.baidu.com-now.raw', 'https://pan.baidu.com/s/1dDGfV01'),
        'older_share_result': 'The share page reports the link does not exist.',
        'newer_share': witness(latest_public_share_path, 'https://yun.baidu.com/s/1kTA8Jwr'),
        'newer_share_result': 'Publisher share page lists one public folder named tradeHistoryCVS.',
        'folder_request': witness(share_reply_path, share_reply_url),
        'folder_result': 'The public directory request returned verification required. CSV bytes were not recovered.',
    },
    'book_updates': {
        'archive_client': witness(HERE/'replay-json-parser-js.raw',
                                  WAYBACK + '20140628073130id_/https://796.com/images/theme/common/js/original/jsonParser.js?201400624001'),
        'callback_url': 'https://796.com/ajax/futuresMarket?type=weeklyfutures&_t=<unix_milliseconds>',
        'web_poll_seconds': 5,
        'archive_checks': [
            witness(HERE/'market-ajax.raw',
                    'https://web.archive.org/cdx/search/cdx?url=796.com%2Fajax%2FfuturesMarket&matchType=prefix&output=json&from=2013&to=2016'),
            witness(HERE/'market-ajax-wild.raw',
                    'https://web.archive.org/cdx/search/cdx?url=796.com%2Fajax%2FfuturesMarket%3Ftype%3Dweeklyfutures%2A&output=json&from=2013&to=2016'),
        ],
        'result': 'The two successful index queries returned empty arrays.',
    },
    'remaining_dependency': 'Retrieve same-contract quotes or book updates through the submit, poll and close window, or recover the native 796/FMZ price acceptance and rounding, price priority and timing semantics needed to establish the causal simulated fill from an observed entry book and strict signed trade-through. Account and order states were not available.',
    'historical_trades': None,
    'results': [],
}
(HERE/'fmz-native-round107-4762-796-overlap.json').write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf8',
)
print('Verified two books and 48 exact overlapping prints, followed by 52 contiguous signed prints.')
print('First target crossing 464478. No historical fill or performance metrics generated.')

