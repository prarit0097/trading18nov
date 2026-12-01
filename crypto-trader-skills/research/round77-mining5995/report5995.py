import json
from decimal import Decimal as D
from urllib.parse import urlencode

from replay5995 import DATE, ROOT, TAPES, hash_file, write


COMMIT = '3351adad0a09f6a57a202219d3e52fe794672421'
REPO = f'https://github.com/hummingbot/hummingbot/blob/{COMMIT}/'
NAME = 'nonpine-round77-hummingbot-liquidity-mining-5995'


def main():
    sample = json.loads((ROOT / 'source-replay5995.json').read_bytes())
    validated = json.loads((ROOT / 'verified5995.json').read_bytes())
    assert hash_file(ROOT / 'verified5995.json') == hash_file(ROOT / 'verified5995-repeat.json')
    gross, fees, net = (D(validated['matched_realized'][k]) for k in ('gross_usdt', 'fees_usdt', 'net_usdt'))
    assert gross - fees == net and validated['reward_payout'] == 'unmeasured'
    starting = D(sample['seed_balances']['USDT']) * 2
    row = {'id': 5995, 'group': 'Hummingbot V1 liquidity mining / matched BTC rotation only',
           'period': '2026-09-01 00:00:01–00:43:36.252 UTC', 'market': 'OKX BTC-USDT spot', 'quote_currency': 'USDT',
           'exit': 'Source skewed maker buy replenishes the 0.0001 BTC maker sale through native signed prints. Extra base is excluded from realized P&L.',
           'interval': '1 s original source clock, 10 s minimum refresh time, 25 ms modeled order/cancel transport',
           'trades': 1, 'unsettled': 0, 'gross_wins': int(gross > 0), 'fee_wins': int(net > 0), 'net_wins': int(net > 0),
           'gross': float(gross), 'fees': float(fees), 'after_fees': float(net), 'net': float(net), 'funding': 0, 'execution': 0,
           'gross_dd': float(max(0,-gross)), 'fee_dd': float(max(0,-net)), 'net_dd': float(max(0,-net)), 'net_dd_pct': float(max(0,-net)/starting),
           'realized_gross': float(gross), 'realized_after_fees': float(net), 'realized_net': float(net)}
    coverage = [[5995, 'Tested · BTC spot liquidity-mining matched inventory rotation',
                 'One bounded Hummingbot V1 trading-only BTC rotation, with source inventory skew, quote renewal and six raw signed fill witnesses. '
                 'Matched 0.0001 BTC realized accounting is verified. Extra inventory and unattributed campaign rewards remain separate.']]
    main_folder = 'hummingbot/strategy/liquidity_mining/'
    sources = {f: {'url': REPO + repo_rel, 'sha256': hash_file(ROOT / f)} for f, repo_rel in {
        'start.py': main_folder+'start.py', 'config.py': main_folder+'liquidity_mining_config_map.py',
        'liquidity_mining.py': main_folder+'liquidity_mining.py', 'data_types.py': main_folder+'data_types.py',
        'tests.py': 'test/hummingbot/strategy/liquidity_mining/test_liquidity_mining.py',
        'inventory_skew_calculator.pyx': 'hummingbot/strategy/pure_market_making/inventory_skew_calculator.pyx',
        'utils.py': 'hummingbot/strategy/utils.py', 'parrot.py': 'hummingbot/connector/parrot.py',
    }.items()}
    archives = [{'name': f'{DATE}-okx-book.csv.gz', 'sha256': hash_file(TAPES / f'{DATE}-okx-book.csv.gz'),
                 'url': 'https://datasets.tardis.dev/v1/okex/book_snapshot_5/2026/09/01/BTC-USDT.csv.gz'}]
    filters = '[{"channel":"trades","symbols":["BTC-USDT"]}]'
    for offset in range(0, 60, 10):
        part = f'okx-native-{offset:04d}.jsonl.gz'
        archives.append({'name': part, 'sha256': hash_file(ROOT / part), 'offset_minutes': offset, 'slice_minutes': 10,
                         'url': 'https://api.tardis.dev/v1/data-feeds/okex?' + urlencode({'from': DATE, 'offset': offset, 'sliceSize': 10, 'filters': filters}),
                         'request_header': 'Accept-Encoding: gzip'})
    report = {'schema': 'nonpine-verified-native-evidence-v1', 'source_commit': COMMIT, 'coverage': coverage, 'results': [row],
              'source_files': sources,
              'setup': {
                  'required_inputs': 'Exchange, markets, common base/quote token, base-denominated order amount in this case, spread and target base percentage. The published strategy has no assigned historical account.',
                  'frozen_fixture': 'OKX single-pair BTC-USDT is valid under the source’s one-or-more filter. Select BTC as base token, nominal 0.0001 BTC, 0.05% half-spread and 50% base target. The last two values come from upstream unit-test settings. Keep published default inventory skew enabled. Start when the first venue book is ready, use a 1-hour public archive, and stop on the first control slice with independently proven opposite fills.',
                  'seed': sample['seed_balances'], 'seed_equity_usdt': str(starting),
                  'preserved_default_features': 'Inventory skew on, inventory range multiplier 1, 10 s minimum refresh, 0.2% change tolerance, 3,600 s maximum age, 300 s volatility interval, 10 averaged volatility intervals, 1 volatility multiplier and disabled positive max spread cap.',
                  'scope': 'One source-supported required-input alternate, with exact Python decision and callback class. The native Cython inventory function is run through a Python seam preserving its numeric logic. No production Cython ABI, multi-market competition, order submissions or exact private account state are inferred.',
              },
              'lifecycle': {
                  'quote_and_inventory': 'The source initializes equal-value budgets, calculates proposed bid/ask from public mid, widens by its measured historical ranges, applies skew, caps quantity by available balances and quantizes fee-aware sizes. The 0.0001 BTC initial sale increases the buy-side budget. It subsequently posts a 0.00014913 BTC buy and 0.00005074 BTC ask using skew.',
                  'renewal': 'The existing bid reaches its 0.2% price-drift cancel gate after its minimum refresh period. The source schedules a next-tick replacement by setting a 0.1 s refresh delay after cancellation. The open post-boundary ask is excluded from this completed economic cohort.',
                  'native_signed_evidence': 'Two signed raw OKX buy-side messages strictly above the resting ask cover the 0.0001 BTC sale. Four signed raw sell-side messages below the later resting bid cover the 0.00014913 BTC buy. Both placements are checked against native-timestamp top of book, and each modeled fill is no larger than the corresponding raw available agg trade. The strict through rule avoids assuming a filled equal-price touch or private queue rank.',
                  'accounting': 'Hummingbot OKX connector maker preset 8 bps for both directions. Model sell fee in USDT and buy fee in acquired BTC. Compare original sell proceeds to cost of replenishing the same 0.0001 BTC net quantity. Allocate maker fee using net acquired unit cost. Value remaining 0.000049010696 BTC separately off the last causally visible midpoint. Closed drawdown refers to this matched rotation and values opening cash/base seed at its launch mark.',
                  'rewards': 'miner_status_df reads current Parrot Miner campaign rate, payout token, spread and liquidity statistics for display. Campaign budgets are not account-attributable payout receipts. The selected historical account/campaign enrollment, earned tokens and conversion are unmeasured.',
              },
              'verified': validated, 'archive_provenance': archives,
              'full_source_replay_sha256': validated['repeat_replay_sha256'],
              'proof_scripts': {f: hash_file(ROOT / f) for f in ('replay5995.py','verify5995.py','report5995.py','verified5995.json','verified5995-repeat.json')},
              'reproduce': ['py -3.13 replay5995.py source-replay5995.json','py -3.13 replay5995.py source-replay5995-repeat.json',
                            'py -3.13 verify5995.py','py -3.13 verify5995.py verified5995-repeat.json','py -3.13 report5995.py'],
              'references': ['https://hummingbot.org/strategies/v1-strategies/liquidity-mining/',
                             'https://www.okx.com/docs-v5/en/#order-book-trading-market-data-ws-trades-channel',
                             'https://docs.tardis.dev/historical-data-details/okex',
                             REPO+'hummingbot/connector/exchange/okx/okx_utils.py']}
    write(NAME + '.json', report)
    write(NAME + '-workbook.json', {'coverage': coverage, 'results': [row], 'source_report': NAME + '.json'})
    print('Sealed',NAME,'matched net',net,'reward payout',validated['reward_payout'])


if __name__ == '__main__':
    main()
