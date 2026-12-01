import json
from datetime import datetime, timezone
from decimal import Decimal as D

from replay5992 import ROOT, TAPES, hash_file


ROLL = 'nonpine-round75-hummingbot-xemm-v1-5992'
REVISION = '3351adad0a09f6a57a202219d3e52fe794672421'
REPO = f'https://github.com/hummingbot/hummingbot/blob/{REVISION}/'


def read_json(path):
    return json.loads(path.read_bytes())


def utc(t):
    return datetime.fromtimestamp(t / 1_000_000, timezone.utc).isoformat(timespec='milliseconds')


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=False) + '\n', encoding='utf-8')


def main():
    scouts = [read_json(s) for s in sorted(ROOT.glob('*-screen5992.json'))]
    assert len(scouts) == 6
    assert {(x['date'], x['threshold_percent']) for x in scouts} == {(d, x) for d in ('2026-09-01', '2026-10-01', '2026-11-01') for x in ('0.25', '0.50')}
    report = {
        'schema': 'nonpine-verified-native-evidence-v1', 'source_revision': REVISION,
        'sources': {name: {'url': REPO + prefix, 'sha256': hash_file(ROOT / name)}
                    for name, prefix in {
            'start.py': 'hummingbot/strategy/cross_exchange_market_making/start.py',
            'cross_exchange_market_making.py': 'hummingbot/strategy/cross_exchange_market_making/cross_exchange_market_making.py',
            'config.py': 'hummingbot/strategy/cross_exchange_market_making/cross_exchange_market_making_config_map_pydantic.py',
            'order_book.pyx': 'hummingbot/core/data_type/order_book.pyx',
            'test_strategy.py': 'test/hummingbot/strategy/cross_exchange_market_making/test_cross_exchange_market_making.py',
            'trading_config_base.py': 'hummingbot/client/config/strategy_config_data_types.py',
        }.items()},
        'required_fields': {
            'maker_market': 'Required by base maker/taker configure schema.', 'taker_market': 'Required by strategy configure schema.',
            'maker_market_trading_pair': 'Required by base maker/taker configure schema.', 'taker_market_trading_pair': 'Required by base maker/taker configure schema.',
            'min_profitability': 'Required. Original pinned unit test explicitly uses 0.5 to mean 0.50 percent.',
            'order_amount': 'Required. A positive amount overrides portfolio-derived sizing. An explicit 0 uses the configured ratio.',
        },
        'preserved_switches': {'refresh_mode': 'active', 'adjust_order_enabled': True, 'anti_hysteresis_duration_seconds': 60,
                               'top_depth_tolerance': 0, 'order_size_taker_balance_factor_percent': 99.5,
                               'order_size_taker_volume_factor_percent': 25, 'order_size_portfolio_ratio_limit_percent': 16.67,
                               'slippage_buffer_percent': 5, 'conversion_rate_mode': 'oracle with fixed unity for identical CEX assets'},
        'experiment': {
            'instrument': 'OKX BTC-USDT spot for passive maker and Binance BTCUSDT spot for hedge.',
            'order_amount_btc': 0.0001, 'balances_each': {'BTC': 0.001, 'USDT': 100},
            'required_thresholds_percent': ['0.50', '0.25'],
            'candidate_selection': 'First start with both books available each day, one-second control, unchanged sizing and refresh. 0.50 percent is sourced from the upstream unit test. 0.25 percent is the sole alternate, set as 18 bps modeled CEX fees plus 7 bps gross buffer. Neither a closed P&L nor future trade outcomes are used to choose the threshold.',
            'hold_and_cancel': 'One live bid and one live ask. Original control recalculates gross hedge profitability. It also checks balances and uses sampled maker top quotes and a 60 s anti-hysteresis timer for drift. The CEX keep/cancel profitability price test does not subtract both trading commissions.',
            'fill_model': 'A strict opposite-aggressor print through an active post-only maker order of sufficient quantity is required. Maker rejection and cancellation are modeled from recorded depth and fixed 25 ms send delays. Equal-price queue/touch effects remain unverified. The first native Binance top-five event after the minimum order delay supplies the bounded hedge event. The replay uses an independently confirmed limit-compatible level with enough quantity, within another 150 ms.',
            'v1_difference': 'A maker fill callback, which may be partial, starts a tracked hedge LIMIT sized from unhedged fill records and current venue balances. Failed/canceled/expired taker orders can retry. V2 XEMM multiple-level MARKET hedge and multi-executor controls are a different implementation.',
            'execution_context': 'AST-loaded immutable decision, placement and callback methods use offline venue/calendar/ledger drivers. No production or demo account calls. The author default active mode is executed. The supplied BTC configuration and balances define an alternate historical fixture.',
        },
        'replay_scripts_sha256': {f: hash_file(ROOT / f) for f in ('replay5992.py', 'settlement5992.py', 'verify_closure5992.py', 'report5992.py')},
        'scope_results': [],
    }
    for rec in scouts:
        date, threshold = rec['date'], rec['threshold_percent']
        path = ROOT / f'{date}-{threshold}-screen5992.json'
        prefix = '' if date == '2026-11-01' else date + '-'
        spec = [('okx-book', 'okex', 'book_snapshot_5', 'BTC-USDT', TAPES / (prefix + 'okx-book.csv.gz')),
                ('okx-trades', 'okex', 'trades', 'BTC-USDT', TAPES / (prefix + 'okx-trades.csv.gz')),
                ('binance-book', 'binance', 'book_snapshot_' + str(rec.get('taker_book_levels', 5)), 'BTCUSDT',
                 ROOT / f'{date}-binance-book25.csv.gz' if rec.get('taker_book_levels', 5) == 25 else TAPES / (prefix + 'binance-book.csv.gz'))]
        span = {'date': date, 'threshold_percent': threshold, 'source_control': [utc(rec['launched_us']), utc(rec['last_full_tick_us'])],
                'counts': rec['counts'], 'orders': rec['orders'], 'cancellations': rec['cancellations'], 'post_only_rejections': rec['post_only_rejections'],
                'candidate_observed': bool(rec['case']), 'output_sha256': hash_file(path), 'archive_provenance': {key: {
                    'sha256': hash_file(file), 'file': file.name,
                    'url': f'https://datasets.tardis.dev/v1/{ex}/{kind}/{date.replace("-", "/")}/{pair}.csv.gz',
                } for key, ex, kind, pair, file in spec}}
        report['scope_results'].append(span)

    executions = sorted(ROOT.glob('*-settlement5992.json'))
    if executions:
        expected = read_json(executions[0])
        screen = read_json(ROOT / expected['candidate'])
        if not (ROOT / 'verified-closure5992.json').exists():
            raise ValueError('Settlement must be delivered after original completion callback is proven')
        closure = read_json(ROOT / 'verified-closure5992.json')
        replay_hash = hash_file(ROOT / 'verified-closure5992.json')
        assert replay_hash == hash_file(ROOT / 'verified-closure5992-repeat.json')
        assert closure['scored_case'] == expected['candidate'] and closure['settlement_verified']
        gross, fees, net = (D(expected[key]) for key in ('gross_usdt', 'fees_usdt', 'net_usdt'))
        assert gross - fees == net
        starting = D(200) + D('.002') * D(expected['maker_price'])
        row = {'id': 5992, 'group': 'Hummingbot v1 XEMM / BTC liquidity and LIMIT hedge alternate',
               'market': 'OKX BTC-USDT spot maker + Binance BTCUSDT spot taker', 'quote_currency': 'USDT',
               'period': utc(screen['launched_us']) + ' to ' + utc(expected['archived_binance_fill_event_us']),
               'exit': 'Maker through-print triggers original V1 capped LIMIT, and original completion callback clears the paired hedge.',
               'interval': '1s source control, 25ms model submit plus bounded native event grid', 'trades': 1, 'unsettled': 0,
               'gross_wins': int(gross > 0), 'fee_wins': int(net > 0), 'net_wins': int(net > 0), 'gross': float(gross), 'fees': float(fees),
               'after_fees': float(net), 'net': float(net), 'execution': 0, 'funding': 0, 'gross_dd': float(max(0,-gross)),
               'fee_dd': float(max(0,-net)), 'net_dd': float(max(0,-net)), 'net_dd_pct': float(max(0,-net) / starting),
               'realized_gross': float(gross), 'realized_after_fees': float(net), 'realized_net': float(net)}
        coverage = [[5992, 'Tested · V1 BTC spot post-only and buffered LIMIT close',
                     'Pinned v1 controls with source-supported BTC spot fixture, model queue-through and event-grid execution. '
                     'The original LIMIT hedge and completion callback settle one verified paired economic cohort. No original deployment attested.']]
        report.update(coverage=coverage, results=[row], exact_scope_settlement=expected, source_closure=closure,
                      repeat_binary_equal_sha256=replay_hash,
                      execution_boundaries={
                          'native_maker_trade': 'Raw spot trade 1051852084 aggregated two same-taker same-price fills at 77,544.40 and 0.00012726 BTC combined. It covers the whole hypothetical maker 0.0001 BTC at a better price, so no earlier separately confirmed partial fill is inferred from the same native publication. One modeled fill callback dispatches one hedge.',
                          'native_binance_price': 'The first venue top-five event is sent after the simulated minimum 25 ms. The raw delta confirms 1.24068 BTC at 77,564.82 still present within the published reconstructed top five. The higher normalized top bid 77,565.04 has exactly the required size but is unconfirmed in the same raw price-change range. The report consistently uses the lower evidenced price for gross.',
                          'bounded_result': 'One settled trade cohort. The strategy would continue and its still-open opposite maker order has no observed fill by the boundary. This case says nothing about an actual original deployment, queue rank, or private sub-batch fill timing.',
                          'fees_basis': '8 bps at OKX maker and 10 bps at Binance taker from the pinned connector defaults. Equal gross BTC quantities settle across preseeded venues. The modeled maker fee reduces base by 0.00000008 BTC and is valued at that fill. Closed-equity drawdown isolates the settled hedge from changes in preseeded BTC wallet market value.',
                      },
                      primary_references={
                          'upstream_v1_config': 'https://hummingbot.org/strategies/v1-strategies/cross-exchange-market-making/',
                          'exchange_matched_trade_aggregation': 'https://www.okx.com/docs-v5/en/#order-book-trading-market-data-ws-trades-channel',
                          'venue_native_depth': 'https://docs.tardis.dev/historical-data-details/binance',
                          'raw_okx_capture': 'https://api.tardis.dev/v1/data-feeds/okex?from=2026-09-01&offset=786&sliceSize=10&filters=%5B%7B%22channel%22%3A%22trades%22%2C%22symbols%22%3A%5B%22BTC-USDT%22%5D%7D%5D',
                          'exchange_okx_instrument': 'https://my.okx.com/api/v5/public/instruments?instType=SPOT&instId=BTC-USDT',
                          'exchange_binance_instrument': 'https://api.binance.com/api/v3/exchangeInfo?symbol=BTCUSDT',
                          'okx_fees': REPO + 'hummingbot/connector/exchange/okx/okx_utils.py',
                          'binance_fees': REPO + 'hummingbot/connector/exchange/binance/binance_utils.py',
                      })
        write_json(ROOT / (ROLL + '-workbook.json'), {'coverage': coverage, 'results': [row], 'source_report': ROLL + '.json'})
    else:
        coverage = [[5992, 'Pending · signed maker and buffered LIMIT hedge closure',
                     'Original V1 fee-independent profitability, inventory and active refresh methods ran against three dated spot BTC venue pairs '
                     'at the 0.50% author test threshold and a separate documented 0.25% alternate. No verifiable complete matched pair. '
                     'Tick-addressed alternative data with a valid maker through-print before cancel and a full genuine buffered LIMIT hedge is needed.']]
        report.update(coverage=coverage, results=[], outcome='Unmeasured win rate, gross or net profit and drawdown without a verified complete pair')
    write_json(ROOT / (ROLL + '.json'), report)
    print('Wrote', ROLL, ', results', len(report['results']), ', candidate dates', [r['date'] for r in scouts if r['case']])


if __name__ == '__main__':
    main()
