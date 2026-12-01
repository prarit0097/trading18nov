from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
PIN_TERMS = '2fc8cb63eb8277a4b6b3d3a07c0bf3fdb7fd7859d799bb64d9429792cf690ecf'
TERMS_URL = 'https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf'
DOCS = 'https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/'
HOSTS = ('api.bybit.com', 'api.bybitglobal.com')


def utc(millis):
    return datetime.fromtimestamp(int(millis)/1000, timezone.utc)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    parser = ArgumentParser()
    parser.add_argument('--prior', type=Path, required=True)
    parser.add_argument('--terms', type=Path, required=True)
    parser.add_argument('--as-of', required=True, type=datetime.fromisoformat)
    parser.add_argument('--output', type=Path, default=ROOT / 'nonpine-round103-6163-eth-maturity-gate.json')
    args = parser.parse_args()
    receipts_file = args.prior / 'public-product-call-receipts.json'
    receipts = json.loads(receipts_file.read_bytes())
    sources = {}

    def data(name):
        p = args.prior / (name + '.json')
        receipt = receipts[name]
        assert digest(p) == receipt['sha256'] and receipt['status'] == 200
        sources[name] = receipt
        body = json.loads(p.read_bytes())
        assert body['retCode'] == 0 and body['result']['category'] == 'DualAssets'
        return body

    quote_details, products = {}, []
    for host in HOSTS:
        product, = [p for p in data('live-eth-8h-' + host)['result']['list'] if p['productId'] == '164529']
        quote = data('live-quotes-164529-' + host)
        offer, = [q for q in quote['result']['list'] if q['productId'] == '164529']
        selected, = [q for q in offer['sellHighPrice'] if q['selectPrice'] == '1700']
        assert selected['apyE8'] == '915384631' and D(selected['maxInvestmentAmount']) >= D('0.009')
        assert product['status'] == 'Available' and not product['isVipProduct'] and product['duration'] == '8h'
        assert (product['baseCoin'], product['quoteCoin'], product['minPurchaseBaseAmount'],
                product['orderPrecisionDigitalBase']) == ('ETH', 'USDT', '0.009', 8)
        assert int(product['subscribeStartAt']) <= quote['time'] < int(selected['expiredAt']) < int(product['subscribeEndAt'])
        assert D(product['remainingAmountBase']) >= D(product['minPurchaseBaseAmount'])
        assert not any('fee' in key.lower() for payload in (product, offer, selected) for key in payload)
        products.append({key: value for key, value in product.items() if key not in {'remainingAmountBase', 'remainingAmountQuote'}})
        quote_details[host] = {'server_utc': utc(quote['time']).isoformat(), 'quote_expiry_utc': utc(selected['expiredAt']).isoformat(),
                               'lifetime_ms_at_server_response': int(selected['expiredAt'])-quote['time'],
                               'reference_price_usdt_per_eth': offer['currentPrice'], 'maximum_size_eth': selected['maxInvestmentAmount']}

    assert products[0] == products[1]
    product = products[0]
    assert utc(product['settlementTime']).isoformat() == '2026-12-02T07:59:59+00:00'
    assert utc(product['expectReceiveAt']).isoformat() == '2026-12-02T08:19:59+00:00'
    assert args.as_of < datetime.fromisoformat('2026-12-02T07:29:00+00:00')
    assert int(product['settlementTime']) - int(product['applyStartAt']) == 86_399_000

    assert digest(args.terms) == PIN_TERMS
    terms = ' '.join(' '.join(page.extract_text().split()) for page in PdfReader(args.terms).pages)
    assert 'Effective Date: 22 July 2026' in terms and '30-minute period immediately preceding 0800 (UTC)' in terms
    assert 'We do not currently charge a separate subscription or redemption fee' in terms
    assert 'with any applicable fees to be disclosed on the relevant Product Page prior to subscription' in terms
    assert 'In the case of a Product with a duration of 8 hours, the duration shall be 1/3' in terms
    assert 'Yield = Annual Rate × Settlement Amount × Duration ÷ 365' in terms
    p_eth, rate, target = Fraction(9, 1000), Fraction(915384631, 10**8), 1700
    eth = p_eth * (1 + rate / 1095)
    usdt = eth * target
    assert abs(D(eth.numerator)/D(eth.denominator)-D('0.009075237092958904109589041096')) < D('1e-27')
    assert abs(D(usdt.numerator)/D(usdt.denominator)-D('15.42790305803013698630136986')) < D('1e-25')

    report = {
        'id': 6163,
        'title': 'Bybit ETH Sell High frozen commercial quote maturity gate',
        'coverage': [[6163, 'Pending · ETH Sell High quote expires ahead of future fixing',
                      'Product 164529 was quoted at 1,700 USDT per ETH and exact apyE8 915384631 on December 1, 2026. The ordinary eight-hour plan’s 0.009 ETH public minimum is within both quote maxima. Maturity and both fixing windows are future at the verification time. Quote and product schemas show no fee-override field. No actual rate acceptance, payout branch or funding credit was established.']],
        'results': [],
        'metrics': [],
        'as_of_utc': args.as_of.isoformat(),
        'product_id': '164529',
        'product': product,
        'frozen_quote': {'strike_usdt_per_eth': target, 'apy_e8': 915384631, 'per_host': quote_details,
                         'scope': 'The public 0.009 ETH minimum is admissible by amount and precision in the catalog. An actual funded and confirmed order and applied rate are unavailable.'},
        'fee_rule': {'source': TERMS_URL, 'sha256': PIN_TERMS,
                     'scope': 'The July 22 terms apply at the observation date. They provide a zero separate subscription and redemption fee standard and allow disclosed variations. No override is shown by the captured catalog and quote schemas, and the exact accepted order page has not been recovered.'},
        'nominal_term': 'The advertised eight-hour term maps to 1/3 day under the policy. Public catalog applyStartAt equals subscription opening and is 23h59m59s before maturity. That generic clock does not establish the applied yield interval for a particular order.',
        'conditional_gross_only': {'below_strike_eth': str(D(eth.numerator)/D(eth.denominator)),
                                   'at_or_above_strike_usdt': str(D(usdt.numerator)/D(usdt.denominator)),
                                   'scope': 'Counterfactual branch equations from the stored offered rate and exact minimum. The zero-separate-fee standard scenario equals these values if accepted unchanged. A historical payout, return and drawdown cannot be computed while the fixing is in the future.'},
        'next_observation': {'benchmark_start_utc': '2026-12-02T07:29:00+00:00',
                             'benchmark_end_utc': '2026-12-02T08:00:00+00:00',
                             'instruction': 'After the end of the window, retrieve complete ETHUSDT spot minute candles from both issuer domains. Check the nominal 07:30 window and the exact product clock in the enclosing 07:29 window. Select the standard modeled branch only if the upper price bound is below 1,700 or the lower bound is at least 1,700. Otherwise require the applicable fixing. The branch check supplies no actual order receipt.'},
        'references': [DOCS + 'product-info', DOCS + 'product-quote',
                       'https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset'],
        'frozen_source_receipts': sources,
    }
    args.output.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode())
    print(args.output.name, digest(args.output))


if __name__ == '__main__':
    main()

