import ast
import asyncio
import bisect
import gzip
import json
import logging
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from statistics import mean
from types import SimpleNamespace as NS

import numpy as np


ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT.parent.parent / 'round75' / 'xemm5992'))
from replay5992 import LATENCY, SECOND, TAPES, OrderType, TradeType, book_before, hash_file, load_books, view_book


DATE = '2026-09-01'
SPOT = 'BTC-USDT'
SOURCE = '4117961308f43ed652a0eeb2d14f87f1d35b39a7686aa4f8249accc524b1b17a'
SKEW = '36071ac6d5461e1db1239e98a2cbaec4eab6054a9d307980fa72b0ab67ad38ab'
FEE = D('.0008')
SPREAD = D('.0005')
BASE_BUDGET = D('.001')
ORDER_SIZE = D('.0001')


def exec_nodes(nodes, scope, filename):
    ast_root = ast.Module(body=ast.parse('from __future__ import annotations').body + nodes, type_ignores=[])
    exec(compile(ast.fix_missing_locations(ast_root), filename, 'exec'), scope)


def load_source():
    path = ROOT / 'liquidity_mining.py'
    assert hash_file(path) == SOURCE
    scope = {'self': None, 'Decimal': D, 'logging': logging, 'asyncio': asyncio, 'mean': mean, 'np': np,
             'NaN': float('nan'), 's_decimal_zero': D(0), 's_decimal_nan': D('NaN'), 'lms_logger': None,
             'StrategyPyBase': Host, 'OrderType': OrderType, 'TradeType': TradeType, 'math': math,
             'build_trade_fee': lambda *args, **kwargs: NS(percent=FEE),
             'InventorySkewBidAskRatios': lambda x, y: NS(bid_ratio=x, ask_ratio=y)}
    idx = ROOT / 'inventory_skew_calculator.pyx'
    assert hash_file(idx) == SKEW
    implementation = idx.read_text(encoding='utf8').split('cdef object c_calculate_bid_ask_ratios_from_base_asset_ratio(', 1)[1]
    implementation = 'def calculate_bid_ask_ratios_from_base_asset_ratio(' + implementation
    implementation = re.sub(r'\bdouble ', '', implementation).replace('    cdef:\n', '')
    implementation = '\n'.join(line[4:] if line.startswith('        ') and re.match(r'        (\w+ = )', line) else line
                              for line in implementation.splitlines())
    exec(compile(implementation, str(idx), 'exec'), scope)
    for file, labels in (('utils.py', {'order_age'}), ('data_types.py', {'PriceSize', 'Proposal'}), ('liquidity_mining.py', {'LiquidityMiningStrategy'})):
        nodes = [n for n in ast.parse((ROOT / file).read_bytes()).body if getattr(n, 'name', None) in labels]
        assert {n.name for n in nodes} == labels
        exec_nodes(nodes, scope, file)
    return scope['LiquidityMiningStrategy'], implementation


def raw_trades():
    trades = []
    for part in sorted(ROOT.glob('okx-native-*.jsonl.gz')):
        with gzip.open(part, 'rt') as stream:
            for line in stream:
                if not line.strip():
                    continue
                stamp, msg = line.split(' ', 1)
                received = int(datetime.fromisoformat(stamp).timestamp() * SECOND)
                for row in json.loads(msg).get('data', []):
                    if row['source'] != '0':
                        continue
                    ex_time = int(row['ts']) * 1000
                    assert row['instId'] == SPOT
                    trades.append((max(received, ex_time), ex_time, received, row['tradeId'], row['side'], D(row['px']), D(row['sz']), int(row['count']), row['seqId'], part.name))
    trades.sort(key=lambda row: (row[0], row[1], int(row[3])))
    assert len({r[3] for r in trades}) == len(trades)
    return [r[0] for r in trades], trades


class Tracker:
    def __init__(self, host):
        self.host = host

    @property
    def active_limit_orders(self):
        return [(self.host._exchange, o) for o in self.host.live.values()]

    def get_shadow_market_pair_from_order_id(self, order_id):
        return self.host._market_infos[SPOT] if order_id in self.host.orders else None


class Exchange:
    name = 'okx'
    ready = True

    def __init__(self, host, books):
        self.host, self.books = host, books
        self.balances = {'BTC': BASE_BUDGET, 'USDT': BASE_BUDGET * self.get_mid_price()}

    @property
    def limit_orders(self):
        return list(self.host.live.values())

    def book(self, stamp=None):
        return book_before(self.books, self.host.t if stamp is None else stamp)

    def get_price(self, is_buy):
        return D(str(self.book()[3][0 if is_buy else 2]))

    def get_mid_price(self):
        return (self.get_price(True) + self.get_price(False)) / 2

    @staticmethod
    def quantize_order_price(pair, value):
        return value // D('.1') * D('.1')

    @staticmethod
    def quantize_order_amount(pair, value):
        return value // D('.00000001') * D('.00000001')

    @staticmethod
    def get_maker_order_type():
        return OrderType.LIMIT_MAKER

    def get_all_balances(self):
        return self.balances.copy()

    def get_available_balance(self, token):
        if token == 'BTC':
            reserved = sum(o.left for o in self.host.live.values() if not o.is_buy)
        else:
            reserved = sum(o.left * o.price for o in self.host.live.values() if o.is_buy)
        return self.balances[token] - reserved


class Host:
    def __init__(self, start):
        self.t = start
        self.orders, self.live, self.fills, self.cancels = {}, {}, [], []
        self.order_tracker = Tracker(self)

    @property
    def current_timestamp(self):
        return self.t / SECOND

    def add_markets(self, markets):
        assert markets == [self._exchange]

    def cancel_order(self, market, order_id):
        order = self.live[order_id]
        assert not order.cancel
        order.cancel = self.t + LATENCY
        self.cancels.append({'id': order_id, 'request_us': self.t, 'effective_us': order.cancel})

    def buy_with_specific_market(self, market, amount, *, order_type, price):
        return self.place(True, market, amount, order_type, price)

    def sell_with_specific_market(self, market, amount, *, order_type, price):
        return self.place(False, market, amount, order_type, price)

    def place(self, is_buy, market, amount, order_type, price):
        assert market.trading_pair == SPOT and order_type == OrderType.LIMIT_MAKER
        assert price == self._exchange.quantize_order_price(SPOT, price)
        assert amount == self._exchange.quantize_order_amount(SPOT, amount)
        assert self._exchange.get_available_balance('USDT' if is_buy else 'BTC') >= (amount * price if is_buy else amount)
        id_ = f'sim-{len(self.orders)+1}'
        accepted = self.t + LATENCY
        placement_depth = self._exchange.book(accepted)
        opposite = D(str(placement_depth[3][0 if is_buy else 2]))
        rejected = amount < D('.00001') or (price >= opposite if is_buy else price <= opposite)
        order = NS(client_order_id=id_, trading_pair=SPOT, is_buy=is_buy, price=price, quantity=amount, left=amount,
                   creation_timestamp=self.t, mode=order_type.value, accepted=accepted, cancel=None, rejected=rejected)
        self.orders[id_] = order
        if not rejected:
            self.live[id_] = order
        return id_

    def log_with_clock(self, *args):
        pass

    def notify_hb_app_with_timestamp(self, *args):
        pass


def apply_fill(state, order, trade):
    visible, exchange, received, trade_id, side, tape_price, tape_size, count, seq, file = trade
    quantity = min(order.left, tape_size)
    before = state._exchange.balances.copy()
    buy = order.is_buy
    price, fee_asset = order.price, 'BTC' if buy else 'USDT'
    notional = quantity * price
    fee = FEE * (quantity if buy else notional)
    if buy:
        state._exchange.balances['BTC'] += quantity - fee
        state._exchange.balances['USDT'] -= notional
    else:
        state._exchange.balances['BTC'] -= quantity
        state._exchange.balances['USDT'] += notional - fee
    state.did_fill_order(NS(order_id=order.client_order_id, trade_type=TradeType.BUY if buy else TradeType.SELL,
                            price=price, amount=quantity))
    order.left -= quantity
    if order.left == 0:
        state.live.pop(order.client_order_id)
    state.fills.append({'trade': trade, 'order_at_fill': vars(order).copy(), 'quantity': quantity,
                        'fee_amount': fee, 'fee_asset': fee_asset, 'balances_before': before,
                        'balances_after': state._exchange.balances.copy(), 'buy_budget_after': state._buy_budgets[SPOT],
                        'sell_budget_after': state._sell_budgets[SPOT]})


def write(name, obj):
    (ROOT / name).write_text(json.dumps(obj, indent=2, default=str) + '\n', encoding='utf-8')


async def main():
    tape = load_books(f'{DATE}-okx-book.csv.gz')
    stamps, records = raw_trades()
    day = int(datetime.fromisoformat(DATE).replace(tzinfo=timezone.utc).timestamp()) * SECOND
    start = ((tape[0][0] + SECOND - 1) // SECOND) * SECOND
    stop = day + 3600 * SECOND
    source, skew_text = load_source()
    state = source(start)
    market = Exchange(state, tape)
    asset = NS(trading_pair=SPOT, base_asset='BTC', quote_asset='USDT', get_price=market.get_price, get_mid_price=market.get_mid_price)
    state.init_params(client_config_map=None, exchange=market, market_infos={SPOT: asset}, token='BTC',
                      order_amount=ORDER_SIZE, spread=SPREAD, inventory_skew_enabled=True, target_base_pct=D('.5'),
                      order_refresh_time=10., order_refresh_tolerance_pct=D('.002'))
    seed = market.balances.copy()
    assert seed['USDT'] == seed['BTC'] * market.get_mid_price()
    gross_buys, gross_sells = D(0), D(0)
    for t in range(start, stop - SECOND, SECOND):
        state.t = t
        for oid, o in list(state.live.items()):
            if o.cancel and o.cancel <= t:
                state.live.pop(oid)
        state.tick(t / SECOND)
        for trade in records[bisect.bisect_right(stamps, t):bisect.bisect_right(stamps, t + SECOND)]:
            visible, exchange, rec, trade_id, side, price, qty, count, seq, file = trade
            for order in list(state.live.values()):
                if order.accepted >= exchange or (order.cancel and exchange >= order.cancel):
                    continue
                if not ((side == 'sell' and price < order.price) if order.is_buy else (side == 'buy' and price > order.price)):
                    continue
                filled = min(order.left, qty)
                apply_fill(state, order, trade)
                if order.is_buy:
                    gross_buys += filled
                else:
                    gross_sells += filled
        if gross_buys and gross_sells:
            break
    result = {'date': DATE, 'source_pin': SOURCE, 'skew_pin': SKEW, 'first_control': start, 'last_control': t,
              'fixed_params': {'token': 'BTC', 'order_amount_btc': ORDER_SIZE, 'fixed_spread_pp': SPREAD * 100,
                               'base_target_pct': 50, 'per_market_quote_refresh_tolerance_pp': D('.2'),
                               'inventory_skew': True, 'default_refresh_seconds': 10, 'default_max_age_seconds': 3600},
              'first_market_depth': view_book(market.book(start)), 'seed_balances': seed, 'ending_balances': market.balances,
              'gross_buys': gross_buys, 'gross_sells': gross_sells, 'orders': [vars(x) for x in state.orders.values()],
              'cancels': state.cancels, 'fills': state.fills, 'reward_income': 'unmeasured'}
    write(sys.argv[1] if len(sys.argv)>1 else 'source-replay5995.json', result)
    print('Books/prints',len(tape[0]),len(records),'orders', len(result['orders']), 'cancels',len(state.cancels),
          'fills', state.fills, 'buys/sells',gross_buys,gross_sells, flush=True)


if __name__ == '__main__':
    asyncio.run(main())
