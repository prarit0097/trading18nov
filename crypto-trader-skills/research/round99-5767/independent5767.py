from argparse import ArgumentParser
import ast
from bisect import bisect_left
import csv
from datetime import datetime, timezone
from decimal import Decimal as D
import gzip
from hashlib import md5, sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

PIN = 'd11c115ad0f3f73b210c2882bdd87c694d5f98456b924753a68ec1bd2903f8a1'
WITNESSES = {'2024-09-01', '2025-09-01', '2026-06-01'}


def digest(raw):
    return sha256(raw).hexdigest()


def read_tape(folder, symbol, day, receipt):
    name = f'{symbol}-trades-{day}.zip'
    raw = (folder / name).read_bytes()
    expected_md5, expected_name = (folder / (name + '.CHECKSUM')).read_text(encoding='ascii').split()
    assert expected_name == name and md5(raw).hexdigest() == expected_md5 == receipt['published_md5']
    assert digest(raw) == receipt['sha256']
    with ZipFile(io.BytesIO(raw)) as archive, archive.open(name.replace('.zip', '.csv')) as file:
        ticks = [(int(r['trade_time']), D(r['price'])) for r in csv.DictReader(io.TextIOWrapper(file, encoding='utf-8-sig'))]
    times = [t for t, _ in ticks]
    assert times == sorted(times) and len(ticks) == receipt['rows']
    return ticks, times


def pinned_calls(source):
    fence = chr(96) * 3
    module = ast.parse(source.decode().replace('\r\n', '\n').split(fence + ' python\n', 1)[1].split('\n' + fence, 1)[0])
    loop, = [node for node in ast.walk(module) if isinstance(node, ast.While)]
    assert ast.unparse(loop.body[-1]) == 'time.sleep(60)'
    branch, = [node for node in loop.body if isinstance(node, ast.If)]
    calls = []
    for condition in ('position_a_qty == position_b_qty == 0 and new_spread < hf.spread_mean - hf.num_param',
                      'position_a_qty == position_b_qty == 0 and new_spread > hf.spread_mean + hf.num_param',
                      'position_a_qty > 0 and position_b_qty < 0 and new_spread > hf.spread_mean',
                      'position_a_qty < 0 and position_b_qty > 0 and new_spread < hf.spread_mean'):
        assert ast.dump(branch.test) == ast.dump(ast.parse(condition, mode='eval').body)
        assignments = [statement.value for statement in branch.body if isinstance(statement, ast.Assign)]
        assert len(assignments) == 2 and all(ast.unparse(a.func) == 'hf.trade.create_limit_order' for a in assignments)
        calls.append({'condition': condition, 'arguments': [[ast.unparse(arg) for arg in a.args] for a in assignments]})
        branch = branch.orelse[0] if branch.orelse else None
    assert [a['arguments'] for a in calls] == [
        [['hf.symbol_a', "'buy'", 'hf.leverage', 'hf.size', 'price_af + 1'],
         ['hf.symbol_b', "'sell'", 'hf.leverage', 'hf.size', 'price_bf - 1']],
        [['hf.symbol_a', "'sell'", 'hf.leverage', 'hf.size', 'price_af - 1'],
         ['hf.symbol_b', "'buy'", 'hf.leverage', 'hf.size', 'price_bf + 1']],
        [['hf.symbol_a', "'sell'", "position_a['realLeverage']", 'position_a_qty', 'price_af + 1'],
         ['hf.symbol_b', "'buy'", "position_a['realLeverage']", 'position_a_qty', 'price_bf - 1']],
        [['hf.symbol_a', "'buy'", "position_a['realLeverage']", 'position_a_qty', 'price_af - 1'],
         ['hf.symbol_b', "'sell'", "position_a['realLeverage']", 'position_a_qty', 'price_bf + 1']],
    ]
    return calls


def verify_event(event, expected):
    poll, (ta, pa), (tb, pb) = event
    assert poll == expected['poll_ms'] and [ta, tb] == expected['trade_ms']
    assert [pa, pb] == list(map(D, expected['prices'])) and pa - pb == D(expected['spread'])


def clock(case, folder):
    day, quarter = case['date'], case['quarter']
    a, b = [read_tape(folder, symbol, day, receipt) for symbol, receipt in
            zip(('BTCUSDM', quarter), case['venue_trade_receipts'], strict=True)]
    origin = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()) * 1000
    events = []
    for poll in range(origin, origin + 86_400_000, 60_000):
        i, j = (bisect_left(times, poll) - 1 for _, times in (a, b))
        if min(i, j) >= 0:
            events.append((poll, a[0][i], b[0][j]))
    spreads = [x[1][1] - x[2][1] for x in events]
    outcome = {}
    for label, threshold in [('main', D('14.999')), ('zero_threshold', D(0))]:
        expected = case[label]
        assert (len(events), events[0][0], events[-1][0]) == (expected['polls'], expected['first_poll'], expected['last_poll'])
        assert (min(spreads), max(spreads)) == (D(expected['spread_min']), D(expected['spread_max']))
        first = next(i for i, spread in enumerate(spreads) if abs(spread - 35) > threshold)
        direction = 'long' if spreads[first] < 35 else 'short'
        verify_event(events[first], expected['opening'])
        assert direction == expected['opening']['direction']
        closing = next((i for i in range(first+1, len(spreads)) if
                        (spreads[i] > 35 if direction == 'long' else spreads[i] < 35)), None)
        if closing is None:
            assert expected['closing'] is None
        else:
            verify_event(events[closing], expected['closing'])
        outcome[label] = {'first_poll_ms': events[0][0], 'open_ms': events[first][0], 'direction': direction,
                          'gate_close_ms': events[closing][0] if closing is not None else None}
    return outcome


def quote_before(path, receipt, arrival):
    assert digest(path.read_bytes()) == receipt['sha256']
    previous = None
    with gzip.open(path, 'rt', encoding='ascii', newline='') as file:
        for row in csv.DictReader(file):
            received = int(row['local_timestamp'])
            assert int(row['timestamp']) <= received
            if previous is not None:
                assert int(previous['local_timestamp']) <= received
            if received >= arrival:
                return previous, received
            previous = row
    return previous, None


def witness(folder, screen, case, run):
    event = screen['main']['opening']
    checks = []
    for i, order in enumerate(run['orders']):
        symbol = ('XBTUSDM', case['quarter'])[i]
        buy = (event['direction'] == 'long') == (i == 0)
        limit = D(event['prices'][i]) + (1 if buy else -1)
        arrival = event['poll_ms']*1000 + 100_000 + i*25_000
        assert (order['symbol'], order['side'], order['size'], D(order['limit'])) == (symbol, 'buy' if buy else 'sell', 1, limit)
        assert (order['arrival_us'], order['poll_ms'], order['ticker_print_ms']) == (arrival, event['poll_ms'], event['trade_ms'][i])
        qpath = folder / f"{case['date']}-{symbol}-quotes.csv.gz"
        quote, next_receive = quote_before(qpath, case['quote_receipts'][symbol], arrival)
        assert quote == order['quote'] and quote['exchange'] == 'kucoin-futures' and quote['symbol'] == symbol
        age = arrival - int(quote['local_timestamp'])
        assert age > 0 and (next_receive is None or next_receive >= arrival)
        opposite = 'ask' if buy else 'bid'
        price, capacity = D(quote[opposite + '_price']), D(quote[opposite + '_amount'])
        marketable = limit >= price if buy else limit <= price
        status = ('stale_order_book' if age > 5_000_000 else
                  'unverified_resting_or_partial_limit' if not marketable or capacity < 1 else 'displayed_marketable')
        checks.append({'symbol': symbol, 'side': order['side'], 'limit': str(limit), 'arrival_us': arrival,
                       'quote_received_us': int(quote['local_timestamp']), 'next_receive_us': next_receive, 'age_us': age,
                       'opposite_price': str(price), 'displayed_lots': str(capacity),
                       'marketable_at_quote': marketable, 'status': status})
    assert checks[-1]['status'] == run['stop']
    assert sum(x['status'] == 'displayed_marketable' for x in checks) == len(run['modeled_fills'])
    return {'date': case['date'], 'order_checks': checks}


def main():
    cli = ArgumentParser()
    cli.add_argument('--inputs', type=Path, required=True)
    cli.add_argument('--source', type=Path, required=True)
    cli.add_argument('--output', type=Path, default=Path(__file__).with_suffix('.json'))
    args = cli.parse_args()
    folder = args.inputs
    source = args.source.read_bytes()
    screen_raw = (folder / 'trade-clock-screen.json').read_bytes()
    replay_raw = (folder / 'quote-replay.json').read_bytes()
    screen, replay = json.loads(screen_raw), json.loads(replay_raw)
    assert digest(source) == screen['source_sha256'] == replay['source_sha256'] == PIN
    assert screen['preregistration_sha256'] == digest((folder / 'preregistration.md').read_bytes())
    assert replay['trade_screen_sha256'] == digest(screen_raw)
    calls = pinned_calls(source)
    cases = {c['date']: c for c in screen['cases']}
    assert len(cases) == 10 and len(replay['cases']) == 7
    clocks = {day: clock(case, folder) for day, case in cases.items()}
    assert {day for day in clocks if clocks[day]['main']['gate_close_ms'] is not None} == {c['date'] for c in replay['cases']}
    examples = []
    for c in replay['cases']:
        if c['date'] in WITNESSES:
            run, = [r for r in c['runs'] if r['threshold_usd'] == '14.999' and r['order_initial_delay_us'] == 100_000]
            examples.append(witness(folder, cases[c['date']], c, run))
    assert len(examples) == 3
    assert {e['order_checks'][-1]['status'] for e in examples} == {'stale_order_book', 'unverified_resting_or_partial_limit'}
    assert all(r['stop'] in {'stale_order_book', 'unverified_resting_or_partial_limit'} and len(r['modeled_fills']) <= 1
               for c in replay['cases'] for r in c['runs'])
    report = {'id': 5767, 'source_sha256': PIN, 'trade_screen_sha256': digest(screen_raw),
              'quote_replay_sha256': digest(replay_raw), 'native_branches': calls,
              'independent_trade_clocks': clocks, 'raw_quote_witnesses': examples, 'scored_results': [],
              'scope': 'Trade-clock gates use venue event times. Marketable displayed quotes supply model inputs. No authenticated fills or reached close calls in these replay attempts.'}
    raw = (json.dumps(report, indent=2) + '\n').encode()
    args.output.write_bytes(raw)
    print(args.output.name, digest(raw))


if __name__ == '__main__':
    main()

