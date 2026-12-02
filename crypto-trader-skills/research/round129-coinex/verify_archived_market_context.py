from datetime import datetime, timezone
from hashlib import sha256
from json import JSONDecoder, dumps, loads
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
COINEX_MARKETS = {'ETH/BCH', 'CET/BCH', 'DASH/BCH', 'EOS/BCH', 'LTC/BCH', 'XRP/BCH', 'BTC/BCH'}


def date(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def utc_capture(receipt):
    stamp = re.search(r'/web/(\d{14})id_/', receipt['url']).group(1)
    return datetime.strptime(stamp, '%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)


def receipts_from(*filenames):
    receipts = {}
    for filename in filenames:
        payload = loads((ROOT / filename).read_bytes())
        for name, receipt in payload.items():
            if 'file' not in receipt:
                continue
            raw = (ROOT / receipt['file']).read_bytes()
            assert len(raw) == receipt['bytes'] and sha256(raw).hexdigest() == receipt['sha256'], name
            receipts[name] = receipt
    return receipts


def archive_page(receipt):
    assert receipt['status'] == 200
    capture_time = utc_capture(receipt)
    assert capture_time.strftime('%a, %d %b %Y %H:%M:%S GMT') == receipt['memento_datetime']
    return BeautifulSoup((ROOT / receipt['file']).read_bytes(), 'html.parser', from_encoding='utf-8')


def gecko_quotes(receipt, venue_host, expected):
    rows = {}
    page = archive_page(receipt)
    for table in page.select('table'):
        header = [th.get_text(' ', strip=True) for th in table.select('thead tr th')]
        if not {'Pair', 'Price', 'Spread', '+2% Depth', '-2% Depth', '24h Volume'} <= set(header):
            continue
        for tr in table.select('tbody tr'):
            cells = tr.select('td')
            if len(cells) != len(header):
                continue
            columns = dict(zip(header, cells))
            pair = columns['Pair'].get_text(' ', strip=True)
            if pair not in expected:
                continue
            url = columns['Pair'].select_one('a[href]')['href']
            assert urlsplit(url).hostname == venue_host, pair
            price = columns['Price'].select_one('.unconverted-data').get_text(' ', strip=True).split()
            volume = columns['24h Volume'].select_one('.unconverted-data').get_text(' ', strip=True).split()
            base, quote = pair.split('/')
            assert price[1] == quote and volume[1] == base
            rows[pair] = {
                'trade_url': url,
                'price': price[0],
                'price_currency': quote,
                'spread_pct': columns['Spread']['data-sort'],
                'plus_2_pct_depth_usd': columns['+2% Depth']['data-sort'],
                'minus_2_pct_depth_usd': columns['-2% Depth']['data-sort'],
                'volume_24h': volume[0],
                'volume_currency': base,
                'provider_recency': columns.get('Last Traded', columns.get('Last Updated')).get_text(' ', strip=True),
            }
    return rows


def cmc_april_quotes(receipt):
    page = archive_page(receipt)
    state = page.select_one('script#__NEXT_DATA__').get_text()
    assert not state.endswith('}'), 'The archived page prefix is expected to end during the embedded state.'
    rendered = {}
    for tr in page.select('tr'):
        cells = tr.select('td')
        values = [td.get_text(' ', strip=True) for td in cells]
        if len(values) < 10 or values[2] not in COINEX_MARKETS | {'BCH/USDT', 'BCH/BTC'}:
            continue
        url = cells[2].select_one('a[href]')['href']
        assert urlsplit(url).hostname == 'www.coinex.com'
        assert parse_qs(urlsplit(url).query)['currency'] == [values[2].split('/')[1].lower()]
        assert parse_qs(urlsplit(url).query)['dest'] == [values[2].split('/')[0].lower()]
        rendered[values[2]] = dict(usd_price=values[3], usd_volume_24h=values[4], liquidity_score=values[6], trade_url=url)
    reported = {}
    decoder = JSONDecoder(parse_float=str)
    for match in re.finditer(r'"market_pair":"([^" ]+)"', state):
        pair = match[1]
        if pair not in rendered:
            continue
        start = state.rfind('{"outlier_detected":', 0, match.start())
        record, _ = decoder.raw_decode(state[start:])
        assert record['market_pair'] == pair and record['market_url'] == rendered[pair]['trade_url']
        base, quote = pair.split('/')
        assert record['market_pair_base']['exchange_symbol'] == base
        assert record['market_pair_quote']['exchange_symbol'] == quote
        quote_fields = record['quote']['exchange_reported']
        lag = (utc_capture(receipt) - date(quote_fields['last_updated'])).total_seconds()
        assert 0 <= lag <= 180
        reported[pair] = {'market_id': record['market_id'], 'base': base, 'quote': quote,
                          **quote_fields, 'seconds_before_archive_capture': lag}
    return rendered, reported


def cmc_okex_bch(receipt):
    page = archive_page(receipt)
    cells = page.select('td[data-sort="BCH/USDT"]')
    assert len(cells) == 1
    cell = cells[0]
    url = cell.select_one('a[href]')['href']
    assert urlsplit(url).hostname == 'www.okex.com'
    assert parse_qs(urlsplit(url).query) == {'product': ['bch_usdt']}
    price = cell.parent.select_one('.price[data-native]')
    volume = cell.parent.select_one('.volume[data-native]')
    return {'trade_url': url, 'price': price['data-native'], 'price_currency': 'USDT',
            'usd_price': price['data-usd'], 'volume_24h': volume['data-native'], 'volume_currency': 'BCH'}


def main():
    initial = receipts_from('initial-receipts.json', 'followup-receipts.json')
    replays = receipts_from('replay-receipts.json', 'followup-replay-receipts.json')
    august = replays['coinex-gecko-20190818']
    february = replays['coinex-gecko-20210415']
    april = replays['coinex-20210415']
    okex_august = replays['okex-gecko-20191001']
    okex_october = replays['okex-cmc-20191001']
    rows_august = gecko_quotes(august, 'www.coinex.com', COINEX_MARKETS)
    rows_february = gecko_quotes(february, 'www.coinex.com', COINEX_MARKETS)
    rendered, april_quotes = cmc_april_quotes(april)
    okex_august_quotes = gecko_quotes(okex_august, 'www.okex.com', {'BCH/USDT'})
    okex_october_quote = cmc_okex_bch(okex_october)
    original_coinex_reference = date('2019-08-18T12:06:32Z')
    coinex_snapshot = date('2021-04-15T03:59:56.640000Z')
    okex_historical_window = date('2019-10-01T00:17:15Z')
    april_gap = (date(april_quotes['ETH/BCH']['last_updated']) - coinex_snapshot).total_seconds()
    assert rows_august['ETH/BCH']['price'] == '0.6620995'
    assert rows_february['ETH/BCH']['price'] == '2.82695052'
    assert april_quotes['ETH/BCH']['price'] == '2.39859391'
    assert (COINEX_MARKETS & rendered.keys()) == COINEX_MARKETS - {'BTC/BCH'}
    assert (COINEX_MARKETS & april_quotes.keys()) == COINEX_MARKETS - {'BTC/BCH', 'CET/BCH'}
    assert okex_august_quotes['BCH/USDT']['price'] == '331.92'
    assert okex_october_quote['price'] == '212.92'
    assert utc_capture(okex_august) < okex_historical_window < utc_capture(okex_october)
    assert april_gap > 120
    historical = [initial[f'tether-conversion-{i}'] for i in range(1, 4)]
    current = initial['cmc-current-conversion-control']
    assert initial['tether-legacy-20210415']['response']['archived_snapshots'] == {}
    assert all(q['status'] == 429 and q['response']['status']['error_code'] == 1022 for q in historical)
    assert current['status'] == 200 and current['response']['data']['id'] == 825
    used_receipts = {name: replays[name] for name in ('coinex-gecko-20190818', 'coinex-gecko-20210415',
                    'coinex-20210415', 'okex-gecko-20191001', 'okex-cmc-20191001')}
    used_receipts.update({name: initial[name] for name in ('tether-legacy-20210415', 'tether-conversion-1',
                         'tether-conversion-2', 'tether-conversion-3', 'cmc-current-conversion-control')})
    report = {
        'strategy_ids': [831, 642],
        'coverage': [
            [831, 'Pending · archived third-party CoinEx spot prices and depth summaries recovered',
             'CoinGecko preserved venue-linked ETH/BCH prices and depth summaries for August 2019 and February 2021. An April 18 CoinMarketCap snapshot adds exchange-reported quotes for five source lanes, including ETH/BCH at 2.39859391 BCH. These snapshots do not cover the April 15 order lifecycle. Original settings, candle warmup, ordered books and prints, and attributable closes remain undetermined.'],
            [642, 'Pending · archived OKEx BCH spot context and historical conversion access checked',
             'Archived OKEx BCH/USDT spot pages bracket the October 1, 2019 alternate-route screen. The published BCH/USDC example is a separate market. The CoinMarketCap historical conversion requests for the screen times returned an anonymous access error while the undated request succeeded. The original single-token quote sequence and both legs of the execution and unwind remain unverified.'],
        ],
        'results': [],
        'coinex_2019_gecko': {'capture_utc': utc_capture(august).isoformat(), 'quotes': rows_august,
                             'seconds_before_archived_fmz_source': (original_coinex_reference - utc_capture(august)).total_seconds()},
        'coinex_2021_gecko': {'capture_utc': utc_capture(february).isoformat(), 'quotes': rows_february},
        'coinex_2021_cmc': {'capture_utc': utc_capture(april).isoformat(), 'rendered_rows': rendered,
                          'exchange_reported_rows': april_quotes, 'archive_suffix_truncated': True,
                          'eth_bch_quote_seconds_after_r110_native_snap': april_gap},
        'okex_2019_bch_spot': {'screen_window_start_utc': okex_historical_window.isoformat(),
                              'pre_screen': {'capture_utc': utc_capture(okex_august).isoformat(), **okex_august_quotes['BCH/USDT']},
                              'post_screen': {'capture_utc': utc_capture(okex_october).isoformat(), **okex_october_quote}},
        'scope_limit': 'CoinGecko spread and cumulative depth values carry only the provider recency marker. CoinMarketCap April exchange-reported rows have quoted update times. There are no order-level observations, candle warmup or fills. BCH/BTC is the reverse of BTC/BCH. BCH/USDT is a configured alternate from the source and the instrument used in the prior October 1 native screen. The published BCH/USDC example is a separate market with a later launch. OKEx October 19 spot and August 9 spot are pricing context and cannot be joined to the October 1 native weekly tape. The alternate modern aggregate conversion route cannot establish the original HTTP reply and receipt time.',
        'capture_receipts': used_receipts,
        'reproduction': 'Run python -B verify_archived_market_context.py alongside the four receipt JSONs and named raw bodies. Beautiful Soup is required. The captured URLs identify public inputs. Archived responses are hash-pinned. The current conversion response is dated and its saved bytes are required for an exact offline verification.',
    }
    encoded = (dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    (ROOT / 'round129-831-642-archived-market-context.json').write_bytes(encoded)
    print('Round 129 archived rows verified:', len(rows_august), len(rows_february), len(april_quotes), 'plus two OKEx spot rows')
    print('Report SHA-256:', sha256(encoded).hexdigest())


if __name__ == '__main__':
    main()
