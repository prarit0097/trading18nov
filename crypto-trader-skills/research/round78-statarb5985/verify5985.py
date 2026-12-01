import csv
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
DATE = '2026-09-01'
PIN = '3351adad0a09f6a57a202219d3e52fe794672421'
SEAL = 'nonpine-round78-hummingbot-stat-arb-5985-bar-clock'
US = 1_000_000
MAKER_FEE = D('0.0002')
SYMBOLS = ('BTCUSDT', 'ETHUSDT')


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


def save(name, content):
    payload = json.dumps(content, indent=2, default=str, ensure_ascii=True) + '\n'
    (ROOT / name).write_text(payload, encoding='utf-8')


def digest(path):
    with path.open('rb') as stream:
        result = sha256()
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(data)
        return result.hexdigest()


def recorded_rows(path):
    with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as member:
        yield from csv.DictReader(line.decode('ascii') for line in member)


def verified_archive(symbol, kind, period=DATE):
    filename = f'{symbol}-{kind}-{period}.zip'
    path = ROOT / filename
    hash_value = digest(path)
    assert hash_value == (ROOT / f'{filename}.CHECKSUM').read_text().split()[0]
    frequency = 'monthly' if kind == 'fundingRate' else 'daily'
    return path, {'sha256': hash_value, 'size_bytes': path.stat().st_size,
                  'url': f'https://data.binance.vision/data/futures/um/{frequency}/{kind}/{symbol}/{filename}'}


def check_prints(fills, symbol, path):
    unique = {f['public_print'][5]: f['public_print'] for f in fills if f['pair'].replace('-', '') == symbol}
    assert len(unique) > 0
    remaining = set(unique)
    result = {}
    for packet in recorded_rows(path):
        left = int(packet['first_trade_id'])
        right = int(packet['last_trade_id'])
        for native_id in set(n for n in remaining if left <= n <= right):
            local_us, exchange_us, aggressor, price, quantity, _ = unique[native_id]
            assert 0 <= local_us - exchange_us < 3 * US
            assert abs(int(packet['transact_time']) * 1000 - exchange_us) <= 100_000
            assert D(packet['price']) == D(price)
            assert (packet['is_buyer_maker'].lower() == 'true') == (aggressor == 'sell')
            assert D(packet['quantity']) >= D(quantity)
            result[f'{symbol}/{native_id}'] = packet
            remaining.remove(native_id)
        if not remaining:
            break
    assert not remaining

    used = Counter()
    for fill in (f for f in fills if f['pair'].replace('-', '') == symbol):
        packet = result[f"{symbol}/{fill['public_print'][5]}"]
        used[packet['agg_trade_id']] += D(fill['qty'])
        assert used[packet['agg_trade_id']] <= D(packet['quantity'])
    return result


def check_execution(run):
    orders = {row['id']: row for row in run['orders']}
    fills = run['fills']
    assert len(orders) == 4 and len(fills) == 7
    assert set(orders) == {fill['order'] for fill in fills}
    assert len({(fill['pair'],fill['public_print'][5]) for fill in fills}) == len(fills)
    assert sorted(fill['public_print'][0] for fill in fills) == [fill['public_print'][0] for fill in fills]
    assert run['terminal']['status'] == 'Paired venue-model positions flat'
    assert all(D(q) == 0 for q in run['matched_instrument_positions'].values())
    assert run['connector_mode_calls'] == ['HEDGE', 'HEDGE']
    assert run['connector_leverage_calls'] == [['BTC-USDT', 20], ['ETH-USDT', 20]]
    legs = {}
    for order in orders.values():
        group = legs.setdefault(order['pair'], {})
        assert order['position_action'] not in group
        group[order['position_action']] = order
        received, bid, ask, _, _ = order['receipt_bbo']
        side = order['side']
        price = D(order['price'])
        assert order['type'] == 'admitted' and order['modeled_ack_us'] - order['requested_us'] == 250_000
        assert received <= order['modeled_ack_us'] and order['modeled_ack_us'] - received < 3 * US
        assert price < D(ask) if side == 'BUY' else price > D(bid)
        matching = [fill for fill in fills if fill['order'] == order['id']]
        assert sum(D(fill['qty']) for fill in matching) == D(order['quantity'])
        for fill in matching:
            receipt_us, exchange_us, aggressor, print_price, print_qty, _ = fill['public_print']
            assert fill['side'] == side and D(fill['price']) == price
            assert fill['position_action'] == order['position_action']
            assert receipt_us > order['modeled_ack_us'] and exchange_us > order['modeled_ack_us']
            assert aggressor == ('sell' if side == 'BUY' else 'buy')
            assert D(print_price) < price if side == 'BUY' else D(print_price) > price
            assert 0 < D(fill['qty']) <= D(print_qty)
    ledger = []
    for pair, orders_by_action in legs.items():
        opening, closing = orders_by_action['OPEN'], orders_by_action['CLOSE']
        quantity = D(opening['quantity'])
        assert quantity == D(closing['quantity']) and opening['side'] != closing['side']
        assert max(f['public_print'][0] for f in fills if f['order'] == opening['id']) < closing['requested_us']
        a, b = D(opening['price']), D(closing['price'])
        gross = quantity * (b - a) * (1 if opening['side'] == 'BUY' else -1)
        fees = MAKER_FEE * quantity * (a + b)
        ledger.append({'market': pair, 'side': opening['side'], 'quantity': quantity, 'entry': a,
                       'exit': b, 'gross_usdt': gross, 'maker_fees_usdt': fees, 'funding_usdt': D(0),
                       'net_usdt': gross - fees})
    return fills, ledger


def utc(sec):
    return datetime.fromtimestamp(sec, timezone.utc).isoformat()


def main():
    sep = read_json(f'{DATE}-screen5985.json')
    nov = read_json('screen5985.json')
    runtime_default = read_json('source-action5985.json')
    runtime_alternate = read_json('bar-action5985.json')
    assert runtime_alternate == read_json('bar-action5985-repeat.json')
    assert runtime_default['controller_interval_seconds'] == 1
    assert runtime_alternate['controller_interval_seconds'] == 60
    assert runtime_alternate['position_executor_interval_seconds'] == runtime_default['position_executor_interval_seconds'] == 1
    assert runtime_alternate['fixed_params'] == runtime_default['fixed_params'] == sep['params']
    assert sep['probes'] == 174 and nov['probes'] == 102
    assert len(nov['all_candidates']) == 0 and len(sep['all_candidates']) == 3
    assert sum(x['count'] for x in sep['count_matrix_exp']) == 174
    assert sum(x['count'] for x in nov['count_matrix_exp']) == 102
    state = 'Paired venue-model positions flat'
    sets = [runtime_default['candidate_results'], runtime_alternate['candidate_results']]
    assert all([r['candidate'] for r in rows] == sep['all_candidates'] for rows in sets)
    assert not any((row['terminal'] or {}).get('status') == state for row in sets[0])
    settled = [row for row in sets[1] if (row['terminal'] or {}).get('status') == state]
    assert len(settled) == 1
    trade = settled[0]
    started = trade['candidate']['timestamp']
    closed = trade['terminal']['time']
    assert started == 1_788_270_300 and closed - started == 39
    fills, legs = check_execution(trade)
    inputs, prints, funding = {}, {}, {}
    for symbol in SYMBOLS:
        path, metadata = verified_archive(symbol, '1m')
        inputs[path.name] = metadata
        path, metadata = verified_archive(symbol, 'aggTrades')
        inputs[path.name] = metadata
        prints.update(check_prints(fills, symbol, path))
        path, metadata = verified_archive(symbol, 'fundingRate', '2026-09')
        inputs[path.name] = metadata
        last = following = None
        for row in recorded_rows(path):
            seconds = int(row['calc_time']) / 1000
            assert not started <= seconds <= closed
            if seconds < started:
                last = row
            elif following is None:
                following = row
        assert last is not None and following is not None
        funding[symbol] = {'previous_event': last, 'next_event': following, 'total_applied': '0'}
        for kind in ('quotes', 'trades'):
            sample = ROOT / f'{DATE}-{symbol}-{kind}.csv.gz'
            inputs[sample.name] = {'sha256': digest(sample), 'size_bytes': sample.stat().st_size,
                                   'url': f'https://datasets.tardis.dev/v1/binance-futures/{kind}/2026/09/01/{symbol}.csv.gz'}
    gross = sum(x['gross_usdt'] for x in legs)
    fees = sum(x['maker_fees_usdt'] for x in legs)
    assert (gross, fees) == (D('0.1248'), D('0.062401952'))
    net = gross - fees
    test_scope = {'date': DATE, 'starting_signal': utc(started), 'fully_settled': utc(closed),
                  'closed_cohorts': 1, 'gross': gross, 'fees': fees, 'after_fees': net, 'net': net,
                  'funding': D(0), 'execution': D(0), 'closed_equity_max_drawdown_usdt': D(0),
                  'assumed_maker_fee_rate': MAKER_FEE, 'legs': legs}
    files = ['screen5985.py','replay5985.py','verify5985.py','screen5985.json',f'{DATE}-screen5985.json',
             'source-action5985.json','bar-action5985.json','replay-slices5985.json']
    report = {
        'id': 5985, 'status': 'Tested within one alternate closed BTC and ETH perpetual maker cohort',
        'upstream_commit': PIN,
        'source_links': {
            'controller': f'https://github.com/hummingbot/hummingbot/blob/{PIN}/controllers/generic/stat_arb.py',
            'controller_update_api': f'https://github.com/hummingbot/hummingbot/blob/{PIN}/hummingbot/strategy_v2/controllers/controller_base.py',
            'position_executor': f'https://github.com/hummingbot/hummingbot/blob/{PIN}/hummingbot/strategy_v2/executors/position_executor/position_executor.py',
            'first_party_market_archive': 'https://github.com/binance/binance-public-data',
            'parallel_public_binance_feed': 'https://docs.tardis.dev/historical-data-details/binance-futures',
            'fee_assumption': 'https://www.binance.com/en-AU/support/faq/detail/360033544231',
        },
        'previous_evidence': {
            'round68': 'Published default SOL/POPCAT versus alternate BTC/ETH configuration. The default 10 USDT size cannot satisfy BTC/ETH admission in sampled venue rules.',
            'round71': 'The November 1 valid stake allowed one isolated paired entry but no paired maker closure within the original 10-second refresh and 30-second hold. HEDGE source has a separate unmatched hold-to-OrderExecutor reconciliation path.',
        },
        'tested_settings': sep['params'], 'source_parameter_differences': {
            'market_pair': 'BTC and ETH Binance USD-M perpetuals replacing SOL and POPCAT',
            'venue_admission': '79 USDT each; determined by pinned October 31 public perpetual rules and first eligible September closed-bar cutoff. Same-date private admission remains unverified.',
            'refresh_seconds': {'source_default': 10, 'replay': 30},
            'hold_seconds': {'source_default': 30, 'replay': 120},
            'controller_api_clock_seconds': {'source_default': 1, 'replay': 60,
                                             'reason': 'Align action arbitration with the unchanged one-minute candle feature.'},
            'position_executor_clock_seconds': 1, 'order_and_cancel_receipt_delay_ms': 250,
        },
        'selection': {
            'rule': 'Screen chronologically for complete signed printed capacity on both legs, then test every screen candidate in timestamp order through the full source arbitration. Use the first causally complete four-order cycle, independent of fee P&L. Minute probes start flat and overlap, so denominators describe probes rather than unique executed strategy trades.',
            'november_1': {'signal_probes': nov['probes'], 'counts': nov['count_matrix_exp'],
                           'paired_capacity_candidates': 0},
            'september_1': {'signal_probes': sep['probes'], 'counts': sep['count_matrix_exp'],
                            'paired_capacity_candidates': 3, 'venue_admission_sizing': sep['sizing']},
            'all_source_candidate_runs': {'default_1s': sets[0], 'alternate_60s': sets[1]},
        },
        'settled_scope': test_scope, 'matched_native_aggregate_trade_packets': prints,
        'venue_funding_receipts': funding, 'archive_inputs': inputs,
        'input_code_and_receipt_sha256': {name: digest(ROOT / name) for name in files},
        'limitations': [
            'A selected single closed cohort, with one win in one tested cohort. Win rate, overall returns, and drawdown for an always-running portfolio or for the published defaults are unmeasured.',
            'Only a closed-equity drawdown is measured. No marked-to-market drawdown, liquidation, queue rank reconstruction, private maker fee tier, or paper/live execution attestations are available.',
            'Post-only BBO at the modeled receipt and contemporaneous strict through-limit, correctly signed public print capacity witness the hypothetical fills at their configured limits. The counterfactual order queue is still modeled.',
            'The source-defined market/position-hold close path is outside the scored cohort. The previously replicated HEDGE hold-to-OrderExecutor discrepancy remains.',
            'The published minimum and the causal 1-second-controller comparison are preserved in prior evidence and candidate disposition. There is no tested strategy qualification.',
        ],
    }
    save(f'{SEAL}.json', report)
    workbook = {'coverage': [[5985, 'Tested · one source-executed paired maker roundtrip',
                             'On Binance BTC/ETH USD-M historical data the fixed alternate with a one-minute controller action clock completes one paired hedge within 39 seconds. Exact published strategy defaults and continuous portfolio performance remain unmeasured.']],
                'results': [{'id': 5985, 'group': 'Hummingbot V2 stat_arb / BTC–ETH maker alternate',
                             'market': 'Binance BTC-USDT and ETH-USDT USD-M perpetuals', 'quote_currency': 'USDT',
                             'period': '2026-09-01 13:45:00–13:45:39 UTC',
                             'exit': 'Native PositionExecutor maker take-profit on each HEDGE leg. Both venue-model positions flat.',
                             'interval': '1m candles, 60s controller actions, 1s position controls, 250ms order receipt',
                             'trades': 1, 'unsettled': 0, 'gross_wins': 1, 'fee_wins': 1, 'net_wins': 1,
                             'gross': float(gross), 'fees': float(fees), 'after_fees': float(net), 'net': float(net),
                             'execution': 0, 'funding': 0, 'gross_dd': 0, 'fee_dd': 0, 'net_dd': 0, 'net_dd_pct': 0,
                             'realized_gross': float(gross), 'realized_after_fees': float(net), 'realized_net': float(net)}],
                'source_report': f'{SEAL}.json'}
    save(f'{SEAL}-workbook.json', workbook)
    print(f'#5985 verified {len(fills)} partial fills and {len(prints)} native packet matches, {len(inputs)} pinned archive inputs')
    print(f'Closed 1 cohort, gross {gross}, fees {fees}, funding 0, net {net} USDT')


if __name__ == '__main__':
    main()
