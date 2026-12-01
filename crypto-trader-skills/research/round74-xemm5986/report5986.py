import json
from decimal import Decimal as D
from pathlib import Path

from verify5986 import DATE, ROOT, digest, read_json, write_json


NAME = 'nonpine-round74-hummingbot-xemm-multiple-levels-5986'
SOURCE = '3351adad0a09f6a57a202219d3e52fe794672421'
REPOSITORY = f'https://github.com/hummingbot/hummingbot/blob/{SOURCE}/'
DATASET = 'https://datasets.tardis.dev/v1/'
ARCHIVE_DATE = '2026/09/01'


def main():
    stage = read_json(DATE + '-screen5986.json')
    proof_name = 'verified5986-event-grid.json'
    proof = read_json(proof_name)
    assert digest(proof_name) == digest('verified5986-event-grid-repeat.json')
    assert len(stage['candidates']) == 1
    order = proof['maker_order']
    taker = proof['taker_order']
    base = D(proof['gross_matched_btc'])
    maker_px = D(order['average_executed_price'])
    taker_px = D(taker['average_executed_price'])
    funding = D(0)
    gross = D(proof['gross_usdt'])
    fees = D(proof['fees_usdt'])
    net = D(proof['net_usdt'])
    assert gross == base * (taker_px - maker_px)
    assert fees == base * (maker_px * D('.0008') + taker_px * D('.001'))
    assert gross - fees + funding == net
    assert (base, maker_px, taker_px, gross, fees, net) == (D('.0001'), D('77515'), D('77525.19'), D('.001019'), D('.013953719'), D('-.012934719'))
    assert proof['terminal_status'] == 'terminated' and order['is_done'] and taker['is_done']
    assert base == D(order['executed_amount_base']) == D(taker['executed_amount_base'])

    base_start = D(proof['base_inventory_before_each'])
    quote_start = D(proof['quote_inventory_before_each'])
    launch = stage['launch_first_valid_utc_second']
    seed_mark = 2 * quote_start + sum(base_start * sum(D(str(launch[k][s][0][0])) for s in (1, 2)) / 2
                                     for k in ('initial_maker_book', 'initial_taker_book'))
    row = {
        'id': 5986, 'group': 'Hummingbot XEMM spot / native event-grid alternate',
        'period': '2026-09-01 00:00:02–13:06:50 UTC', 'market': 'OKX BTC-USDT spot maker and Binance BTCUSDT spot taker',
        'quote_currency': 'USDT', 'exit': 'Authored maker completion sends the matched Binance market sell. Both orders done at next source control tick.',
        'interval': '1 s executor control. 25 ms minimum order delay plus next native Binance depth event.',
        'trades': 1, 'unsettled': 0, 'gross_wins': int(gross > 0), 'fee_wins': int(gross - fees > 0), 'net_wins': int(net > 0),
        'gross': float(gross), 'fees': float(fees), 'after_fees': float(gross - fees), 'net': float(net),
        'execution': 0, 'funding': float(funding), 'gross_dd': float(max(0, -gross)),
        'fee_dd': float(max(0, fees - gross)), 'net_dd': float(max(0, -net)), 'net_dd_pct': float(max(0, -net) / seed_mark),
        'realized_gross': float(gross), 'realized_after_fees': float(gross - fees), 'realized_net': float(net),
    }
    coverage = [[5986, 'Tested · BTC spot XEMM event-grid paired close',
                 'Unchanged Hummingbot controller decisions and executor method replay for one full OKX passive BTC buy and Binance market hedge. '
                 'Signed maker through-print, matched native sequence and Binance depth confirm the bounded event-grid model. '
                 'The published MEXC/Binance PEPE-USDT default and exact between-event private execution remain unverified.']]
    prior_dates = {}
    for f in ['2025-05-01-screen5986.json', '2026-09-01-screen5986.json', '2026-10-01-screen5986.json', 'screen5986.json']:
        sample = read_json(f)
        prior_dates[sample['date']] = {'count': len(sample.get('candidates', [])), 'screen_counts': sample['counts'], 'orders': sample['orders_in_scope']}
    assert sum(x['count'] for x in prior_dates.values()) == 1

    lanes = {'okx-book': ('okex/book_snapshot_5', 'BTC-USDT'), 'okx-trades': ('okex/trades', 'BTC-USDT'),
             'binance-book': ('binance/book_snapshot_5', 'BTCUSDT'), 'binance-trades': ('binance/trades', 'BTCUSDT'),
             'binance-quotes': ('binance/quotes', 'BTCUSDT')}
    archives = {k: {'file': f'{DATE}-{k}.csv.gz', 'sha256': digest(f'{DATE}-{k}.csv.gz'),
                    'url': f'{DATASET}{venue}/{ARCHIVE_DATE}/{instrument}.csv.gz'} for k, (venue, instrument) in lanes.items()}
    archives['native-binance-depth-and-bookTicker'] = {
        'file': 'native-binance-quote786.jsonl.gz', 'sha256': digest('native-binance-quote786.jsonl.gz'),
        'url': 'https://api.tardis.dev/v1/data-feeds/binance?from=2026-09-01&offset=786&sliceSize=10&filters=%5B%7B%22channel%22%3A%22bookTicker%22%2C%22symbols%22%3A%5B%22btcusdt%22%5D%7D%2C%7B%22channel%22%3A%22depth%22%2C%22symbols%22%3A%5B%22btcusdt%22%5D%7D%5D',
        'request_header': 'Accept-Encoding: gzip',
    }
    settings = {
        'actual_pinned_defaults': stage['published_defaults'], 'actual_inherited_quote_budget': '100',
        'parameters_varied': {'maker_connector': ['mexc', 'okx'], 'maker_trading_pair': ['PEPE-USDT', 'BTC-USDT'],
                              'taker_trading_pair': ['PEPE-USDT', 'BTC-USDT'], 'total_amount_quote': ['100', proof['budget_quote']]},
        'why_budget_varied': 'Budget is set from the first valid public OKX midpoint times 12 times 0.000100001 BTC. The tiny pre-quantization cushion floors to the same common BTC lot on each venue, and the other configured amounts scale as before. The budget was bound from startup depth, not a future fill or P&L.',
        'source_intervals': 'The executor class and orchestrator default to one second update time. The six first actions retain all three published targets, proportional weights, and min/max offsets on each side.',
    }
    risk = {
        'actual_mode': 'Offline cash spot in inventory-in-both-venues model. Simulated seed 0.01 BTC and 1,000 USDT on each, enough for the six order submissions and hedge. No margin, borrowing, funding, transfer, or actual order.',
        'assumptions': 'The immutable executor class and controller action methods are bound to explicit offline connector/event test doubles. Only the selected executor is replayed using native callbacks; the six-level candidate search checks both sides and all risk offsets throughout. Market data service and exchange app links were read-only.',
        'maker_witness': 'The maker order rested at 77,515 starting 08:29:41.025 UTC, with its exact quantized 0.0001 BTC and no modeled cancellation through the witness. Public OKX sell-aggressor trade 1051852594 at 77,514.90 for 0.01001315 BTC strictly penetrated the resting price. Through-print quantity is over 100× modeled size. An equal-price touch would leave queue priority unresolved.',
        'maker_feed_limit': 'The provider raw OKX spot catalogue rejected price-limit as an unsupported archived spot channel. The buy limit is below the published best ask and within the modeled public tick/minimum-lot rules. Exact historical account acceptance and exact queue position were unavailable.',
        'taker_witness': 'Binance spends 25 ms minimum dispatch time from receipt of the OKX completion witness, then fills at the first next exchange-native depth event within 150 ms. The actual additional event-grid delay was 18.763 ms and top displayed depth was 0.57164 BTC at 77,525.19. Native bookTicker and depth sequence agree. All relevant later delivery timestamps are kept distinct from venue event timestamps. No subsequent data are used to create or reprice the maker order.',
        'previous_model_rejected': 'A capture-receipt snapshot held an optimistic 77,650 Binance bid, while the venue-native book and 806 pre-eligibility sell prints below the preceding native depth bid demonstrate stale displayed liquidity. The prior receipt-only estimate is not an accepted score. Exact results at the instant within the 100 ms batch cannot be established.',
        'fees': 'Use pinned Hummingbot connector fee defaults of 8 bps OKX maker and 10 bps Binance taker. Economic net marks the 0.00000008 BTC acquired-asset maker fee to its fill value, and subtracts the Binance USDT fee. Equal gross 0.0001 BTC fills relocate base inventory and leave no gross trade exposure. Fee asset debit reduces the initial matched aggregate base by 0.00000008 BTC.',
        'drawdown': 'Report closed paired execution equity only at the configured fees. Percentage uses the two preseeded wallets at launch mids. Capital mark-to-market over the holding period is outside this measure.',
        'native_metric_caveat': 'The source P&L method agrees for this maker BUY. It always subtracts maker notional from taker notional, so any future maker SELL must be reconciled independently for correct signed economic P&L.',
    }

    ref = {
        'controller': REPOSITORY + 'controllers/generic/xemm_multiple_levels.py',
        'executor': REPOSITORY + 'hummingbot/strategy_v2/executors/xemm_executor/xemm_executor.py',
        'controller_base': REPOSITORY + 'hummingbot/strategy_v2/controllers/controller_base.py',
        'executor_orchestrator': REPOSITORY + 'hummingbot/strategy_v2/executors/executor_orchestrator.py',
        'okx_connector': REPOSITORY + 'hummingbot/connector/exchange/okx/okx_exchange.py',
        'binance_connector': REPOSITORY + 'hummingbot/connector/exchange/binance/binance_exchange.py',
        'okx_public_product': 'https://my.okx.com/api/v5/public/instruments?instType=SPOT&instId=BTC-USDT',
        'binance_public_product': 'https://api.binance.com/api/v3/exchangeInfo?symbol=BTCUSDT',
        'okx_price_caps': 'https://www.okx.com/en-gb/help/iii-price-limit-rules',
        'binance_capture': 'https://docs.tardis.dev/historical-data-details/binance',
        'okx_capture': 'https://docs.tardis.dev/historical-data-details/okex',
    }
    artifacts = ['screen5986.py', 'venue_execution5986.py', 'verify5986.py', 'report5986.py', 'venue_execution5986.json',
                 proof_name, 'verified5986-event-grid-repeat.json', 'okx-rules-alt.json', 'binance-rules-alt.json', 'cap-response.json',
                 '2025-05-01-screen5986.json', '2026-09-01-screen5986.json', '2026-10-01-screen5986.json', 'screen5986.json']
    report = {
        'schema': 'nonpine-verified-native-evidence-v1', 'source_commit': SOURCE, 'coverage': coverage, 'results': [row],
        'pinned_source_sha256': proof['pin_hashes'], 'settings': settings, 'scope_and_limits': risk, 'archive_references': archives,
        'market_screening': prior_dates, 'execution_witness': proof['native_venue_execution'], 'launch_marked_wallet_usdt': str(seed_mark),
        'gross_matched_btc': str(base), 'maker_trade_witness': proof['maker_trade_witness'], 'references': ref,
        'reproducibility': {'commands': ['py screen5986.py 2026-09-01', 'py venue_execution5986.py',
                              'py verify5986.py verified5986-event-grid.json', 'py verify5986.py verified5986-event-grid-repeat.json', 'py report5986.py'],
                            'repeat_replay_same_sha256': digest(proof_name), 'files_and_hashes': {name: digest(name) for name in artifacts}},
    }
    write_json(NAME + '.json', report)
    write_json(NAME + '-workbook.json', {'coverage': coverage, 'results': [row], 'source_report': NAME + '.json'})
    print(f'Validated and wrote {NAME}.json and workbook companion.')


if __name__ == '__main__':
    main()
