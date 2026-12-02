"""Run FMZ #4426's original and a strictly two-access diagnostic against the pinned 16-minute quotes."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import csv
import io
import json
import sys
import time

here = Path(__file__).resolve().parent
parser = ArgumentParser(description=__doc__)
parser.add_argument('--repo', required=True, type=Path)
parser.add_argument('--data-root', required=True, type=Path)
parser.add_argument('--scratch', type=Path, default=here)
args = parser.parse_args()
research, repo, scratch = args.data_root, args.repo, args.scratch
sys.path.insert(0, str(repo / 'research/round74-hedge4426'))
sys.path.insert(0, str(repo / 'research/round119-4426'))
import verify_hedge4426 as r74
from verify_4426_first_native_order import native_window, DECISION, ROUTE

r74_data = research / 'round74/hedge4426/reproducibility'
r119_data = research / 'round119/hedge4426'
publisher = research / 'round113/hedge4426/publisher-20200810042834-0.py'
original, defaults = r74.source(r74_data)
source = publisher.read_bytes()
assert sha256(source).hexdigest() == r74.CODE_SHA
first_fill_eligible = native_window(r119_data)[3](DECISION + ROUTE, 'venue')['best_ask']
assert first_fill_eligible == [D('0.006192'), D(21352)]
tape, tape_receipt_sha, _, native_depth, _ = native_window(scratch)
assert tape['compressed_sha256'] == '9a4a99f5430eca4fe78db477680f088bce730b36c46dbf71a7a52daf6e60489f'

text = source.decode()
for side in ('buyNumber', 'sellNumber'):
    dotted = f'WinRateData[symbol].{side}'
    assert text.count(dotted) == 1
    text = text.replace(dotted, f"WinRateData[symbol]['{side}']")
assert len(text.splitlines()) == len(source.splitlines())
diagnostic = compile(text, 'publisher.py:two-counter-access-diagnostic', 'exec')

manifest_raw = (r74_data / 'archive-quotes-manifest.json').read_bytes()
assert sha256(manifest_raw).hexdigest() == r74.MANIFEST_SHA
manifest = json.loads(manifest_raw)
quotes, local_clocks = {}, {}
for symbol in r74.SYMBOLS:
    payload = (r74_data / f'{symbol}.csv').read_bytes()
    assert sha256(payload).hexdigest() == manifest[symbol]['bounded_slice_sha256']
    quotes[symbol] = list(csv.DictReader(io.StringIO(payload.decode())))
    local_clocks[symbol] = [int(row['local_timestamp']) for row in quotes[symbol]]
    assert local_clocks[symbol] == sorted(local_clocks[symbol])

class EndOfQuotes(Exception):
    pass

class Replay(r74.Runtime):
    def __init__(self, code, model, *, alias=True, virtual=False):
        super().__init__(code, defaults, virtual=virtual, alias=alias)
        self.tick = self.now + 5
        self.polls, self.orders, self.cancels, self.position_reads = [], [], [], []
        self.completed_status = 0
        self.position = D(0)
        self.original_long_remaining = D(0)
        self.fills = []
        self.model = model
        self.scope.update(json=json, _D=lambda: datetime.fromtimestamp(self.now, timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
                          GetCommand=lambda: None, SetErrorFilter=lambda _: None, LogProfit=lambda *_: None,
                          LogStatus=self.status, Sleep=self.advance)
        exchange = self.scope['exchange']
        exchange.GetAccount = self.account
        exchange.GetPosition = lambda: []
        exchange.GetRawJSON = self.position_response
        exchange.Buy = lambda *args: self.request('buy', *args)
        exchange.Sell = lambda *args: self.request('sell', *args)
        exchange.CancelOrder = self.cancel

    def allowed_import(self, name, *args, **kwargs):
        if name == 'time':
            return SimpleNamespace(time=lambda: self.now, mktime=time.mktime, strptime=time.strptime)
        if name == '_strptime':
            return __import__(name, *args, **kwargs)
        return super().allowed_import(name, *args, **kwargs)

    def account(self):
        return {'Info': {'assets': [], 'positions': [], 'totalInitialMargin': '0',
                         'totalMaintMargin': '0', 'totalMarginBalance': '1000',
                         'totalWalletBalance': '1000', 'totalUnrealizedProfit': '0'}}

    def position_response(self):
        self.position_reads.append([round(self.tick * 1000), str(self.position)])
        if not self.position:
            return '[]'
        return json.dumps([{'symbol': 'VETUSDT', 'positionSide': 'BOTH', 'entryPrice': '0.006192',
                            'positionAmt': str(self.position), 'unRealizedProfit': '0',
                            'liquidationPrice': '0', 'marginType': 'cross'}])

    def status(self, _):
        self.completed_status += 1

    def advance(self, millis):
        assert millis == 5000
        self.now += millis / 1000
        self.tick = self.now
        if round(self.now * 1_000_000) > r74.END_US:
            raise EndOfQuotes()

    def start(self):
        self.init()
        self.now = self.tick
        try:
            self.call('main')
        except EndOfQuotes:
            return {'name': 'end_of_quotes'}
        except (AttributeError, NameError, SystemExit) as exc:
            return {'name': type(exc).__name__, 'message': str(exc), 'field': getattr(exc, 'name', None)}
        raise AssertionError('main returned without ending')

    def request(self, side, price, quantity, symbol):
        submitted = round(self.now * 1000)
        ident = len(self.orders) + 701
        ack = ident if self.model != 'no_ack' else None
        conditional_fill = self.model == 'conditional_first_fill' and not self.orders
        source_qty = D(str(quantity))
        source_price = D(str(price))
        if conditional_fill:
            assert (side, price, quantity, symbol, submitted) == ('buy', 0.006192, 3229, 'VET', DECISION)
            assert D(str(quantity)) <= first_fill_eligible[1]
            self.position += D(str(int(quantity)))
        if self.model == 'native_vet_only' and symbol == 'VET':
            at = submitted + ROUTE
            book = native_depth(at, 'venue')
            level_price, level_size = book['best_ask' if side == 'buy' else 'best_bid']
            assert book['last_native_update']['exchange_ms'] <= at
            crosses = source_price >= level_price if side == 'buy' else source_price <= level_price
            if crosses and level_size >= source_qty:
                position_before = self.position
                self.position += source_qty if side == 'buy' else -source_qty
                if not self.fills:
                    assert (side, symbol, at, source_qty) == ('buy', 'VET', DECISION + ROUTE, D(3229))
                    self.original_long_remaining = source_qty
                original_allocated = D(0)
                if side == 'sell':
                    original_allocated = min(source_qty, self.original_long_remaining)
                    self.original_long_remaining -= original_allocated
                self.fills.append({'venue_arrival_ms': at, 'side': side, 'submitted_limit': str(source_price),
                                   'execution_price_model': str(level_price), 'displayed_size': str(level_size),
                                   'book_sequence': book['last_update_id'], 'quantity': str(source_qty),
                                   'VET_position_before': str(position_before), 'VET_position_after': str(self.position),
                                   'FIFO_offset_of_first_long': str(original_allocated),
                                   'first_long_remaining': str(self.original_long_remaining)})
        self.orders.append({'poll_ms': round(self.tick * 1000), 'submitted_ms': submitted,
                            'arrives_ms': submitted + ROUTE, 'side': side, 'symbol': symbol,
                            'limit': str(price), 'quantity': str(quantity),
                            'fixture_order_id': ack, 'conditional_fill': conditional_fill})
        self.now += ROUTE / 1000
        return ack

    def cancel(self, ident):
        submitted = round(self.now * 1000)
        self.cancels.append((ident, submitted, submitted + ROUTE))
        self.now += ROUTE / 1000

    def archive_get(self, url):
        if url.endswith('/exchangeInfo'):
            rows = [{'baseAsset': symbol, 'filters': [{'tickSize': '0.000001'}, {'minQty': '1', 'stepSize': '1'}]}
                    for symbol in r74.SYMBOLS]
            return SimpleNamespace(json=lambda: {'symbols': rows})
        assert url.endswith('/ticker/bookTicker')
        cutoff = round(self.now * 1_000_000)
        assert cutoff <= r74.END_US
        self.polls.append(cutoff)
        rows = []
        for symbol in r74.SYMBOLS:
            index = bisect_right(local_clocks[symbol], cutoff) - 1
            assert index >= 0
            row = quotes[symbol][index]
            assert int(row['timestamp']) <= int(row['local_timestamp']) <= cutoff
            rows.append({'symbol': row['symbol'], 'askPrice': row['ask_price'], 'bidPrice': row['bid_price']})
        return SimpleNamespace(json=lambda: rows)

def trial(code, assumption):
    run = Replay(code, assumption)
    terminal = run.start()
    assert not any(row['symbol'] in ('BTC', 'ETH') for row in run.orders)
    counts = Counter((row['symbol'], row['side']) for row in run.orders)
    for order, cancel in zip((o for o in run.orders if o['fixture_order_id']), run.cancels, strict=True):
        assert (order['fixture_order_id'], order['arrives_ms'], order['arrives_ms'] + ROUTE) == cancel
    assert len(run.orders) == run.state['tradeNumber']
    vet_sells = [o for o in run.orders if o['symbol'] == 'VET' and o['side'] == 'sell']
    opposite_sizes = sum((D(o['quantity']) for o in vet_sells), D(0))
    return {'terminal': terminal, 'first_request': run.orders[0], 'polls': len(run.polls),
            'completed_status': run.completed_status, 'last_poll_ms': run.polls[-1] // 1000,
            'all_orders': len(run.orders), 'all_cancel_requests': len(run.cancels),
            'orders_by_symbol_side': {':'.join(k): v for k, v in sorted(counts.items())},
            'VET_after_first': [o for o in run.orders[1:] if o['symbol'] == 'VET'],
            'VET_maximum_cumulative_opposite_requests': str(opposite_sizes),
            'native_vet_only_modeled_fills': run.fills,
            'native_vet_only_original_lot_remaining': str(run.original_long_remaining),
            'fixture_end_VET_position': str(run.position),
            'end_source_VET_position': str(run.scope['assets']['VET']['amount']),
            'first_nonzero_position_read': next((r for r in run.position_reads if D(r[1])), None)}

runs = {
    'original_ack_without_fill': trial(original, 'ack_without_fill'),
    'original_no_ack': trial(original, 'no_ack'),
    'diagnostic_ack_without_fill': trial(diagnostic, 'ack_without_fill'),
    'diagnostic_no_ack': trial(diagnostic, 'no_ack'),
    'diagnostic_conditional_first_fill': trial(diagnostic, 'conditional_first_fill'),
    'diagnostic_conditional_native_VET_only': trial(diagnostic, 'native_vet_only'),
}
for label, row in runs.items():
    assert row['first_request']['submitted_ms'] == DECISION
    assert (row['first_request']['symbol'], row['first_request']['side']) == ('VET', 'buy')
    if label.startswith('original'):
        assert row['terminal']['field'] == 'buyNumber'
        assert row['polls'] == 12 and row['completed_status'] == 11
    else:
        assert row['terminal']['name'] == 'end_of_quotes'
for code in (original, diagnostic):
    for alias, virtual, failure in ((False, False, NameError), (True, True, SystemExit)):
        check = Replay(code, 'no_ack', alias=alias, virtual=virtual)
        r74.capture_error(failure, check.load)
        assert not check.polls and not check.orders
conditional = runs['diagnostic_conditional_native_VET_only']
assert conditional['polls'] == 185 and conditional['all_orders'] == conditional['all_cancel_requests'] == 424
assert [(row['side'], D(row['quantity']), D(row['VET_position_after']), row['venue_arrival_ms'])
        for row in conditional['native_vet_only_modeled_fills']] == [
    ('buy', D(3229), D(3229), 1590969660040),
    ('sell', D(3193), D(36), 1590970091840),
    ('sell', D(3169), D(-3133), 1590970253960),
]
assert D(conditional['native_vet_only_original_lot_remaining']) == 0
assert D(conditional['end_source_VET_position']) == -3133
report = {'source_sha256': r74.CODE_SHA, 'diagnostic_executable_sha256': sha256(text.encode()).hexdigest(),
          'quote_manifest_sha256': r74.MANIFEST_SHA, 'first_route_native_exchange_best_ask': list(map(str, first_fill_eligible)),
          'VET_native_receipt_sha256': tape_receipt_sha, 'VET_native_tape': tape,
          'substitutions': ['.buyNumber -> [buyNumber]', '.sellNumber -> [sellNumber]'],
          'model': 'Historical receipt-clock basket quotes. The published loop sleeps five seconds plus 40 ms per order/cancel host action, preserving source callback order. Initial account 1000 USDT, otherwise fixed balances to isolate the rebalance, no manual command, no funding, integer lot fixture. The first-fill-only condition simulates the first VET fill at the native venue ask. The conditional native VET lane fills only VET orders whose full size can cross the sequence-linked native venue top at modeled arrival, with no resting matches or impact. The lane holds other symbols flat. Stop loss stays above its funding floor in the host and no run scores a trade.',
          'runs': runs, 'results': [], 'scored_trades': 0}
body = (json.dumps(report, indent=2) + '\n').encode()
(scratch / '4426-diagnostic.json').write_bytes(body)
print(sha256(body).hexdigest())
for name, row in runs.items():
    print(name, row['terminal'], row['polls'], row['all_orders'], row['all_cancel_requests'],
          row['VET_maximum_cumulative_opposite_requests'], row['fixture_end_VET_position'])

