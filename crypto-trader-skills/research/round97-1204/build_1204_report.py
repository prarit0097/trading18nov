from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json

ROOT = Path(__file__).resolve().parent

def get(name):
    return json.loads((ROOT/name).read_bytes())

def sig(name):
    return sha256((ROOT/name).read_bytes()).hexdigest()

screen = get('market-screen1204.json')
final = get('independent1204.json')
fixtures = get('fee-inventory1204.json')
raw = json.loads(gzip.decompress((ROOT/'hedged1204.json.gz').read_bytes()))
checks = final['independent_decimal_venue_replay']
assert sig('hedged1204.json.gz') == final['verified_repeat_sha256'] == sig('hedged-repeat1204.json.gz')
assert final['official_maker_prints_signed_crosschecked'] == 19273
assert len(fixtures['controls']) == 6 and len(screen['routes']) == 8 and len(raw['cases']) == 7
assert not any(row.get('fully_flat') for row in checks[1:])
primary = next(row for row in checks if row.get('latency_us') == 20000)
assert {k: Decimal(v) for k,v in primary['balances'].items()} == {'ETH': Decimal(1), 'BTC': Decimal('.000003')}
extended = next(row for row in checks if row.get('latency_us') == 40000)
assert Decimal(extended['cash_change_dai_after_fees_without_mark']) == Decimal('3.96519235455')
assert Decimal(extended['retained_inventory_mark_dai']) == Decimal('0.10293015')
files = ['README.md', 'fetch_1204_venues.py', 'fetch_1204_official.py', 'screen_1204_venues.py',
         'stage_1204_dai.py', 'replay_1204_dai.cjs', 'independent_1204_dai.py',
         'verify_1204_fee_inventory.cjs', 'build_1204_report.py', 'market-inputs1204.json',
         'market-screen1204.json', 'official-trades1204.json', 'independent1204.json', 'fee-inventory1204.json']
sources = {
    'author': 'https://www.fmz.com/strategy/365407',
    'author_capture': 'https://web.archive.org/web/20220704055327id_/https://www.fmz.com/strategy/365407',
    'fmz_precision': 'https://www.fmz.com/bbs-topic/5447',
    'binance_2021_step_change': 'https://www.binance.com/zh-CN/support/announcement/detail/6925d618ab6b47e2936cc4614eaad64b',
    'binance_spot_rules': 'https://developers.binance.com/en/docs/products/spot/filters',
    'binance_2022_fee_discount': 'https://www.binance.com/en/support/announcement/detail/844f0bae047d4be4903303cb743734e1',
    'binance_fee_currency': 'https://www.binance.com/en-NZ/support/faq/detail/115000583311/',
    'binance_public_trade_archive': 'https://github.com/binance/binance-public-data',
    'tardis_archived_book_docs': 'https://docs.tardis.dev/historical-data-details/binance',
}
summary = {
    'id': 1204,
    'title': 'Triangular arbitrage from small-asset order-book spreads',
    'coverage': 'Pending \u00b7 Exact July 2022 Binance BTC/ETH maker and hedge replay. Primary stops with ETH retained. Sensitivities leave sub-lot BTC and use modeled fee funding.',
    'results': [],
    'metrics': None,
    'sources': sources,
    'source_proofs': {'markdown_sha256': fixtures['source_pin'], 'normalized_javascript_sha256': fixtures['normalized_js_pin'],
                      'published_defaults': raw['default_settings']},
    'market_screen': {
        'routes': [[q['day'],q['route']] for q in screen['routes']],
        'freshness_summaries': {str(age): {
            'usable_polls': sum(p['usable_polls'] for q in screen['routes'] for p in q['profiles'] if p['age_max_us'] == age),
            'candidate_polls': sum(p['candidate_polls'] for q in screen['routes'] for p in q['profiles'] if p['age_max_us'] == age)}
            for age in (500000, 5000000)},
        'selected_anchor': 'Sole fresh candidate with at least 1 ETH strict lower signed sell volume in first 500ms. 2022-07-01T00:29:28Z, ETHDAI/ETHBTC/BTCDAI.',
    },
    'execution_replay': {
        'settings': '20ms is primary as in R70. 10ms and 40ms are latency sensitivities. Published Buy-only, R70 two-ETH maker cap, one-ETH hedge size, unchanged price thresholds. Published Test also ran and made zero submissions.',
        'maker_model': 'The hypothetical bid was below the available ask. Binance ETHDAI prints 10350946 and 10350947 were signed sells strictly below the 1093.78 DAI bid, with 3.0518 ETH combined volume. Original pending maker state receives at most two ETH.',
        'taker_model': 'Causal max(exchange time, local capture receipt) and separately imposed 500ms taker quote age. Walk visible bids at modeled arrival and deduct all previously consumed displayed quantity by price. No forced liquidation of residue.',
        'sizing': 'Apply published BTCDAI 0.00001 BTC and ETHDAI/ETHBTC 0.0001 ETH quantity steps through FMZ decimal truncation. The unrounded controls permit off-grid BTC orders and remain diagnostic.',
        'fees': 'Source 0.075% per leg in a separately funded modeled fee asset. Binance documented the availability of BNB discount. Fees reported in quote-equivalent DAI, converting ETHBTC proceeds with the causal BTCDAI bid. No actual author account or fee-asset ledger.',
        'clock': 'Full source run bounded by 45 seconds of archive tape. Actual modeled stops stem from the source spread guard. Terminal retained assets are marked at the causal bid. The quote mark of sub-lot BTC is separate from cash.',
        'independent_results': final,
        'official_trade_zip_proofs': get('official-trades1204.json'),
    },
    'source_fixtures': fixtures,
    'remaining_evidence': 'A source-supported historical path where the original state machine completes both ETH hedges and returns BTC inventory to its initial level at admissible lot sizes, plus actual fee funding if claiming author-account performance.',
    'file_proofs': {name:sig(name) for name in files},
}
dest = ROOT/'fmz-native-round96-1204-maker-btc-dust.json'
dest.write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
print(dest.name,sha256(dest.read_bytes()).hexdigest(),'verified no full-flat cases')

