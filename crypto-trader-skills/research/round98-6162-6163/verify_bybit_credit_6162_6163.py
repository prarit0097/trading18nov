from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from hashlib import sha256
import json
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader


D = Decimal
ROOT = Path(__file__).resolve().parent
DOCS = 'https://bybit-exchange.github.io/docs/v5'
EARN = DOCS + '/finance/advanced-earn/dual-asset'
HELP = 'https://www.bybit.com/en/help-center/article'
PRODUCT_ARTICLE = 'https://www.bybitgum.com/en/learn/bybit-earn/what-is-bybit-dual-asset-mining'
PRODUCT_IMAGE = 'https://www.bybitgum.com/common-static/fht-static/cms/c70b3873-b5ad-4017-8c7c-ccc09f246343'
HOSTS = ('api.bybit.com', 'api.bybitglobal.com')
SOURCES = {
    'order.html': EARN + '/order',
    'position.html': EARN + '/position',
    'fund-history.html': DOCS + '/asset/fund-history',
    'export.html': HELP + '/How-to-Self-Export-Account-Data',
    'faq.html': HELP + '/FAQ-Dual-Asset',
    'intro.html': HELP + '/Introduction-to-Dual-Asset',
    'terms.pdf': 'https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf',
    'old-academy.html': PRODUCT_ARTICLE,
    'old-academy-4.image': PRODUCT_IMAGE,
}


def iso(ms):
    return datetime.fromtimestamp(int(ms) / 1000, timezone.utc).isoformat()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def cover(root, day, symbol):
    route = {'spot': 'kline?category=spot', 'index': 'index-price-kline?category=linear'}
    end = int(datetime.fromisoformat(day + 'T07:59:59+00:00').timestamp() * 1000)
    minute = 60_000
    regular_end = end + 1_000
    windows = {}
    for kind, path in route.items():
        payloads = []
        for host in HOSTS:
            filename = f'{day.replace("-", "")}-{kind}-{host}.json'
            SOURCES[filename] = f'https://{host}/v5/market/{path}&symbol={symbol}&interval=1&start={end-31*minute}&end={end+2*minute}'
            payload = json.loads((root / filename).read_bytes())
            assert payload['retCode'] == 0 and payload['result']['symbol'] == symbol
            payloads.append(payload['result']['list'])
        assert payloads[0] == payloads[1]
        rows = {int(row[0]): row for row in payloads[0]}
        for index, window_end in enumerate((regular_end, regular_end - minute)):
            sample = [rows[at] for at in range(window_end - 30*minute, window_end, minute)]
            label = ('07:30–08:00 UTC', '07:29–07:59 UTC')[index]
            windows.setdefault(label, {})[kind] = {
                'minutes_per_host': len(sample),
                'low': min(D(r[3]) for r in sample),
                'high': max(D(r[2]) for r in sample),
            }
    return windows


def bounds(windows):
    series = [data for window in windows.values() for data in window.values()]
    return min(x['low'] for x in series), max(x['high'] for x in series)


def fixture(doc):
    row, = json.loads(doc.select('main pre')[-1].get_text())['result']['list']
    assert 'Host: api-testnet.bybit.com' in doc.select_one('main pre').get_text()
    return row


def text_of(doc):
    return ' '.join(doc.stripped_strings)


def main():
    parser = ArgumentParser()
    parser.add_argument('--evidence-dir', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, default=ROOT / 'nonpine-round100-bybit-dual-asset-credit-6162-6163.json')
    args = parser.parse_args()
    root = args.evidence_dir

    def html(name):
        return BeautifulSoup((root / name).read_bytes(), 'html.parser')

    order, position, wallet = (fixture(html(name + '.html')) for name in ('order', 'position', 'fund-history'))
    assert order['orderId'] == position['orderId']
    assert order['productId'] == position['productId'] == '36320'
    assert order['status'] == 'Success' and position['status'] == 'Active'
    assert order['category'] == position['category'] == 'DualAssets'
    assert order['direction'] == position['direction'] == 'BuyLow'
    assert order['baseCoin'] == position['baseCoin'] == 'ETH'
    assert order['coin'] == position['investCoin'] == 'USDT'
    assert order['amount'] == position['amount'] == '20'
    assert order['targetPrice'] == position['targetPrice'] == '2325'
    assert order['duration'] == position['duration'] == '3d'
    assert order['settlementTime'] == '0' and order['settlementPrice'] == order['toAccountType'] == ''
    assert order['settlementAmount'] == '0' and order['settlementCoin'] == 'ETH'
    assert position['toAccountType'] == 'FUND' and position['expectReturnCoin'] == 'USDT'
    assert iso(position['settlementTime']) == '2026-03-21T07:59:59+00:00'
    assert int(position['yieldEndAt']) - int(position['yieldStartAt']) == 3 * 86400000
    rates = {
        'order_estimate': D(order['estimateApyE8']) / 10**8,
        'order_selected': D(order['selectApyE8']) / 10**8,
        'confirmed_position': D(position['apyE8']) / 10**8,
    }
    assert tuple(rates.values()) == (D('7.718085'), D('8.57565'), D('9.027'))
    estimated = D('20') * (1 + rates['confirmed_position'] * 3 / 365)
    assert estimated.quantize(D('0.0001'), rounding=ROUND_DOWN) == D(position['expectReturnAmount']) == D('21.4838')
    modeled_eth = estimated / D('2325')
    eth_windows = cover(root, '2026-03-21', 'ETHUSDT')
    eth_low, eth_high = bounds(eth_windows)
    assert eth_high < D('2325')
    assert (eth_windows['07:30–08:00 UTC']['spot']['low'], eth_windows['07:30–08:00 UTC']['spot']['high']) == (D('2153.69'), D('2160.03'))

    academy = html('old-academy.html')
    assert '2026-09-16T16:00:00.000Z' in str(academy.select_one('meta[property="article:published_time"]'))
    assert any('c70b3873-b5ad-4017-8c7c-ccc09f246343' in x.get('src', '') for x in academy.select('img'))
    assert digest(root / 'old-academy-4.image') == '1b7bde6b67a60f72777119eda3d66a0f91bbb73091a8828ece66c07c7d7b1527'
    # These image values were read visually. The hash binds them to the source panel.
    btc_checkout = {'duration_hours': 8, 'strike': D('76726'), 'estimated_apr_percent': D('294.10'),
                    'underlying_display': D('76767.51'), 'investment_amount': None, 'minimum_usdt': D('20'),
                    'selected_funding_balance_usdt': D('19.1554'), 'displayed_order_utc': '2026-09-13 11:58',
                    'displayed_settlement_utc': '2026-09-14 07:59', 'displayed_final_proceeds_utc': '2026-09-14 08:29'}
    assert btc_checkout['selected_funding_balance_usdt'] < btc_checkout['minimum_usdt']
    btc_windows = cover(root, '2026-09-14', 'BTCUSDT')
    assert bounds(btc_windows)[0] > btc_checkout['strike']

    fields = [row.select_one('td').get_text(strip=True).lstrip('>').strip()
              for row in html('fund-history.html').select('main table')[1].select('tbody tr')]
    assert set(fields) == {'nextPageCursor', 'list', 'memberId', 'currency', 'ioDirection', 'txnAmt',
                           'afterAmt', 'createTime', 'showBusiType', 'showBusiTypeEn', 'description',
                           'descriptionEn', 'currcCursor'}
    assert wallet['currency'] == 'BTC' and wallet['ioDirection'] == 'I'
    assert wallet['descriptionEn'] == 'Easy Earn | Flexible Interest Distribution'
    assert 'Dual Asset - Order records' in text_of(html('export.html'))
    assert 'Account Change Details' in text_of(html('export.html'))
    assert 'within 30 minutes' in text_of(html('faq.html')).lower()
    assert 'within five (5) minutes' in text_of(html('intro.html')).lower()
    terms = ' '.join(' '.join(pg.extract_text().split()) for pg in PdfReader(root / 'terms.pdf').pages)
    assert 'Effective Date: 22 July 2026' in terms
    assert 'do not guarantee delivery of the Settlement Amount at any specific time' in terms

    # Distinct orders sharing amount, asset, account and time collapse onto the same documented wallet matcher.
    order_fields = ('orderId', 'amount', 'currency', 'account', 'time')
    first = dict(zip(order_fields, ('test-A', '20', 'USDT', 'FUND', '08:05:00')))
    second = first | {'orderId': 'test-B'}
    match_key = tuple(key for key in order_fields if key != 'orderId')
    assert first != second and tuple(first[key] for key in match_key) == tuple(second[key] for key in match_key)

    result = {
        'schema_version': 1,
        'title': 'Bybit Dual Asset acceptance and wallet-credit evidence',
        'coverage': [
            [6162, 'Pending · BTC Buy Low checkout, maturity branch and wallet-record boundary verified',
             'July guide figures show two held BTC subscriptions and an estimated same-coin payout. A new September illustration is an empty 20-USDT-minimum checkout with 19.1554 USDT in its selected Funding Account, although its later public spot and index ranges are entirely above strike. The documented Funding ledger has no structured Dual Asset order key. No dated settled BTC ticket and matched credit were recovered.'],
            [6163, 'Pending · documented order and wallet fields distinguish a finished ETH Sell High',
             'The dated public ETH Sell High quote remains unmatched to an order. A separate linked ETH Buy Low documentation fixture demonstrates distinct indicative, selected and confirmed APRs and a USDT estimate that differs from the modeled ETH maturity branch. The documented Funding ledger has no structured Dual Asset order key, and its BTC sample is Easy Earn interest. No exact ETH Sell High accepted order or attributable credit was recovered.'],
        ],
        'results': [],
        'metrics': {'qualifying_credited_btc_buy_low': 0, 'qualifying_credited_eth_sell_high': 0,
                    'comparison_issuer_domains': 2, 'complete_fixing_windows_per_case_and_series': 2},
        'btc_new_public_checkout': btc_checkout | {
            'maturity_benchmark': btc_windows, 'conditional_payout_coin': 'USDT',
            'scope': 'Dated checkout illustration. No amount was entered and the selected wallet was below the displayed minimum. Neither an accepted order nor a credited transaction is shown.'},
        'different_direction_eth_control': {
            'amount_usdt': '20', 'strike_usdt_per_eth': '2325', 'direction': 'BuyLow', 'days': 3,
            'fixture_host': 'api-testnet.bybit.com', 'order_status': 'Success', 'position_status': 'Active',
            'settlement_time_utc': iso(position['settlementTime']), 'annualized_rates_decimal': rates,
            'order_coin_field': 'ETH', 'order_settlement_price': '', 'order_settlement_amount': '0',
            'order_receiving_account': '', 'position_expected_return_coin': 'USDT',
            'position_expected_return_amount': position['expectReturnAmount'], 'position_destination': 'FUND',
            'maturity_benchmark': eth_windows, 'payout_under_standard_branch_eth': modeled_eth,
            'scope': 'Public documentation example and production market benchmark. The venue fixing and a credited balance are unobserved. The modeled payout is conditional on the standard rule and the position terms.'},
        'credit_boundary': {
            'funding_wallet_fields': fields,
            'wallet_example': {'type': wallet['descriptionEn'], 'currency': wallet['currency'], 'is_dual_asset': False},
            'schema_ambiguity_control': 'Two distinct synthetic orders can share all amount, currency, destination and timestamp comparison values. A wallet row dedupe cursor identifies a wallet entry, not its Earn order.',
            'export_path': 'Bybit lists Dual Asset order records and Funding Account change details as separate authenticated CSV export categories. Public documentation contains no linked order-credit pair.',
            'timing': 'Bybit introductory help displays five minutes and the FAQ displays thirty minutes. The July 22 terms leave the exact account-credit time unguaranteed. These time indications do not evidence a credit.'},
        'source_receipts': {file: {'url': url, 'sha256': digest(root / file)} for file, url in sorted(SOURCES.items())},
    }
    args.output.write_bytes((json.dumps(result, indent=2, ensure_ascii=False, default=str) + '\n').encode('utf-8'))
    print(args.output.name, digest(args.output))
    print(f'BTC bounds {bounds(btc_windows)}. ETH bounds {(eth_low, eth_high)}. No attributed credit.')


if __name__ == '__main__':
    main()

