from argparse import ArgumentParser
import csv
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
import gzip
from hashlib import sha256
import json
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
REPORT = 'nonpine-round103-6162-bybit-conditional-payout.json'
PRIOR = 'nonpine-round96-bybit-buy-low-6162.json'
PRIOR_HASH = 'e0104893d8d279ac56342864ea93ec21b442ce167fcd644d79a028d9574eeeca'
TERMS_HASH = '2fc8cb63eb8277a4b6b3d3a07c0bf3fdb7fd7859d799bb64d9429792cf690ecf'
TERMS_URL = 'https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf'
APR_URL = 'https://www.bybit.com/en/help-center/article/Differences-Between-Bybit-Earn-Products'
TRADE_FILE = 'BTCUSDT_2026-07-10.csv.gz'
FIXINGS = ('07:29:00-07:59:00', '07:30:00-08:00:00', '07:27:00-08:03:00')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def millis(clock):
    date = datetime.fromisoformat('2026-07-10T' + clock + '+00:00')
    return int(date.timestamp() * 1000)


def market_windows(data, refs, earlier):
    source = data / TRADE_FILE
    assert digest(source) == refs[TRADE_FILE]['sha256']
    bounds = {window: tuple(map(millis, window.split('-'))) for window in FIXINGS}
    prints = []
    with gzip.open(source, 'rt', encoding='ascii', newline='') as f:
        for event in csv.DictReader(f):
            clock = int(event['timestamp'])
            if bounds[FIXINGS[-1]][0] <= clock < bounds[FIXINGS[-1]][1]:
                prints.append((clock, D(event['price'])))
    checks = {}
    for name, (start, end) in bounds.items():
        tape = [price for clock, price in prints if start <= clock < end]
        sealed = earlier['maturity_market_evidence']['windows'][name]
        assert (len(tape), min(tape), max(tape)) == (sealed['signed_spot']['raw_prints'],
                                                       D(sealed['signed_spot']['raw_low']),
                                                       D(sealed['signed_spot']['raw_high']))
        assert min(tape) > 61000
        results = {'print_count': len(tape), 'trade_low': min(tape), 'trade_high': max(tape)}
        for field in ('spot', 'index'):
            legs = []
            for host in ('api.bybit.com', 'api.bybitglobal.com'):
                filename = f'july-maturity-{field}-{host}.json'
                path = data / filename
                assert digest(path) == refs[filename]['sha256']
                reply = json.loads(path.read_bytes())
                assert reply['retCode'] == 0
                legs.append(reply['result']['list'])
            assert legs[0] == legs[1]
            period = [row for row in legs[0] if start <= int(row[0]) < end]
            assert sorted(int(c[0]) for c in period) == list(range(start, end, 60_000))
            low, high = min(D(c[3]) for c in period), max(D(c[2]) for c in period)
            assert (low, high) == (D(sealed[field]['low']), D(sealed[field]['high']))
            assert low > 61000
            results[field] = {'low': low, 'high': high}
        checks[name] = results
    return checks


def main():
    ap = ArgumentParser()
    ap.add_argument('--prior-dir', type=Path, required=True)
    ap.add_argument('--terms', type=Path, required=True)
    ap.add_argument('--april-doc', type=Path, default=ROOT / 'april-earn-comparison.html')
    ap.add_argument('--output', type=Path, default=ROOT / REPORT)
    args = ap.parse_args()
    data = args.prior_dir
    assert digest(data / PRIOR) == PRIOR_HASH and digest(args.terms) == TERMS_HASH
    earlier = json.loads((data / PRIOR).read_bytes())
    refs = json.loads((data / 'july-market-manifest.json').read_bytes())
    windows = market_windows(data, refs, earlier)
    pictures = json.loads((data / 'raw-visual-spot-receipts.json').read_bytes())
    names = ('official-figure-06.png', 'official-figure-08.png', 'official-figure-09.png')
    for filename in names:
        assert digest(data / filename) == pictures[filename]['sha256']

    comparison = ' '.join(BeautifulSoup(args.april_doc.read_bytes(), 'html.parser').stripped_strings)
    assert 'Last updated on 2026-04-08' in comparison
    assert 'yield is determined by the APR locked in at the time of subscription' in comparison
    terms = ' '.join(' '.join(pg.extract_text().split()) for pg in PdfReader(args.terms).pages)
    assert 'Effective Date: 22 July 2026' in terms
    assert 'applied on a retroactive basis' in terms
    assert 'fee, or other outcome' in terms and 'terms displayed on the relevant Product Page at the relevant time' in terms
    assert 'do not currently charge a separate subscription or redemption fee' in terms
    assert 'applicable fees to be disclosed on the relevant Product Page prior to subscription' in terms
    assert 'Yield = Annual Rate × Settlement Amount × Duration ÷ 365' in terms
    assert 'The Yield accrues from the point at which the subscription is confirmed' in terms

    rows = earlier['quote_scope']['rows']
    assert [D(row['visible_holdings_booked_apr_pct']) for row in rows] == [D('107.71'), D('119.25')]
    entries = []
    for row in rows:
        assert row['direction'] == 'Buy Low' and row['illustrated_pair'] == 'BTC-USDT'
        assert (row['illustrated_principal_usdt'], row['target_price_usdt_per_btc'], row['investment_term_days']) == ('100', '61000', 1)
        assert row['history_settlement_price'] == row['history_to_account'] == '--' and not row['settled_credit_observed']
        assert row['funding_source_in_history'] == 'UTA'
        principal, apr_pct = D(row['illustrated_principal_usdt']), D(row['visible_holdings_booked_apr_pct'])
        coupon = principal * (apr_pct / 100) / 365
        entries.append({'illustrated_holdings_order_time_utc': row['visible_holdings_order_time_utc'],
                        'principal_usdt': principal, 'booked_apr_percent_display': apr_pct,
                        'gross_credit_usdt_under_standard_branch': principal + coupon,
                        'increment_usdt_under_zero_separate_fee': coupon,
                        'break_even_total_fee_bps_of_principal': coupon / principal * 10_000,
                        'quote_funding_source_display': row['funding_source_in_history']})
    principal = sum(entry['principal_usdt'] for entry in entries)
    modeled_net = sum(entry['increment_usdt_under_zero_separate_fee'] for entry in entries)
    final = principal + modeled_net
    image_estimate = D(earlier['quote_scope']['recorded_active_total_estimated_proceeds_usd'])
    assert final.quantize(D('0.01'), rounding=ROUND_HALF_UP) == image_estimate == D('200.62')
    assert final.quantize(D('0.00000001')) == D('200.62180822')
    picture_precision_bound = final - (image_estimate - D('0.005'))

    report = {
        'id': 6162,
        'title': 'Bybit BTC Buy Low conditional cash settlements and fee boundary',
        'coverage': [[6162, 'Pending · standard fee model verified and July ticket-specific charges unresolved',
                      'Dated Bybit figures show two 100-USDT BTC Buy Low holdings at 107.71% and 119.25%. Both independently verified July 10, 2026 fixing windows imply USDT payout. The standard-policy scenario gives 200.62180822 USDT total, but Bybit’s retroactive terms preserve any fee disclosed on the earlier Product Page. The two order-history rows omit terminal fixing and destination, and no settled credit or ticket-specific fee was recovered.']],
        'results': [],
        'metrics': [],
        'model_basis': {'maturity_date': '2026-07-10', 'earlier_maturity_inferred_from_shared_term': True,
                        'principal_asset': 'USDT', 'standard_payout_asset': 'USDT', 'term_days': 1, 'day_count': 365,
                        'target_price_usdt': 61000, 'separate_fee_scenario_usdt': '0',
                        'scope': 'Two displayed holdings in an issuer illustration with an unverified backend. The standard product terms are modeled as written, with no exception, taxes, external withdrawals or reinvestment. This is conditional performance with no actual ledger performance report.'},
        'market_branch_checks': windows,
        'conditional_entries': entries,
        'conditional_summary': {'principal_usdt': principal, 'payout_usdt': final, 'net_profit_usdt': modeled_net,
                                'net_return_percent': modeled_net / principal * 100,
                                'combined_fee_break_even_usdt': modeled_net,
                                'combined_fee_break_even_bps': modeled_net / principal * 10_000,
                                'after_fee_profit_formula': 'Coupon sum less any separate fees, expressed in USDT. The computed result sets those fees to zero under the standard scenario.',
                                'nominal_book_settlement_only_drawdown_percent': '0',
                                'book_assumption': '200 USDT modeled capital. Carry locked subscription principal at face until maturity, with cash credits at modeled maturity. No interim mark-to-market series or liquidity drawdown was inferred.'},
        'fee_evidence': {'pre_maturity_issuer_support': 'The April 2026 help comparison says the yield is set by the APR locked at subscription.',
                         'terms_effective_date': '2026-07-22', 'terms_clauses': ['1.6', '5.1.4', '5.2', '5.4', '5.5', '7'],
                         'scope': 'Terms apply retroactively and preserve outcomes and fees under the then-displayed Product Page. They describe no separate current subscription/redemption fee, reserve the right to publish fee changes, and separate payout time from account credit.',
                         'image_estimate_usd': image_estimate,
                         'rounded_display_sensitivity_usdt': picture_precision_bound,
                         'display_sensitivity_scope': 'Under an assumed par USD conversion and round-to-nearest-cent display with unchanged APR, this much total deduction could still display 200.62. The displayed estimate does not show the actual credited USDT or establish this physical fee bound.'},
        'source_receipts': {'prior_report_sha256': PRIOR_HASH,
                            'terms': {'url': TERMS_URL, 'sha256': TERMS_HASH},
                            'april_comparison': {'url': APR_URL, 'sha256': digest(args.april_doc)},
                            'figures': {name: pictures[name] for name in names},
                            'market': {name: rec for name, rec in refs.items() if name.startswith('july-maturity-') or name == TRADE_FILE}},
        'remaining_dependency': 'The dated per-order fee disclosure or a linked net credit and terminal order. Literal display precision of the booked APR and the exact credit precision are also unverified.',
    }
    args.output.write_bytes((json.dumps(report, indent=2, ensure_ascii=False, default=str) + '\n').encode())
    print(args.output.name, digest(args.output), final, modeled_net)


if __name__ == '__main__':
    main()

