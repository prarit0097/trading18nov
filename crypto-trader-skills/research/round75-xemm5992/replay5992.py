import ast
import asyncio
from array import array
import bisect
import csv
import gzip
import json
import logging
import sys
from collections import Counter, deque
from datetime import datetime, timezone
from decimal import Decimal as D
from enum import Enum
from hashlib import file_digest
from math import ceil, floor
from pathlib import Path
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parent
TAPES = ROOT.parent.parent / 'round74' / 'xemm5986'
PATH_SRC = ROOT / 'cross_exchange_market_making.py'
SRC = '034ed0010c942346b3974fd02d75f459f0a98f5df9659465fb677da2e551430e'
SECOND = 1_000_000
LATENCY = 25_000
PAIR = 'BTC-USDT'
SIZE = D('.0001')
CAPITAL = {'BTC': D('.001'), 'USDT': D('100')}


def hash_file(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def load_rows(name, archive=TAPES):
    with gzip.open(archive / name, 'rt', newline='') as stream:
        yield from csv.reader(stream)


def load_books(name, archive=TAPES):
    rows = load_rows(name, archive)
    assert next(rows)[:4] == ['exchange', 'symbol', 'timestamp', 'local_timestamp']
    data = []
    for row in rows:
        if all(row[4:]):
            levels = array('d', map(float, row[4:]))
            assert len(levels) in (20, 100)
            data.append((max(int(row[2]), int(row[3])), int(row[2]), int(row[3]), levels))
    data.sort(key=lambda row: row[0])
    return [row[0] for row in data], data


def load_trades(name):
    rows = load_rows(name)
    assert next(rows) == ['exchange', 'symbol', 'timestamp', 'local_timestamp', 'id', 'side', 'price', 'amount']
    data = [(max(int(r[2]), int(r[3])), int(r[2]), int(r[3]), r[4], r[5], D(r[6]), D(r[7])) for r in rows]
    data.sort(key=lambda row: row[0])
    return [row[0] for row in data], data


def book_before(lane, t):
    ix = bisect.bisect_right(lane[0], t) - 1
    return lane[1][ix] if ix >= 0 else None


def side_levels(book, is_buy):
    lane = book[3]
    index = 0 if is_buy else 2
    return tuple((D(str(lane[i])), D(str(lane[i + 1]))) for i in range(index, len(lane), 4))


def view_book(book):
    return [*book[:3], side_levels(book, True)[:5], side_levels(book, False)[:5]]


class OrderType(Enum):
    LIMIT = 'limit'
    LIMIT_MAKER = 'limit_maker'
    MARKET = 'market'


class TradeType(Enum):
    BUY = 'buy'
    SELL = 'sell'


class PassiveOrderRefreshMode:
    pass


class ActiveOrderRefreshMode:
    pass


def compile_nodes(nodes, symbols, label):
    tree = ast.Module(body=ast.parse('from __future__ import annotations').body + nodes, type_ignores=[])
    exec(compile(ast.fix_missing_locations(tree), label, 'exec'), symbols)


def original_methods():
    assert hash_file(PATH_SRC) == SRC
    names = {'min_profitability', 'order_size_taker_balance_factor', 'order_size_portfolio_ratio_limit',
             'slippage_buffer', 'adjust_order_enabled', 'get_adjusted_limit_order_size', 'get_order_size_after_portfolio_ratio_limit',
             'get_market_making_size', 'get_market_making_price', 'calculate_effective_hedging_price', 'get_suggested_price_samples',
             'get_top_bid_ask', 'take_suggested_price_sample', 'get_top_bid_ask_from_price_samples', 'check_if_still_profitable',
             'check_if_sufficient_balance', 'check_if_price_has_drifted', 'markettaker_to_maker_base_conversion_rate',
             'check_and_create_new_orders', 'process_market_pair', 'place_order', 'did_fill_order', 'hedge_filled_maker_order',
             'hedge_tasks_cleanup', 'check_and_hedge_orders', 'check_multiple_buy_orders', 'check_multiple_sell_orders',
             'get_unhedged_buy_records', 'get_unhedged_sell_records', 'get_unhedged_events', 'is_fill_event_in_ongoing_hedging',
             'set_ongoing_hedging', 'del_order_from_ongoing_hedging', 'did_complete_buy_order', 'did_complete_sell_order'}
    parsed = ast.parse(PATH_SRC.read_bytes())
    classes = {n.name: n for n in parsed.body if isinstance(n, ast.ClassDef)}
    strategy = classes['CrossExchangeMarketMakingStrategy']
    nodes = [n for n in strategy.body if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef)) and n.name in names]
    assert names == {n.name for n in nodes}
    for original in strategy.body:
        if isinstance(original, ast.Assign) and original.targets[0].id in ('ORDER_ADJUST_SAMPLE_INTERVAL', 'ORDER_ADJUST_SAMPLE_WINDOW'):
            nodes.append(original)
    strategy.name = 'Strategy'
    strategy.bases = [ast.Name(id='Host')]
    strategy.body = nodes
    symbols = {'Host': Host, 'Decimal': D, 'floor': floor, 'ceil': ceil, 'deque': deque, 'Enum': Enum,
               'PassiveOrderRefreshMode': PassiveOrderRefreshMode, 'OrderType': OrderType, 'TradeType': TradeType,
               'safe_ensure_future': asyncio.ensure_future, 'logging': logging, 's_decimal_zero': D(0),
               's_decimal_nan': D('nan'), 's_float_nan': float('nan')}
    compile_nodes([classes['LogOption'], strategy], symbols, str(PATH_SRC))
    cfg = ast.parse((ROOT / 'config.py').read_bytes())
    active = next(n for n in cfg.body if isinstance(n, ast.ClassDef) and n.name == 'ActiveOrderRefreshMode')
    active.name = 'ActiveMode'
    active.bases = []
    active.body = [n for n in active.body if isinstance(n, ast.FunctionDef)]
    compile_nodes([active], symbols, 'config.py')
    return symbols['Strategy'], symbols['ActiveMode']


class HedgeMap(dict):
    @property
    def inverse(self):
        return {order: keys for keys, order in self.items()}


class Tracker:
    def __init__(self, host):
        self.host = host

    def start_tracking_order_id(self, order_id, market, pair):
        assert order_id in self.host.orders

    def add_create_order_pending(self, order_id):
        pass

    def get_market_pair_from_order_id(self, order_id):
        return self.host.pair if order_id in self.host.orders else None

    def get_shadow_limit_order(self, order_id):
        return self.host.orders[order_id]

    def get_limit_order(self, market, order_id):
        return self.get_shadow_limit_order(order_id)


class Connector:
    def __init__(self, host, name, lane, contract):
        self.host, self.name, self.lane = host, name, lane
        self.step, self.tick, self.minimum = contract

    def book(self, t=None):
        return book_before(self.lane, self.host.t if t is None else t)

    def prices(self, is_buy):
        book = self.book()[3]
        offset = 0 if is_buy else 2
        return ((D(str(book[i])), D(str(book[i + 1]))) for i in range(offset, len(book), 4))

    def get_price(self, PAIR, is_buy):
        return D(str(self.book()[3][0 if is_buy else 2]))

    def get_price_for_quote_volume(self, PAIR, is_buy, quote_size):
        remain = quote_size
        for price, quantity in self.prices(is_buy):
            remain -= price * quantity
            if remain <= 0:
                return NS(result_price=price)
        raise ValueError(f'Taker quote volume calculation exceeds archived depth at {self.host.t}.')

    def get_price_for_volume(self, PAIR, is_buy, amount):
        for price, qty in self.prices(is_buy):
            amount -= qty
            if amount <= 0:
                return NS(result_price=price)
        raise ValueError('Taker hedge quantity exceeds real top five.')

    def get_vwap_for_volume(self, PAIR, is_buy, amount):
        cash, left = D(0), amount
        for px, qty in self.prices(is_buy):
            take = min(left, qty)
            cash += take * px
            left -= take
            if left == 0:
                return NS(result_price=cash / amount)
        raise ValueError('Taker VWAP quantity exceeds real top five.')

    def quantize_order_amount(self, PAIR, amount):
        return (amount // self.step) * self.step

    def quantize_order_price(self, PAIR, price):
        return (price // self.tick) * self.tick

    def get_order_price_quantum(self, PAIR, price):
        return self.tick

    def get_balance(self, asset):
        return CAPITAL[asset]

    def get_available_balance(self, asset):
        return self.get_balance(asset)

    def get_maker_order_type(self):
        return OrderType.LIMIT_MAKER


class Host:
    def __init__(self, maker, taker, t, threshold, active_mode):
        self.t = t
        self._last_timestamp = (t - SECOND) / SECOND
        self._config_map = NS(min_profitability=threshold, order_amount=SIZE, order_refresh_mode=active_mode(),
                              adjust_order_enabled=True, top_depth_tolerance=D(0), anti_hysteresis_duration=60.0,
                              order_size_taker_balance_factor=D('99.5'), order_size_portfolio_ratio_limit=D('16.67'),
                              slippage_buffer=D('5'))
        self._suggested_price_samples = {}
        self._anti_hysteresis_timers = {}
        self._maker_to_taker_order_ids = {}
        self._taker_to_maker_order_ids = {}
        self._maker_to_hedging_trades = {}
        self._order_fill_buy_events, self._order_fill_sell_events = {}, {}
        self._ongoing_hedging = HedgeMap()
        self._hedge_maker_order_tasks = []
        self.logging_options = []
        self.orders, self.events, self.active = {}, [], {}
        self._market_pair_tracker = self._sb_order_tracker = Tracker(self)
        self.okx = Connector(self, 'okx', maker, (D('.00000001'), D('.1'), D('.00001')))
        self.binance = Connector(self, 'binance', taker, (D('.00001'), D('.01'), D('.00001')))
        self.pair = market_pair(self.okx, self.binance)

    def get_conversion_rates(self, pair):
        assert pair == self.pair
        return 'USDT-USDT', 'fixed', D(1), 'BTC-BTC', 'fixed', D(1), None, 'fixed', D(1)

    def is_gateway_market(self, pair):
        return False

    def has_active_taker_order(self, pair):
        return any(not self.orders[order].complete for order in self._taker_to_maker_order_ids)

    def settle_orders(self):
        return list(self.active.values())

    @property
    def active_maker_limit_orders(self):
        return [(self.okx, r, r.client_order_id) for r in self.settle_orders()]

    def cancel_maker_order(self, pair, order_id):
        self.orders[order_id].cancel = self.t + LATENCY
        self.active.pop(order_id)
        self.events.append({'kind': 'cancel maker', 'id': order_id, 'decision_us': self.t,
                            'model_effective_us': self.t + LATENCY})

    def submit(self, side, market, amount, order_type, price, expiration_seconds):
        id_ = f'sim-{len(self.orders) + 1}'
        amount = market.market.quantize_order_amount(PAIR, amount)
        accepted = self.t + LATENCY
        is_okx = market.market == self.okx
        assert amount >= market.market.minimum and amount == SIZE
        assert price == market.market.quantize_order_price(PAIR, price)
        on_book = market.market.book(accepted if is_okx else self.t)
        rejects = is_okx and (price >= D(str(on_book[3][0])) if side else price <= D(str(on_book[3][2])))
        rec = NS(client_order_id=id_, trading_pair=PAIR, base_currency='BTC', quote_currency='USDT', is_buy=side,
                 quantity=amount, price=price, filled_quantity=D(0), venue=market.market.name, order_type=order_type.value,
                 decision=self.t, accepted=accepted, cancel=None, complete=False, rejected=rejects,
                 order_view_book=view_book(on_book))
        self.orders[id_] = rec
        if is_okx and not rejects:
            self.active[id_] = rec
        self.events.append({'kind': 'order', **vars(rec)})
        return id_

    def buy_with_specific_market(self, *args, **kwargs):
        return self.submit(True, *args, **kwargs)

    def sell_with_specific_market(self, *args, **kwargs):
        return self.submit(False, *args, **kwargs)

    def log_with_clock(self, level, text, **kwargs):
        if level >= logging.WARNING:
            self.events.append({'kind': 'source warning or error', 'message': text})

    def logger(self):
        return logging.getLogger('offline-5992')

    def notify_hb_app_with_timestamp(self, text):
        pass


def market_pair(maker, taker):
    from collections import namedtuple
    Market = namedtuple('Market', 'market trading_pair base_asset quote_asset')
    Pair = namedtuple('Pair', 'maker taker')
    return Pair(Market(maker, PAIR, 'BTC', 'USDT'), Market(taker, PAIR, 'BTC', 'USDT'))


def json_value(x):
    return vars(x) if isinstance(x, NS) else str(x)


async def run(date, threshold):
    tag = '' if date == '2026-11-01' else date + '-'
    maker = load_books(tag + 'okx-book.csv.gz')
    deep_source = ROOT / f'{date}-binance-book25.csv.gz'
    if deep_source.is_file():
        taker = load_books(deep_source.name, ROOT)
    else:
        taker = load_books(tag + 'binance-book.csv.gz')
    tape_t, maker_trades = load_trades(tag + 'okx-trades.csv.gz')
    day = int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()) * SECOND
    start = ((max(maker[0][0], taker[0][0]) + SECOND - 1) // SECOND) * SECOND
    strategy, mode = original_methods()
    runner = strategy(maker, taker, start, threshold, mode)
    counts = Counter()
    result = {'date': date, 'day_us': day, 'launched_us': start, 'threshold_percent': str(threshold), 'source_sha256': SRC,
              'config': {k: v for k, v in vars(runner._config_map).items() if k != 'order_refresh_mode'},
              'taker_book_levels': len(taker[1][0][3]) // 4, 'case': None}
    for now in range(start, day + 86400 * SECOND - SECOND, SECOND):
        runner.t = now
        active_before = runner.settle_orders()
        await runner.process_market_pair(now / SECOND, runner.pair, active_before)
        runner._last_timestamp = now / SECOND
        active_after = runner.settle_orders()
        potential = {r.client_order_id: r for r in active_before + active_after}
        rows = maker_trades[bisect.bisect_right(tape_t, now):bisect.bisect_right(tape_t, now + SECOND)]
        for trade in rows:
            visible, exchange, received, id_, pressure, price, amount = trade
            for order in potential.values():
                if order.rejected or order.accepted >= exchange or (order.cancel and exchange >= order.cancel):
                    continue
                if order.is_buy:
                    through = pressure == 'sell' and price < order.price
                else:
                    through = pressure == 'buy' and price > order.price
                if not through:
                    continue
                counts['maker through witnesses'] += 1
                if amount < SIZE:
                    counts['small through prints not modeled'] += 1
                    continue
                if visible - exchange > 500_000:
                    counts['late maker receipt excluded'] += 1
                    continue
                runner.t = visible
                event = NS(order_id=order.client_order_id, exchange_trade_id=id_, trade_type=TradeType.BUY if order.is_buy else TradeType.SELL,
                           amount=order.quantity, price=order.price)
                runner.did_fill_order(event)
                await runner._hedge_maker_order_task
                assert order.client_order_id in runner._maker_to_taker_order_ids
                hedges = runner._maker_to_taker_order_ids[order.client_order_id]
                assert len(hedges) == 1
                hedge = runner.orders[hedges[0]]
                assert hedge.venue == 'binance' and hedge.order_type == 'limit' and hedge.is_buy != order.is_buy
                result['case'] = {'order': vars(order), 'hedge': vars(hedge), 'witness': trade, 'all_orders_pre_hedge': len(runner.orders),
                                  'source_hedge_link': dict(runner._taker_to_maker_order_ids), 'tick_us': now,
                                  'open_opposite_order': [vars(r) for r in active_after if r.is_buy != order.is_buy]}
                break
            if result['case']:
                break
        if result['case']:
            break
    result.update(counts=dict(counts), last_full_tick_us=now, orders=len(runner.orders),
                  cancellations=sum(x['kind'] == 'cancel maker' for x in runner.events),
                  post_only_rejections=sum(r.rejected for r in runner.orders.values()))
    filename = ROOT / f'{date}-{threshold}-screen5992.json'
    filename.write_text(json.dumps(result, indent=2, default=json_value) + '\n', encoding='utf-8')
    print({k: v for k, v in result.items() if k not in ('case', 'config')}, flush=True)
    if result['case']:
        print(json.dumps(result['case'], default=json_value), flush=True)


if __name__ == '__main__':
    asyncio.run(run(sys.argv[1], D(sys.argv[2])))
