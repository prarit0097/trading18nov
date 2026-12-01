import json
from decimal import Decimal as D

from replay5993 import PIN, PREV, ROOT, TAPES, hash_file, write


NAME = 'nonpine-round76-hummingbot-cross-exchange-mining-5993'
COMMIT = '3351adad0a09f6a57a202219d3e52fe794672421'
URL = f'https://github.com/hummingbot/hummingbot/blob/{COMMIT}/'
DATE = '2026-09-01'
MAIN = 'hummingbot/strategy/cross_exchange_mining/'


def main():
    chosen_path = ROOT / f'{DATE}-candidate5993.json'
    sample = json.loads(chosen_path.read_bytes())
    checked = json.loads((ROOT / 'verified5993.json').read_bytes())
    assert checked['source_derived_replay_identical_sha256'] == hash_file(chosen_path)
    assert hash_file(ROOT / 'verified5993.json') == hash_file(ROOT / 'verified5993-repeat.json')
    gross = D(checked['realized']['gross_usdt'])
    fees = D(checked['realized']['fees_usdt'])
    net = D(checked['realized']['net_usdt'])
    assert gross - fees == net
    dust_marked = D(checked['marks']['unrealized_residual_pnl_usdt'])
    assert abs(D(checked['marks']['combined_trading_equity_net_usdt']) - (net + dust_marked)) < D('1e-24')
    assert checked['settled_to_configured_deadband'] and checked['external_mining_reward'] == 'unmeasured'
    start = D(200) + D('.0005') * sum(sum(D(str(book[c][0][0])) for c in (3, 4)) / 2 for book in sample['initial_books'].values())
    row = {
        'id': 5993, 'group': 'Hummingbot V1 mining / BTC matched inventory rebalance only',
        'period': '2026-09-01 00:00:02–18:28:02 UTC', 'market': 'OKX BTC-USDT spot maker and Binance BTCUSDT spot rebalance',
        'quote_currency': 'USDT', 'exit': 'Source aggregate balance check dispatches MARKET sell and verifies the original configured tolerance after restoration. Only the matched base portion is closed and scored.',
        'interval': '1s source tick, 5s balance throttle, 25ms dispatch minimum and observed next venue event',
        'trades': 1, 'unsettled': 0, 'gross_wins': int(gross > 0), 'fee_wins': int(net > 0), 'net_wins': int(net > 0),
        'gross': float(gross), 'fees': float(fees), 'after_fees': float(net), 'net': float(net), 'execution': 0, 'funding': 0,
        'gross_dd': float(max(-gross, 0)), 'fee_dd': float(max(-net, 0)), 'net_dd': float(max(-net, 0)), 'net_dd_pct': float(max(-net, 0) / start),
        'realized_gross': float(gross), 'realized_after_fees': float(net), 'realized_net': float(net),
    }
    coverage = [[5993, 'Tested · BTC spread and inventory rebalance within configured tolerance',
                 'One matched trading-only V1 cohort executed with an explicit BTC amount/deadband variant, public maker-through and Binance native depth. '
                 'Matched-subset fees and P&L verified. The 0.0000091004 BTC residual stays marked separately. External liquidity-mining rewards and original private deployment are unmeasured.']]
    modules = {file: {'url': URL + rel, 'sha256': hash_file(ROOT / file)} for file, rel in {
        'start.py': MAIN + 'start.py', 'cross_exchange_mining.pyx': MAIN + 'cross_exchange_mining.pyx',
        'cross_exchange_mining.pxd': MAIN + 'cross_exchange_mining.pxd', 'config.py': MAIN + 'cross_exchange_mining_config_map_pydantic.py',
        'instant_volatility.py': 'hummingbot/strategy/__utils__/trailing_indicators/instant_volatility.py',
        'indicator_base.py': 'hummingbot/strategy/__utils__/trailing_indicators/base_trailing_indicator.py',
        'ring_buffer.pyx': 'hummingbot/strategy/__utils__/ring_buffer.pyx', 'exchange_base.pyx': 'hummingbot/connector/exchange_base.pyx',
        'strategy_base.pyx': 'hummingbot/strategy/strategy_base.pyx',
        'strategy_config_data_types.py': 'hummingbot/client/config/strategy_config_data_types.py',
    }.items()}
    assert modules['cross_exchange_mining.pyx']['sha256'] == PIN
    notes = {
        'required_source_configuration': 'Maker and taker connector/pair, base inventory target and minimum profitability are required. The pinned code does not choose an original BTC/ETH deployment or supply the required values.',
        'reference_scope': 'One cold-start central limit order book test on an available BTC archive day. Seed 0.0005 BTC and 100 USDT on each venue, 0.001 BTC aggregate target and 0.25% required minimum profitability. Fixed target and spread inputs were set before replay. The required 0.25% input is calibrated to the published combined fee setting, not a back-fitted reward.',
        'documented_override': 'The published min_order_amount default is zero. Set 0.00002 BTC, two Binance BTC lot increments, through its documented config field. The original code uses this same parameter for qualifying quote sizes and the aggregate inventory deadband. Actual initial and rebalancing sizes are larger than both the configured threshold and exchange order minima.',
        'preserved_defaults': 'Balance throttle 5 seconds, referenced slippage 5%, up/down spread tolerances each 0.05%, 120-sample volatility, 3,600-second historical profitability adjustment, rate curve 1 and source combined trade_fee setting 0.25%. The source’s 0.999 quantity haircut and both connectors’ lot rounding are applied.',
        'cold_start': 'The original adjust_profitability_lag searches for the latest local data/trades_*.csv and returns 0 if absent. The isolated run has no private prehistory and exercises that cold branch. No hot-start 24-hour trade ledger, campaign IDs, rewards, or mined token conversions are claimed.',
        'volatility': 'The source uses a 120-sample root-mean-square tick difference and three-sigma spread adjustment, rounded in 0.00025 increments. Original Python indicator methods ran with a ring-buffer stand-in preserving C float rounding of stored samples.',
        'execution_boundary': 'Source-derived Cython method bodies were run in a Python host after removing C declarations and type annotations. Cython production extension ABI, exchange authentication and private fills were outside scope. This preserves order, volatility, refresh, balance and amount calculation statements. It is a model of public historical conditions.',
        'maker': 'Hummingbot post-only order rests at 76,750.00 for 0.00049950 BTC. One OKX raw same-taker sell print aggregates seven matches at 76,749.90 and total 0.00297650 BTC. The quote and tape confirm a volume-sufficient through rather than an exact queue touch. A same-tick replacement remained tracked, with no assessed through print until the next balance gate.',
        'hedge': 'The next source tick notices aggregate excess and compares both venues. It chooses Binance MARKET sell of 0.00049 BTC. First public native venue event 54.998 ms after 25 ms minimum arrival shows 5.67163 BTC at 76,737.00, independently matched by raw sequence bookTicker and L2 messages. Book-relative price/slippage is counted in gross; the MARKET price argument does not impose a protected LIMIT.',
        'fees_and_basis': 'Selected fee model uses the pinned Hummingbot OKX 8 bps maker and Binance 10 bps taker presets. OKX fee is deducted from acquired base. Allocated maker acquisition fee follows per-net-BTC cost basis for the realized matched portion. Actual account-specific tiers and mining rewards are not inferred.',
        'residual': '0.0000091004 BTC remains above the 0.001 BTC target after fees and lot rounding, within the configured 0.00002 BTC deadband. The actual check returns no additional restore order within the selected fixture. In the zero-default counterfactual applied to the same post-trade wallet, the source requests another sell whose final quantity is below venue minimum. The residual is marked and kept outside realized P&L.',
        'limits': 'One observation does not estimate general win frequency or production performance. The campaign rewards, paid fees, original accounts, original required settings and any private exact event-level execution are each unmeasured.',
    }
    urls = {
        'okx-book': 'https://datasets.tardis.dev/v1/okex/book_snapshot_5/2026/09/01/BTC-USDT.csv.gz',
        'okx-trades': 'https://datasets.tardis.dev/v1/okex/trades/2026/09/01/BTC-USDT.csv.gz',
        'binance-book': 'https://datasets.tardis.dev/v1/binance/book_snapshot_5/2026/09/01/BTCUSDT.csv.gz',
    }
    archives = {label: {'file': f'{DATE}-{label}.csv.gz', 'sha256': hash_file(TAPES / f'{DATE}-{label}.csv.gz'), 'url': url}
                for label, url in urls.items()}
    archives['binance-sizing-25'] = {'file': f'{DATE}-binance-book25.csv.gz', 'sha256': hash_file(PREV / f'{DATE}-binance-book25.csv.gz'),
                                    'url': 'https://datasets.tardis.dev/v1/binance/book_snapshot_25/2026/09/01/BTCUSDT.csv.gz'}
    archives['raw-okx-spot-1107'] = {'file': 'okx-native-1107.jsonl.gz', 'sha256': hash_file(ROOT / 'okx-native-1107.jsonl.gz'),
                                    'query': {'exchange': 'okex', 'from': DATE, 'offset': 1107, 'sliceSize': 10, 'channels': ['trades'], 'symbol': 'BTC-USDT'}}
    archives['raw-binance-spot-1108'] = {'file': 'binance-native-1108.jsonl.gz', 'sha256': hash_file(ROOT / 'binance-native-1108.jsonl.gz'),
                                         'query': {'exchange': 'binance', 'from': DATE, 'offset': 1108, 'sliceSize': 10, 'channels': ['bookTicker','depth'], 'symbol': 'btcusdt'}}
    report = {'schema': 'nonpine-verified-native-evidence-v1', 'coverage': coverage, 'results': [row], 'source_commit': COMMIT,
              'pinned_modules': modules, 'scope': notes, 'verified_execution': checked,
              'market_archives': archives, 'seed_equity_usdt': str(start), 'source_orders': {'maker': sample['maker_order'], 'rebalance': sample['balance_request']},
              'references': ['https://hummingbot.org/strategies/v1-strategies/cross-exchange-mining/',
                             'https://www.okx.com/docs-v5/en/#order-book-trading-market-data-ws-trades-channel',
                             'https://docs.tardis.dev/historical-data-details/binance', 'https://docs.tardis.dev/historical-data-details/okex',
                             URL+'hummingbot/connector/exchange/okx/okx_utils.py', URL+'hummingbot/connector/exchange/binance/binance_utils.py'],
              'reproduction': {'commands': [f'py -3.13 replay5993.py {DATE}', f'py -3.13 replay5993.py {DATE} {DATE}-candidate5993-repeat.json',
                                             'py -3.13 verify5993.py', 'py -3.13 verify5993.py verified5993-repeat.json', 'py -3.13 report5993.py'],
                               'files_and_sha256': {f: hash_file(ROOT / f) for f in ['replay5993.py','verify5993.py','report5993.py','source-seam5993.py.txt',
                                  f'{DATE}-candidate5993.json', f'{DATE}-candidate5993-repeat.json','verified5993.json','verified5993-repeat.json']}}}
    write(NAME + '.json', report)
    write(NAME + '-workbook.json', {'coverage': coverage, 'results': [row], 'source_report': NAME + '.json'})
    print(NAME, 'trading-only realized net', net, 'residual BTC', checked['residual_btc'], 'rewards', checked['external_mining_reward'])


if __name__ == '__main__':
    main()
