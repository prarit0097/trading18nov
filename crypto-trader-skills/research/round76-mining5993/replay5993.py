import ast
import bisect
import json
import logging
import re
import sys
from collections import Counter, deque
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np


ROOT = Path(__file__).resolve().parent
PREV = ROOT.parent.parent / 'round75' / 'xemm5992'
sys.dont_write_bytecode = True
sys.path.insert(0, str(PREV))
from replay5992 import TAPES, LATENCY, SECOND, OrderType, book_before, load_books, load_trades, hash_file, view_book


PAIR = 'BTC-USDT'
TARGET = D('.001')
DEADBAND = D('.00002')
MIN_PROFITABILITY = D('.25')
PIN = 'd1c3d2143d94d4d6ee58db4c41b2a3d4d3763d067318f1ac73a8c25bc950e0d6'


class RingBuffer:
    def __init__(self, length):
        self.values = deque(maxlen=int(length))

    def add_value(self, value):
        # Upstream Cython accepts C float before storing to its float64 ring array.
        self.values.append(float(np.float32(value)))

    def get_as_numpy_array(self):
        return np.asarray(self.values, dtype=np.float64)

    def get_last_value(self):
        return self.values[-1]


def indicator():
    scope = {'np': np, 'ABC': __import__('abc').ABC, 'abstractmethod': __import__('abc').abstractmethod,
             'RingBuffer': RingBuffer, 'logging': logging}
    for name, cls in (('indicator_base.py', 'BaseTrailingIndicator'), ('instant_volatility.py', 'InstantVolatilityIndicator')):
        node = next(n for n in ast.parse((ROOT / name).read_bytes()).body if isinstance(n, ast.ClassDef) and n.name == cls)
        exec(compile(ast.Module(body=[node], type_ignores=[]), name, 'exec'), scope)
    return scope['InstantVolatilityIndicator']


def executable_source():
    source = ROOT / 'cross_exchange_mining.pyx'
    assert hash_file(source) == PIN
    text = source.read_text(encoding='utf8')
    methods = ['volatility_rate', 'check_order', 'set_order', 'check_balance', 'c_tick', 'adjust_profitability_lag', 'c_place_order', 'cancel_all_trades']
    chunks = []
    for name in methods:
        match = re.search(rf'^    (?:cdef|def) (?:str )?{name}\([^\n]+\):\n(?P<body>.*?)(?=^    (?:@|cdef |def )|\Z)', text, re.M | re.S)
        assert match, name
        original = match[0].rstrip()
        header = original.splitlines()[0]
        header = re.sub(r'cdef (?:str )?', 'def ', header, count=1)
        header = re.sub(r'([,(] ?)(?:object|double|bint) ', r'\1', header)
        body = []
        in_declarations = False
        for line in original.splitlines()[1:]:
            if line == '        cdef:':
                in_declarations = True
                continue
            if in_declarations and line.startswith('            '):
                if ' = ' in line:
                    body.append('        ' + line.lstrip().split(' ', 1)[1])
                continue
            in_declarations = False
            body.append(line)
        chunks.append('\n'.join([header, *body]))
    rendered = 'class Mining(Host):\n' + '\n\n'.join(chunks) + '\n'
    (ROOT / 'source-seam5993.py.txt').write_text(rendered, encoding='utf8')
    scope = {'Host': Host, 'StrategyBase': StrategyBase, 'Decimal': D, 'NaN': float('nan'),
             's_decimal_nan': D('NaN'), 'glob': NS(glob=lambda pattern: []), 'os': NS(path=NS(getmtime=lambda f: None))}
    tree = ast.parse(rendered)
    exec(compile(tree, str(source), 'exec'), scope)
    return scope['Mining']


class Connector:
    def __init__(self, parent, name, tape, qty_step, price_step, min_qty):
        self.parent, self.name, self.tape = parent, name, tape
        self.qty_step, self.price_step, self.min_qty = map(D, (qty_step, price_step, min_qty))
        self.balances = {'BTC': TARGET / 2, 'USDT': D(100)}
        self.ready = True

    def book(self, now=None):
        return book_before(self.tape, self.parent.t if now is None else now)

    def c_get_balance(self, token):
        return self.balances[token]

    def c_get_available_balance(self, token):
        hanging = sum(o.actual_quantity * o.actual_price for o in self.parent.active.values() if o.is_buy) if self.name == 'okx' and token == 'USDT' else D(0)
        return self.balances[token] - hanging

    def c_get_vwap_for_volume(self, pair, is_buy, amount):
        levels = self.book()[3]
        offset = 0 if is_buy else 2
        volume, total = 0., 0.
        target = float(amount)
        for slot in range(offset, len(levels), 4):
            price, quantity = levels[slot], levels[slot + 1]
            total += quantity * price
            volume += quantity
            if volume >= target:
                total -= quantity * price
                volume -= quantity
                incremental = target - volume
                return NS(result_price=D(str((total + incremental * price) / target)))
        return NS(result_price=D('NaN'))

    def get_maker_order_type(self):
        return OrderType.LIMIT_MAKER

    def get_taker_order_type(self):
        return OrderType.MARKET


class Tracker:
    def __init__(self, parent):
        self.parent = parent

    def c_tick(self, timestamp):
        return None

    def c_get_limit_orders(self):
        return {'maker': self.parent.active}

    def c_get_market_pair_from_order_id(self, order_id):
        order = self.parent.orders[order_id]
        return self.parent.pair.maker if order.venue == 'okx' else self.parent.pair.taker


class StrategyBase:
    @staticmethod
    def c_tick(parent, t):
        parent._current_timestamp = t

    @staticmethod
    def c_cancel_order(parent, market, order_id):
        parent.orders[order_id].cancel = parent.t + LATENCY

    @staticmethod
    def stop_tracking_limit_order(parent, market, order_id):
        parent.active.pop(order_id, None)

    @staticmethod
    def start_tracking_limit_order(parent, market, order_id, is_buy, price, amount):
        order = parent.orders[order_id]
        if not order.rejected:
            parent.active[order_id] = order

    @staticmethod
    def c_buy_with_specific_market(parent, market, amount, **options):
        return parent.submit(market, True, amount, **options)

    @staticmethod
    def c_sell_with_specific_market(parent, market, amount, **options):
        return parent.submit(market, False, amount, **options)


class Host:
    OPTION_LOG_STATUS_REPORT = True

    def __init__(self, maker, taker, start):
        self.t = start
        self._avg_vol = indicator()(sampling_length=120)
        self._volatility_pct = self._volatility_timer = 0
        self._balance_timer = self._min_prof_adj = self._min_prof_adj_t = 0
        self._all_markets_ready = False
        self._balance_flag = True
        self._tol_o = .1 / 100
        self._sb_order_tracker = self._market_pair_tracker = Tracker(self)
        self.active, self.orders, self.markets_emitted = {}, {}, []
        self.maker = Connector(self, 'okx', maker, '.00000001', '.1', '.00001')
        self.taker = Connector(self, 'binance', taker, '.00001', '.01', '.00001')
        self._sb_markets = [self.maker, self.taker]
        self.pair = NS(maker=self.market_info(self.maker), taker=self.market_info(self.taker))
        self._market_pairs = {'only': self.pair}
        self.order_amount = TARGET
        self.min_order_amount = DEADBAND
        self.min_profitability = MIN_PROFITABILITY / 100
        self.min_prof_tol_low = self.min_prof_tol_high = D('.05') / 100
        self.volatility_buffer_size = 120
        self.min_prof_adj_timer = 3600
        self.slippage_buffer = D(5) / 100
        self.balance_adjustment_duration = 5.
        self.trade_fee = D('.25')
        self.rate_curve = D(1)

    def market_info(self, connector):
        def mid():
            levels = connector.book()[3]
            return (D(str(levels[0])) + D(str(levels[2]))) / 2
        return NS(market=connector, trading_pair=PAIR, base_asset='BTC', quote_asset='USDT', get_mid_price=mid)

    @property
    def active_limit_orders(self):
        return list(self.active.values())

    def submit(self, market, is_buy, amount, *, order_type, price, expiration_seconds):
        connector = market.market
        actual_q = (amount // connector.qty_step) * connector.qty_step
        actual_px = (price // connector.price_step) * connector.price_step if order_type == OrderType.LIMIT_MAKER else None
        modeled_arrival = self.t + LATENCY
        at = connector.book(modeled_arrival)
        opposing = D(str(at[3][0 if is_buy else 2]))
        rejects = actual_q < connector.min_qty or order_type == OrderType.LIMIT_MAKER and (
            actual_px >= opposing if is_buy else actual_px <= opposing)
        id_ = 'sim-' + str(len(self.orders) + 1)
        order = NS(client_order_id=id_, venue=connector.name, is_buy=is_buy, quantity=amount, price=price,
                   actual_quantity=actual_q, actual_price=actual_px, order_type=order_type.value, decision_us=self.t,
                   modeled_arrival_us=modeled_arrival, rejected=rejects, cancel=None)
        self.orders[id_] = order
        if order_type == OrderType.MARKET:
            self.markets_emitted.append(order)
        return id_

    @staticmethod
    def logger():
        return logging.getLogger('offline5993')


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, default=lambda v: vars(v) if isinstance(v, NS) else str(v)) + '\n', encoding='utf8')


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else '2026-09-01'
    prefix = '' if date == '2026-11-01' else date + '-'
    maker = load_books(prefix + 'okx-book.csv.gz')
    deep = PREV / f'{date}-binance-book25.csv.gz'
    taker = load_books(deep.name, PREV) if deep.exists() else load_books(prefix + 'binance-book.csv.gz')
    print('Books ready', date, len(maker[0]), len(taker[0]), flush=True)
    times, prints = load_trades(prefix + 'okx-trades.csv.gz')
    day = int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()) * SECOND
    start = ((max(maker[0][0], taker[0][0]) + SECOND - 1) // SECOND) * SECOND
    state = executable_source()(maker, taker, start)
    result = {'date': date, 'source_sha256': PIN, 'first_tick_us': start, 'maker_witness': None,
              'params': {'target_btc': TARGET, 'min_btc_deadband': DEADBAND, 'min_profitability_percent': MIN_PROFITABILITY,
                         'seed_btc_each': TARGET / 2, 'seed_usdt_each': 100, 'cold_start_csv_count': 0}}
    counts = Counter()
    for t in range(start, day + 86400 * SECOND - SECOND, SECOND):
        state.t = t
        before_orders = dict(state.active)
        state.c_tick(t / SECOND)
        pending = before_orders | state.active
        if result['maker_witness']:
            if state.markets_emitted:
                order = state.markets_emitted[0]
                result['balance_request'] = vars(order)
                result['balance_books'] = {'okx': view_book(state.maker.book()), 'binance': view_book(state.taker.book())}
                result['balance_timer'] = state._balance_timer
                result['still_tracked_at_rebalance_request'] = [vars(r) for r in state.active.values()]
                break
            if t > result['maker_witness'][0] + 12 * SECOND:
                break
            continue
        assert not state.markets_emitted, 'Expected initial aggregate balances already within the target deadband'
        lo = bisect.bisect_right(times, t)
        hi = bisect.bisect_right(times, t + SECOND)
        for trade in prints[lo:hi]:
            _, exchange, _, id_, pressure, px, amount = trade
            for order in pending.values():
                if order.rejected or order.modeled_arrival_us >= exchange or order.cancel and order.cancel <= exchange:
                    continue
                through = (pressure == 'sell' and px < order.actual_price if order.is_buy else pressure == 'buy' and px > order.actual_price)
                if not through:
                    continue
                counts['maker_through_events'] += 1
                if amount < order.actual_quantity:
                    counts['undersize_through_events'] += 1
                    continue
                assert order.actual_quantity <= TARGET
                result['maker_witness'] = trade
                result['maker_order'] = vars(order)
                result['maker_vwap_when_through'] = view_book(state.maker.book(trade[0]))
                result['volatility_pct_at_witness_control'] = state._volatility_pct
                state.active.pop(order.client_order_id, None)
                notional = order.actual_price * order.actual_quantity
                if order.is_buy:
                    state.maker.balances['USDT'] -= notional
                    state.maker.balances['BTC'] += order.actual_quantity * (1 - D('.0008'))
                else:
                    state.maker.balances['USDT'] += notional * (1 - D('.0008'))
                    state.maker.balances['BTC'] -= order.actual_quantity
                result['balance_after_maker'] = {'okx': state.maker.balances.copy(), 'binance': state.taker.balances.copy()}
                break
            if result['maker_witness']:
                break
    result.update(last_control_us=t, orders=len(state.orders), counts=dict(counts),
                  rejects=sum(o.rejected for o in state.orders.values()), market_order_count=len(state.markets_emitted),
                  initial_books={'okx': view_book(state.maker.book(start)), 'binance': view_book(state.taker.book(start))},
                  taker_book_levels=len(taker[1][0][3]) // 4,
                  replay_seam_sha256=hash_file(ROOT / 'source-seam5993.py.txt'))
    write(sys.argv[2] if len(sys.argv) > 2 else date + '-candidate5993.json', result)
    print({k: v for k,v in result.items() if k not in ('initial_books','maker_vwap_when_through','balance_books')}, flush=True)


if __name__ == '__main__':
    main()
